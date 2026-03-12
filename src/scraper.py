# -*- coding: utf-8 -*-
"""
Scraper Google Maps - FINAL (anti-duplicados SIN CID)
- Lee áreas desde ./areas/*.txt con ruta absoluta al script.
- Espera a coordenadas reales (!3d/!4d).
- Reanuda desde leads_final.csv y SOLO agrega filas nuevas (no reescribe).
- Clave única: Place_ID -> Lat|Lon -> Name|Address -> Website -> URL (sin CID).
"""

import os, re, time, random
from urllib.parse import urlparse, parse_qs
import pandas as pd

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException

# =============== CONFIGURACIÓN ===============
KEYWORDS = [
    "construction company", "general contractor", "roofer", "plumber", "electrician",
    "builder", "carpenter", "hvac", "air conditioning", "painter",
    "tiler", "flooring contractor", "landscaper", "window installer",
    "bathroom fitter", "kitchen fitter", "handyman", "joiner", "glazier",
    "scaffolder", "bricklayer", "plasterer", "drywall", "drainage",
    "fencing contractor", "driveway installer", "solar installer", "locksmith", "pest control"
]

# Rutas ABSOLUTAS (lee siempre los .txt de 'areas' junto al script)
BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
AREAS_DIR = os.path.join(BASE_DIR, "areas")
BOROUGHS_FILE = os.path.join(AREAS_DIR, "london_boroughs.txt")
TOWNS_FILE    = os.path.join(AREAS_DIR, "england_towns.txt")

OUT_CSV = "leads_final.csv"      # Archivo de salida
MAX_LEADS_TOTAL = 50000          # Meta total

HEADLESS = False
SCROLL_STEPS = 30                # más scroll para cargar más tarjetas

# =============== UTILIDADES ===============
def human(a, b):
    time.sleep(random.uniform(a, b))

def normalize_phone(s):
    if not s: return None
    p = re.sub(r"[^\d+]", "", s)
    return f"'{p}" if p else None

def extract_cid_placeid(url):
    """
    Obtiene opcionalmente Place_ID; no usamos CID en la clave.
    """
    cid, place_id = None, None
    try:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        if "cid" in qs:
            cid = qs["cid"][0]  # NO se usa para la clave
        if "!1s" in url:
            parts = url.split("!1s")
            if len(parts) > 1:
                place_id = parts[1].split("!2e")[0].split("!")[0]
    except:
        pass
    return cid, place_id

def extract_latlon(url):
    """
    Extrae coordenadas del PIN (!3d lat, !4d lon). Si no hay, None.
    """
    lat, lon = None, None
    try:
        if "!3d" in url and "!4d" in url:
            lat = url.split("!3d")[1].split("!")[0].split("?")[0]
            lon = url.split("!4d")[1].split("!")[0].split("?")[0]
    except:
        pass
    return lat, lon

def ensure_csv(path):
    if not os.path.exists(path):
        columns = [
            "Keyword", "Area", "Name", "Full_Address", "Phone", "Website",
            "Rating", "Reviews", "Category", "Latitude", "Longitude",
            "Place_ID", "CID", "Google_Maps_URL", "Email"
        ]
        pd.DataFrame(columns=columns).to_csv(path, index=False, encoding="utf-8")

def append_row(path, row):
    pd.DataFrame([row]).to_csv(path, mode="a", header=False, index=False, encoding="utf-8")

def read_list_file(path):
    # Crea archivo si no existe
    if not os.path.exists(path):
        if not os.path.exists(AREAS_DIR): os.makedirs(AREAS_DIR)
        with open(path, "w", encoding="utf-8") as f:
            f.write("London\nManchester")
    # Lee y limpia
    with open(path, "r", encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip()]

# === Clave única del lugar (SIN CID) ===
def place_key_from_row(row: dict) -> str:
    """
    Place_ID -> Lat|Lon -> Name|Address -> Website -> URL
    """
    pid = (row.get("Place_ID") or "").strip()
    lat = (row.get("Latitude") or "").strip() if row.get("Latitude") else ""
    lon = (row.get("Longitude") or "").strip() if row.get("Longitude") else ""
    name = (row.get("Name") or "").strip()
    addr = (row.get("Full_Address") or "").strip()
    url_site  = (row.get("Website") or "").strip()
    url_maps  = (row.get("Google_Maps_URL") or "").strip()

    if pid: return f"PID:{pid}"
    if lat and lon: return f"LL:{lat}|{lon}"
    if name and addr: return f"NA:{name}|{addr}"
    if url_site: return f"WS:{url_site}"
    return f"URL:{url_maps}" if url_maps else None

