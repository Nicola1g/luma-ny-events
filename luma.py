import json, time, requests
from datetime import datetime
from html import escape
from math import radians, sin, cos, asin, sqrt
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://api.luma.com/discover/get-paginated-events"
LAT, LON = 40.7128, -74.0060          # Manhattan
MAX_MILES = 25                        # raggio massimo da Manhattan
SLUGS = ["tech", "ai", "crypto", "climate", "food", "arts",
         "fitness", "wellness", "running", "games", "books", "family"]
SEEN_FILE = Path("seen.json")
OUT_FILE = Path("nuovi_eventi.md")
HEADER = "# Nuovi eventi Luma - New York (tutte le categorie)\n\n"
IMG_WIDTH = 560                       # larghezza della foto, in pixel
NY = ZoneInfo("America/New_York")
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def fetch_events(slug=None, max_pages=120):
    entries, cursor = [], None
    for _ in range(max_pages):
        params = {"latitude": LAT, "longitude": LON, "pagination_limit": 50}
        if slug:
            params["slug"] = slug
        if cursor:
            params["pagination_cursor"] = cursor
        for attempt in range(3):
            r = requests.get(URL, params=params, timeout=30)
            if r.status_code in (403, 429):
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            r.raise_for_status()
        data = r.json()
        entries += data["entries"]
        if not data["has_more"]:
            return entries
        cursor = data["next_cursor"]
        time.sleep(1.5)
    raise RuntimeError(f"{slug or 'tutte'}: lista non finita dopo {max_pages} pagine")


def miles_from_center(ev):
    co = ev.get("coordinate")
    if not co:
        return None
    a = (sin(radians(co["latitude"] - LAT) / 2) ** 2
         + cos(radians(LAT)) * cos(radians(co["latitude"]))
         * sin(radians(co["longitude"] - LON) / 2) ** 2)
    return 3958.8 * 2 * asin(sqrt(a))


def inizio(ev):
    start = datetime.fromisoformat(ev["start_at"].replace("Z", "+00:00"))
    return start.astimezone(NY)


def luogo(ev):
    geo = ev.get("geo_address_info") or {}
    parti = [geo.get("address"), geo.get("city_state")]
    testo = ", ".join(p for p in parti if p) or "luogo non indicato"
    if geo.get("mode") == "obfuscated":
        testo += " (indirizzo visibile solo agli iscritti)"
    return testo


def condizioni(entry):
    ti = entry.get("ticket_info") or {}
    parti = ["gratis" if ti.get("is_free") else "a pagamento"]
    if ti.get("require_approval"):
        parti.append("serve approvazione")
    if ti.get("is_sold_out"):
        parti.append("esaurito")
    elif ti.get("spots_remaining") is not None:
        parti.append(f"{ti['spots_remaining']} posti rimasti")
    return ", ".join(parti)


def titolo_md(testo):
    # le parentesi quadre nel titolo romperebbero il link Markdown
    return (testo or "senza titolo").replace("[", "\\[").replace("]", "\\]")


def foto(ev, link):
    cover = ev.get("cover_url")
    if not cover:
        return ""
    alt = escape(ev.get("name") or "", quote=True)
    return (f'<a href="{link}"><img src="{escape(cover, quote=True)}" '
            f'width="{IMG_WIDTH}" alt="{alt}"></a>\n\n')


def riga_evento(entry, slugs, start):
    ev = entry["event"]
    link = f"https://luma.com/{ev['url']}"
    dist = miles_from_center(ev)
    dist_txt = f" · {dist:.1f} mi" if dist is not None else ""
    nomi = [h.get("name") for h in (entry.get("hosts") or [])]
    hosts = ", ".join([n for n in nomi if n][:3]) or "organizzatore n/d"
    cat = " + ".join(s.upper() for s in slugs) if slugs else "SENZA CATEGORIA"
    return (f"#### {start:%H:%M} · [{titolo_md(ev.get('name'))}]({link})\n\n"
            + foto(ev, link)
            + f"- 📍 {luogo(ev)}{dist_txt} · {cat}\n"
            + f"- 👤 {hosts} · {condizioni(entry)}\n\n")


def corpo_eventi(ordinati):
    testo, giorno_prec = "", None
    for v in ordinati:
        entry = v["entry"]
        ev = entry["event"]
        start = inizio(ev)
        if start.date() != giorno_prec:
            giorno_prec = start.date()
            testo += (f"### 🟧 {GIORNI[start.weekday()].capitalize()} "
                      f"{start.day} {MESI[start.month - 1]}\n\n")
        try:
            testo += riga_evento(entry, v["slugs"], start)
        except Exception as exc:       # un evento strano non deve fermare tutto
            print(f"ATTENZIONE: evento {ev.get('url')} non formattato ({exc})")
            testo += (f"#### {start:%H:%M} · [{titolo_md(ev.get('name'))}]"
                      f"(https://luma.com/{ev.get('url')})\n\n")
    return testo


def main():
    first_run = not SEEN_FILE.exists()
    seen = set() if first_run else set(json.loads(SEEN_FILE.read_text()))

    found = {}                          # api_id -> {"entry": ..., "slugs": [...]}
    for slug in [*SLUGS, None]:
        for e in fetch_events(slug):
            d = miles_from_center(e["event"])
            if d is not None and d > MAX_MILES:
                continue                # troppo lontano da Manhattan
            item = found.setdefault(e["api_id"], {"entry": e, "slugs": []})
            if slug and slug not in item["slugs"]:
                item["slugs"].append(slug)
        if slug is not None:
            time.sleep(2.5)

    new = {i: v for i, v in found.items() if i not in seen}

    if first_run:
        print(f"Primo avvio: salvati {len(found)} eventi come punto di partenza.")
    else:
        ordinati = sorted(new.values(), key=lambda v: v["entry"]["event"]["start_at"])
        corpo = corpo_eventi(ordinati)
        print(corpo.strip() or "Nessun evento nuovo.")
        print(f"\nControllati {len(found)} eventi, nuovi: {len(new)}.")
        if ordinati:
            ora = datetime.now(NY)
            titolo = (f"## 🟦 Controllo del {ora.day} {MESI[ora.month - 1]} {ora.year}, "
                      f"{ora:%H:%M} · {len(ordinati)} nuovi\n\n")
            vecchio = OUT_FILE.read_text() if OUT_FILE.exists() else ""
            if vecchio.startswith("# Nuovi eventi Luma"):
                _, _, vecchio = vecchio.partition("\n\n")
            OUT_FILE.write_text(HEADER + titolo + corpo + "---\n\n" + vecchio)

    SEEN_FILE.write_text(json.dumps(sorted(seen | set(found))))


if __name__ == "__main__":
    main()