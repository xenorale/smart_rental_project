import json
import re
from collections import defaultdict
from html import unescape

import httpx

from server.places import address_index
from server.routing import DATA


def key(address):
    address = unescape(address).casefold().replace("ё","е")
    address = re.sub(r",\s*пом\.\s*[\d/]+\s*$", "", address)
    address = re.sub(r"\bпер\.\s*", "переулок ", address)
    address = re.sub(r"\bпр-т\b", "проспект", address)
    return re.sub(r"\b(?:улица\b|ул\.|д\.(?=\s*\d))|\s+", "", address)


def pharmacies(html):
    homes = defaultdict(set)
    for address, lat, lon, _ in address_index():
        homes[key(address)].add((lat,lon))
    seen = set()
    for block in html.split('class="d-stores__item-wr"')[1:]:
        match = re.search(r'd-stores__s-name[^>]*>([^<]+)</span>\s*<br\s*/?>\s*([^<]+)',block)
        badge = re.search(r'rating-badge/(\d+)',block)
        if not match or not badge or badge[1] in seen:
            continue
        points = homes.get(key(match[2]),set())
        if len(points) != 1:
            continue
        lat,lon = next(iter(points))
        seen.add(badge[1])
        title = unescape(match[1].strip()+" · "+match[2].strip())
        yield ["pharmacy",title,lat,lon,"farmiya",badge[1]]


if __name__ == "__main__":
    response = httpx.get("https://farmiya.ru/pharmacies/voronezh",follow_redirects=True)
    response.raise_for_status()
    rows = list(pharmacies(response.text))
    if not rows:
        raise ValueError("Не удалось сопоставить аптеки")
    (DATA/"farmiya.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
