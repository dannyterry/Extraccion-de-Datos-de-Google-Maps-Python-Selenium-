Lead Generation Scraper: Extraccion de Datos de Google Maps (Python & Selenium)
Este repositorio contiene una herramienta de automatización desarrollada en Python para la extraccion de datos comerciales (Lead Generation) desde Google Maps. El sistema automatiza la busqueda, navegacion y recopilacion de informacion estrategica de empresas para analisis de mercado.



1. Objetivo del Proyecto
Automatizar el proceso de recoleccion de datos de contacto y ubicacion de negocios especificos por area geografica. El script permite obtener bases de datos limpias para campañas de marketing, prospeccion comercial o analisis de competencia.

2. Stack Tecnologico
Lenguaje: Python 3.x

Automatizacion: Selenium WebDriver

Gestion de Datos: Pandas

Entorno: Virtualenv (venv) para gestion de dependencias

3. Funcionalidades Principales
Busqueda Dinamica: Soporte para multiples palabras clave y locaciones (ej. "Roofer in Manchester").

Extraccion de Atributos:

Nombre del negocio y categoria.

Valoracion (Rating) y numero de reseñas.

Informacion de contacto (Telefono y sitio Web).

Datos geograficos (Direccion completa, Latitud y Longitud).

Manejo de Scroll Infinito: El script emula el comportamiento humano para cargar todos los resultados disponibles en el panel de Google Maps.

Sistema de Reanudacion: Logica para evitar duplicados y continuar procesos de extraccion interrumpidos.

4. Estructura del Proyecto
/src: Contiene los scripts principales (scraper.py para la extraccion y enricher.py para limpieza).

/data: Carpeta de salida para los archivos generados (CSV/Excel).

/config: Archivos de configuracion de entorno y selectores.

5. Proceso de Ejecucion
Configuracion de parametros (Keywords y Areas).

Inicializacion del Driver (Chrome/Edge en modo automatizado).

Extraccion iterativa de detalles por cada item encontrado.

Exportacion de datos a un archivo .xlsx estructurado y normalizado.

6. Resultados Logrados
Generacion de bases de datos de +250 leads por ejecucion en pocos minutos.

Estructuracion de datos georreferenciados para su posterior uso en herramientas de BI como Power BI o Looker Studio.