def place_key_from_dfrow(sr) -> str:
    pid = str(sr.get("Place_ID") or "").strip() if "Place_ID" in sr else ""
    lat = str(sr.get("Latitude") or "").strip() if "Latitude" in sr else ""
    lon = str(sr.get("Longitude") or "").strip() if "Longitude" in sr else ""
    name = str(sr.get("Name") or "").strip() if "Name" in sr else ""
    addr = str(sr.get("Full_Address") or "").strip() if "Full_Address" in sr else ""
    url_site = str(sr.get("Website") or "").strip() if "Website" in sr else ""
    url_maps = str(sr.get("Google_Maps_URL") or "").strip() if "Google_Maps_URL" in sr else ""

    if pid: return f"PID:{pid}"
    if lat and lon: return f"LL:{lat}|{lon}"
    if name and addr: return f"NA:{name}|{addr}"
    if url_site: return f"WS:{url_site}"
    return f"URL:{url_maps}" if url_maps else None

# =============== DRIVER ===============
def build_driver():
    opts = Options()
    if HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--start-maximized")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--lang=en-GB")
    opts.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    return webdriver.Chrome(options=opts)

def extract_details(d, keyword, area):
    info = {
        "Keyword": keyword, "Area": area, "Name": None, "Full_Address": None,
        "Phone": None, "Website": None, "Rating": None, "Reviews": None,
        "Category": None, "Latitude": None, "Longitude": None,
        "Place_ID": None, "CID": None, "Google_Maps_URL": d.current_url,
        "Email": "N/A"  # Maps no tiene email público
    }

    # 1. NOMBRE
    try:
        h1s = d.find_elements(By.CSS_SELECTOR, "h1")
        for h in h1s:
            txt = h.text.strip()
            if txt and txt not in ["Results", "Resultados", "Google Maps", ""]:
                info["Name"] = txt
                break
    except:
        pass
    if not info["Name"]:
        return None

    # 2. DIRECCIÓN
    try:
        addr_btn = d.find_element(By.CSS_SELECTOR, "button[data-item-id='address']")
        raw_addr = addr_btn.get_attribute("aria-label")
        if raw_addr:
            info["Full_Address"] = raw_addr.replace("Address: ", "").strip()
        else:
            info["Full_Address"] = addr_btn.find_element(By.CSS_SELECTOR, "div.Io6YTe").text
    except:
        pass

    # 3. TELÉFONO
    try:
        phone_btn = d.find_element(By.CSS_SELECTOR, "button[data-item-id^='phone:tel:'], a[href^='tel:']")
        raw_phone = phone_btn.get_attribute("aria-label") or phone_btn.text
        if raw_phone:
            info["Phone"] = normalize_phone(raw_phone.replace("Phone: ", "").strip())
    except:
        pass

    # 4. WEBSITE
    try:
        web_btn = d.find_element(By.CSS_SELECTOR, "a[data-item-id='authority']")
        info["Website"] = web_btn.get_attribute("href")
    except:
        pass

    # 5. CATEGORÍA
    try:
        cat_btn = d.find_element(By.CSS_SELECTOR, "button[jsaction*='category']")
        info["Category"] = cat_btn.text.strip()
    except:
        pass

    # 6. RATING Y REVIEWS
    try:
        rating_div = d.find_element(By.CSS_SELECTOR, "div.F7nice")
        aria_text = rating_div.get_attribute("aria-label")
        if aria_text:
            r_match = re.search(r"(\d\.\d)", aria_text)
            if r_match: info["Rating"] = r_match.group(1)
            rev_match = re.search(r"(\d[\d,]*)\s+reviews", aria_text)
            if rev_match:
                info["Reviews"] = rev_match.group(1).replace(",", "")
            else:
                rev_match_p = re.search(r"\(([\d,]+)\)", aria_text)
                if rev_match_p: info["Reviews"] = rev_match_p.group(1).replace(",", "")
    except:
        pass

    # 7. IDs y COORDENADAS
    current_url = d.current_url
    info["Google_Maps_URL"] = current_url
    info["CID"], info["Place_ID"] = extract_cid_placeid(current_url)  # CID no se usa en la clave
    info["Latitude"], info["Longitude"] = extract_latlon(current_url)

    return info

