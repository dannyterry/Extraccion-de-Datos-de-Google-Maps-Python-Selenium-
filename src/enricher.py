# -*- coding: utf-8 -*-
"""
SCRIPT 2: Enriquecedor de Leads (versión robusta con reanudación real)
- Lee el CSV generado por el Scraper de Maps.
- Entra a cada Website y busca Emails y Redes Sociales.
- Reanuda por archivo de salida y por checkpoint.
"""

import os
import re
import time
import random
import pandas as pd
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# =============== CONFIGURACIÓN ===============
INPUT_CSV = "leads_final.csv"            # Tu archivo de Maps (fuente)
OUTPUT_CSV = "leads_completo_vip.csv"    # Archivo final (acumula progreso)
CHECKPOINT_FILE = "_checkpoint.txt"       # Guarda el último índice procesado
TIMEOUT = 12                              # Segundos máximos para esperar una web
SAVE_EVERY = 10                           # Guardar cada N filas procesadas nuevas
MAX_RETRIES = 2                           # Reintentos por website

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SOCIAL_COLS = ["Facebook_URL", "Instagram_URL", "Linkedin_URL", "Twitter_URL", "Youtube_URL"]
TARGET_COLS = ["Email"] + SOCIAL_COLS


def normalize_url(url: str) -> str:
    """Normaliza un URL de website básico para evitar fallos de comparaciones."""
    if pd.isna(url):
        return ""
    url = str(url).strip().lower()
    if url in ("nan", "none", "", "n/a", "null"):
        return ""
    # si no tiene protocolo, agrega http:// para intentar
    if not url.startswith("http"):
        url = "http://" + url
    # elimina dobles barras raras (no tocar protocolo)
    url = url.replace("://www.", "://www.")
    url = url.replace("///", "/").replace("//", "//")  # conserva protocolo
    return url


def is_missing(value) -> bool:
    """True si value es NaN o cadena vacía/espuria ('nan', 'none', 'n/a')."""
    if pd.isna(value):
        return True
    s = str(value).strip().lower()
    return s in ("", "nan", "none", "n/a", "null")


def http_get_with_retries(url: str, headers: dict, timeout: int, max_retries: int = 2):
    """GET con pequeños reintentos/backoff."""
    delay = 0.8
    last_exc = None
    for _ in range(max_retries + 1):
        try:
            return requests.get(url, headers=headers, timeout=timeout)
        except Exception as e:
            last_exc = e
            time.sleep(delay)
            delay *= 1.6
    raise last_exc


def extract_socials_and_email(url):
    data = {k: None for k in TARGET_COLS}

    try:
        # Asegurar protocolo
        url = normalize_url(url)
        if not url:
            return data

        print(f"   🌐 Visitando: {url} ...", end="")
        response = http_get_with_retries(url, HEADERS, TIMEOUT, MAX_RETRIES)

        if response.status_code != 200:
            print(f" ❌ HTTP {response.status_code}")
            return data

        soup = BeautifulSoup(response.text, "html.parser")
        text_content = soup.get_text(" ", strip=True)

        # 1) EMAIL (regex con filtros de basura)
        emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text_content)
        valid_emails = []
        blacklist_snippets = ["png", "jpg", "jpeg", "gif", "sentry", "example", "wixpress", "cloudflare", "hubspot"]
        for email in emails:
            e = email.lower()
            if not any(x in e for x in blacklist_snippets):
                valid_emails.append(e)

        if valid_emails:
            priority_list = ["info", "contact", "admin", "sales", "support", "hello"]
            priority_email = next((e for e in valid_emails if any(k in e for k in priority_list)), valid_emails[0])
            data["Email"] = priority_email
            print(f" ✅ EMAIL: {priority_email}")
        else:
            print(" ⚠️ No email.")

        # 2) REDES (href)
        for link in soup.find_all("a", href=True):
            href = link["href"].strip()
            href_l = href.lower()

            # Completar relativos
            if href_l.startswith("/"):
                href = urljoin(url, href)

            if "facebook.com" in href_l and not data["Facebook_URL"]:
                data["Facebook_URL"] = href
            elif "instagram.com" in href_l and not data["Instagram_URL"]:
                data["Instagram_URL"] = href
            elif "linkedin.com" in href_l and not data["Linkedin_URL"]:
                data["Linkedin_URL"] = href
            elif ("twitter.com" in href_l or "x.com" in href_l) and not data["Twitter_URL"]:
                data["Twitter_URL"] = href
            elif ("youtube.com" in href_l or "youtu.be" in href_l) and not data["Youtube_URL"]:
                data["Youtube_URL"] = href

    except Exception as e:
        print(f" 💀 Error: {str(e)[:60]}")

    return data


