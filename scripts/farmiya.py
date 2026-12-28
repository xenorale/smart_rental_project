import json
import re
from collections import defaultdict

import httpx

from server.places import address_index
from server.routing import DATA


def key(address):
    return re.sub(r"\b(?:улица|ул\.|д\.|проспект|пр-т)\s*|\s+", "", address.lower().replace("ё","е"))


def pharmacies(html):
    homes = defaultdict(set)
    for address, lat, lon, _ in address_index():
        homes[key(address)].add((lat,lon))
    for block in html.split('class="d-stores__item-wr"'):
        match = re.search(r'd-stores__s-name link--blue-dark">([^<]+)</span><br>\s*([^<]+)',block)
        badge = re.search(r'rating-badge/(\d+)',block)
        if match and badge and len(homes[key(match[2])]) == 1:
            lat,lon = next(iter(homes[key(match[2])]))
            yield ["pharmacy",match[1]+" · "+match[2],lat,lon,"farmiya",badge[1]]


if __name__ == "__main__":
    response = httpx.get("https://farmiya.ru/pharmacies/voronezh",follow_redirects=True)
    response.raise_for_status()
    rows = list(pharmacies(response.text))
    if not rows:
        raise ValueError("Не удалось сопоставить аптеки")
    (DATA/"farmiya.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
