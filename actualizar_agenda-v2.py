import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
import requests
from lxml import html

URL = "https://tvf90.com/agenda.html"
OUTPUT_FILE = "eventos.json"
DURACION_PARTIDO_MIN = 120  # 2 horas por defecto para calcular endTime

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://tvf90.com/",
    "Accept-Language": "es-ES,es;q=0.9",
}


def limpiar_texto(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def slugify(texto: str) -> str:
    texto = texto.lower()
    reemplazos = {
        "á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u", "ñ": "n"
    }
    for k, v in reemplazos.items():
        texto = texto.replace(k, v)
    texto = re.sub(r"[^a-z0-9]+", "-", texto).strip("-")
    return texto or "evento"


def calcular_fin(hora_inicio: str, duracion_min: int = DURACION_PARTIDO_MIN) -> str:
    if not hora_inicio or not re.match(r"^\d{1,2}:\d{2}$", hora_inicio):
        return ""
    hh, mm = map(int, hora_inicio.split(":"))
    base = datetime(2026, 1, 1, hh, mm) + timedelta(minutes=duracion_min)
    return base.strftime("%H:%M")


def separar_equipos(titulo: str):
    partes = re.split(r"\s+(?:vs\.?|v\/?s|-)\s+", titulo, maxsplit=1, flags=re.IGNORECASE)
    if len(partes) == 2:
        return partes[0].strip(), partes[1].strip()
    return titulo.strip(), ""


def extraer_competicion(bloque, texto_previo: str) -> str:
    # Intenta detectar encabezado de liga/competición cercano en el DOM o prefijo "Liga: Equipo A vs Equipo B"
    header = bloque.xpath(
        'ancestor::div[contains(@class,"cardsection")][1]//h3[1]'
        ' | preceding::*[self::h2 or self::h3 or self::h4][1]'
    )
    if header:
        comp = limpiar_texto(header[0].text_content())
        if comp and len(comp) <= 60:
            return comp

    if ":" in texto_previo:
        posible_liga, resto = texto_previo.split(":", 1)
        if 2 <= len(posible_liga.strip()) <= 45 and ("vs" in resto.lower() or "-" in resto):
            return posible_liga.strip()

    return "Agenda Deportiva"


def extraer_eventos():
    resp = requests.get(URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    tree = html.fromstring(resp.text)
    ahora_local = datetime.now().astimezone()
    fecha_hoy = ahora_local.strftime("%Y-%m-%d")
    fecha_compacta = ahora_local.strftime("%Y%m%d")

    bloques = tree.xpath(
        '//ul[contains(@class,"menu") or contains(@class,"agenda")]/li'
        ' | //table//tr[td]'
        ' | //div[contains(@class,"cardsection")]//div[contains(@class,"canal")]'
    )

    if not bloques:
        bloques = tree.xpath('//a[contains(@href, "stream=")]/ancestor::*[self::li or self::tr or self::div][1]')

    eventos = []
    vistos = set()

    for idx, bloque in enumerate(bloques):
        signals = []
        for a in bloque.xpath('.//a[@href]'):
            href = urljoin(URL, a.get("href", "").strip())
            label = limpiar_texto(a.text_content()) or f"Señal {len(signals) + 1}"
            if href and href != URL:
                signals.append({"label": label, "url": href})

        if not signals:
            continue

        texto_completo = limpiar_texto(" ".join(bloque.xpath('.//text()[not(ancestor::a)]')))
        hora_match = re.search(r"\b([01]?\d|2[0-3]):[0-5]\d\b", texto_completo)
        start_time = hora_match.group(0).zfill(5) if hora_match else ""
        end_time = calcular_fin(start_time)

        titulo_limpio = texto_completo
        if hora_match:
            titulo_limpio = limpiar_texto(titulo_limpio.replace(hora_match.group(0), "", 1).lstrip("-:|• "))

        competition = extraer_competicion(bloque, titulo_limpio)
        if titulo_limpio.lower().startswith(competition.lower() + ":"):
            titulo_limpio = limpiar_texto(titulo_limpio[len(competition) + 1:])

        if not titulo_limpio:
            continue

        team1, team2 = separar_equipos(titulo_limpio)
        clave = (fecha_hoy, start_time, team1.lower(), team2.lower())
        if clave in vistos:
            continue
        vistos.add(clave)

        event_id = f"{slugify(competition)}-{slugify(team1)}-vs-{slugify(team2)}-{fecha_compacta}-{idx + 1}"
        if not team2:
            event_id = f"{slugify(competition)}-{slugify(team1)}-{fecha_compacta}-{idx + 1}"

        eventos.append({
            "id": event_id,
            "team1": team1,
            "team2": team2,
            "competition": competition,
            "date": fecha_hoy,
            "startTime": start_time,
            "endTime": end_time,
            "signals": signals,
        })

    salida = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "source": URL,
        "total": len(eventos),
        "events": eventos,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)

    print(f"OK: {len(eventos)} eventos guardados en {OUTPUT_FILE}")


if __name__ == "__main__":
    extraer_eventos()