def load_checkpoint():
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
                idx = int(f.read().strip())
                return idx
        except:
            return 0
    return 0


def save_checkpoint(idx: int):
    with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
        f.write(str(idx))


def main():
    print("🚀 Iniciando el Cazador de Emails...")

    # 1) Cargar base
    try:
        df_input = pd.read_csv(INPUT_CSV)
    except Exception as e:
        print(f"⛔ Error al leer {INPUT_CSV}: {e}")
        return

    # Normalizar Website fuente
    if "Website" not in df_input.columns:
        print("⛔ La columna 'Website' no existe en el archivo base.")
        return

    df_input["Website"] = df_input["Website"].apply(normalize_url)
    print(f"📂 Archivo base: {INPUT_CSV} ({len(df_input)} filas)")

    # 2) Reanudar: si existe OUTPUT, mergear para mantener progreso
    if os.path.exists(OUTPUT_CSV):
        try:
            df_output_prev = pd.read_csv(OUTPUT_CSV)
            if "Website" not in df_output_prev.columns:
                print("⚠️ El OUTPUT existente no tiene 'Website'. Se ignorará.")
                df = df_input.copy()
            else:
                df_output_prev["Website"] = df_output_prev["Website"].apply(normalize_url)

                # Asegurar columnas objetivo en el previo
                for c in TARGET_COLS:
                    if c not in df_output_prev.columns:
                        df_output_prev[c] = None

                df = df_input.merge(df_output_prev[["Website"] + TARGET_COLS],
                                    on="Website", how="left", suffixes=("", "_old"))

                # Combinar datos previos
                for c in TARGET_COLS:
                    old = c + "_old"
                    if old in df.columns:
                        df[c] = df[c].combine_first(df[old])
                        df.drop(columns=[old], inplace=True)

            print(f"📂 Reanudando progreso (se detectó {len(df_output_prev)} filas en {OUTPUT_CSV})")
        except Exception as e:
            print(f"⚠️ No se pudo leer {OUTPUT_CSV}: {e}. Se empezará sin progreso previo.")
            df = df_input.copy()
    else:
        df = df_input.copy()

    # 3) Asegurar columnas objetivo
    for c in TARGET_COLS:
        if c not in df.columns:
            df[c] = None

    total = len(df)

    # 4) Reanudar por checkpoint de índice
    start_idx = load_checkpoint()
    if start_idx < 0 or start_idx >= total:
        start_idx = 0

    print(f"▶️  Procesando desde índice: {start_idx} de {total}")

    processed_since_save = 0

    # 5) Iterar filas
    for index in range(start_idx, total):
        row = df.iloc[index]
        website = row["Website"]

        # Solo procesar si hay website válido
        if is_missing(website):
            continue

        # Procesar si FALTA email (NaN o cadena vacía)
        needs_email = is_missing(row["Email"])

        # También podemos actualizar redes si faltan (opcional)
        needs_any_social = any(is_missing(row[c]) for c in SOCIAL_COLS)

        if not needs_email and not needs_any_social:
            # Nada que hacer en esta fila
            continue

        print(f"[{index+1}/{total}] Procesando...", end="")

        extracted = extract_socials_and_email(website)

        # Guardar en DF solo si obtuvimos algo nuevo
        updated = False
        for key, val in extracted.items():
            if val and is_missing(row.get(key)):
                df.at[index, key] = val
                updated = True

        # Guardado incremental
        processed_since_save += 1
        if processed_since_save >= SAVE_EVERY or updated:
            df.to_csv(OUTPUT_CSV, index=False)
            save_checkpoint(index + 1)  # próximo índice a procesar
            processed_since_save = 0

        # Pausa para no saturar (aleatorio)
        time.sleep(random.uniform(0.6, 1.6))

    # 6) Guardado final
    df.to_csv(OUTPUT_CSV, index=False)
    save_checkpoint(total)
    print(f"\n🎉 ¡Terminado! Archivo guardado como: {OUTPUT_CSV}")
    print(f"🧭 Checkpoint actualizado en: {CHECKPOINT_FILE}")


if __name__ == "__main__":
    main()
