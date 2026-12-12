import json
from datetime import datetime, timezone
from urllib.parse import urljoin
import requests
from lxml import html

URL = "https://tvf90.com/agenda.html"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
    "Referer": "https://tvf90.com/",
}


def fetch_html(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    print(f"HTTP status: {resp.status_code} | final URL: {resp.url} | bytes: {len(resp.content)}")
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    return resp.text


def parse_events(raw_html: str) -> list[dict]:
    tree = html.fromstring(raw_html)
    title = " ".join(tree.xpath("//title/text()")).strip()
    print(f"Title: {title}")
    print(f"Total links <a>: {len(tree.xpath('//a[@href]'))} | Total <script>: {len(tree.xpath('//script'))}")

    candidates = tree.xpath(
        "//*[contains(@class, 'agenda') or contains(@class, 'event') or contains(@class, 'match') or contains(@class, 'partido')]//li"
        " | //*[contains(@class, 'agenda') or contains(@class, 'event') or contains(@class, 'match') or contains(@class, 'partido')]//div[a]"
        " | //table//tr[td]"
    )
    print(f"Candidatos encontrados: {len(candidates)}")

    events = []
    for idx, node in enumerate(candidates, start=1):
        text_parts = [t.strip() for t in node.xpath(".//text()") if t.strip()]
        full_text = " ".join(text_parts)
        if not full_text:
            continue

        links = []
        for a in node.xpath(".//a[@href]"):
            href = urljoin(URL, a.get("href", "").strip())
            label = " ".join(a.xpath(".//text()")).strip() or f"Señal {len(links) + 1}"
            if href and not href.startswith("javascript:"):
                links.append({"name": label, "url": href})

        events.append({
            "id": f"ev-{idx}",
            "rawText": full_text,
            "channels": links,
        })

    return events


def main() -> None:
    raw_html = fetch_html(URL)
    events = parse_events(raw_html)
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "source": URL,
        "total": len(events),
        "events": events,
    }
    with open("eventos.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Guardados {len(events)} eventos en eventos.json")


if __name__ == "__main__":
    main()