def main():
    # Asegura carpeta y lee áreas desde rutas ABSOLUTAS
    if not os.path.exists(AREAS_DIR): os.makedirs(AREAS_DIR)

    boroughs = read_list_file(BOROUGHS_FILE)
    towns    = read_list_file(TOWNS_FILE)
    AREAS    = list(set(boroughs + towns))

    # Mezcla el orden para variar combinaciones Área x Keyword
    random.shuffle(AREAS)
    random.shuffle(KEYWORDS)

    ensure_csv(OUT_CSV)

    # === Reanudar: lee CSV y construye claves únicas (NO reescribe CSV) ===
    seen_keys = set()
    try:
        if os.path.exists(OUT_CSV) and os.path.getsize(OUT_CSV) > 0:
            df = pd.read_csv(OUT_CSV)
            for _, sr in df.iterrows():
                k = place_key_from_dfrow(sr)
                if k:
                    seen_keys.add(k)
        print(f"🔄 Reanudando con {len(seen_keys)} leads únicos ya guardados.")
        print(f"🔧 Áreas cargadas: {len(AREAS)}  |  Ej.: {AREAS[:5]}")
    except Exception as e:
        print(f"⚠️ Aviso al leer CSV: {e}")

    if len(seen_keys) >= MAX_LEADS_TOTAL:
        print(f"⚠️ Meta alcanzada ({MAX_LEADS_TOTAL}). Aumenta MAX_LEADS_TOTAL.")
        return

    driver = build_driver()
    driver.set_page_load_timeout(30)
    count = len(seen_keys)

    try:
        for area in AREAS:
            if count >= MAX_LEADS_TOTAL: break

            for kw in KEYWORDS:
                if count >= MAX_LEADS_TOTAL: break

                # Variantes de consulta para ampliar cobertura
                queries = [
                    f"{kw} in {area}, England",
                    f"{kw} {area}",
                    f"{kw} near {area}"
                ]

                for search_query in queries:
                    if count >= MAX_LEADS_TOTAL: break
                    print(f"\n🔎 Buscando: {search_query}")

                    driver.get("https://www.google.com/maps?hl=en")

                    try:
                        WebDriverWait(driver, 3).until(EC.element_to_be_clickable(
                            (By.XPATH, "//button//span[contains(text(), 'Accept all') or contains(text(), 'Aceptar todo')]")
                        )).click()
                    except:
                        pass

                    try:
                        wait = WebDriverWait(driver, 20)
                        input_box = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "input#searchboxinput, input[name='q']")))
                        input_box.click(); input_box.clear(); input_box.send_keys(search_query)
                        human(0.5, 1.0); input_box.send_keys(Keys.ENTER)
                    except TimeoutException:
                        print("❌ No se encontró la barra. Saltando...")
                        continue

                    try:
                        WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[role='feed']")))
                    except:
                        print("⚠️ No hubo resultados.")
                        continue

                    # Scroll para cargar más tarjetas (lazy-load)
                    try:
                        feed = driver.find_element(By.CSS_SELECTOR, "div[role='feed']")
                        for _ in range(SCROLL_STEPS):
                            driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", feed)
                            time.sleep(2.0)
                    except Exception:
                        pass

                    # Selector robusto de items
                    items = driver.find_elements(By.CSS_SELECTOR, "div[role='feed'] a[href*='/maps/place/']")
                    if not items:
                        items = driver.find_elements(By.CSS_SELECTOR, "a[href*='/maps/place/']")
                    print(f"   --> Encontrados {len(items)} items")

                    for item in items:
                        if count >= MAX_LEADS_TOTAL: break

                        try:
                            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", item)
                            time.sleep(0.5)
                            item.click()
                            try:
                                WebDriverWait(driver, 4).until(EC.url_contains("!3d"))
                            except:
                                pass
                            time.sleep(1.0)
                        except WebDriverException:
                            print("\n🛑 Navegador cerrado. Guardando y saliendo...")
                            raise
                        except Exception:
                            continue

                        data = extract_details(driver, kw, area)

                        if data and data["Name"]:
                            key = place_key_from_row(data) or f"URL:{data['Google_Maps_URL']}"
                            if key in seen_keys:
                                continue
                            if data["Latitude"] is None:
                                print(f"⚠️ Saltando {data['Name']} por coordenadas incorrectas.")
                                continue

                            append_row(OUT_CSV, data)   # << SOLO agrega, no reescribe CSV
                            seen_keys.add(key)
                            count += 1
                            porc = round((count / MAX_LEADS_TOTAL) * 100, 2)
                            print(f"✅ [{count}] {data['Name']} | {data['Phone'] or 'Sin Tlf'} | 📍 {data['Latitude']},{data['Longitude']}  | Progreso: {porc}%")

    except KeyboardInterrupt:
        print("\n🛑 Detenido por usuario.")
    finally:
        try:
            driver.quit()
        except Exception:
            pass
        print(f"👋 Fin. Total leads: {count}")

if __name__ == "__main__":
    main()