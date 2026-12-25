"""Импорт объявлений с площадок аренды: Cian, Avito и вставленный HTML.

Прямая загрузка страниц ограничена антибот-защитой площадок, поэтому модуль
поддерживает два сценария: запрос по URL (если сайт отвечает) и разбор HTML,
который пользователь сохранил из браузера (Ctrl+S) или скопировал вручную.
Объявления нормализуются к схеме демо-каталога и координаты определяются
по адресу через индекс OpenStreetMap.
"""

import json
import re

import httpx

from .catalog import IMPORTED
from .places import address_index, words

SOURCES = {
    "cian": {"label": "Cian", "url": "https://cian.ru/cat.php?deal_type=rent&engine_version=2&offer_type=flat"},
    "avito": {"label": "Avito", "url": "https://www.avito.ru/voronezh/kvartiry/sdam/arenda"},
}

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.7",
}

_LD_BLOCK = re.compile(r'<script[^>]+application/ld\+json[^>]*>\s*(.*?)\s*</script>', re.S | re.I)
_BLOCKED = re.compile(r'captcha|anticat|доступ\s+ограничен|unusual\s+traffic', re.I)
_ROOMS = re.compile(r'(студи|(\d)\s*-\s*комнат)')
_AREA = re.compile(r'(\d+(?:[.,]\d+)?)\s*(?:м²|м2|кв\.?\s*м\b)', re.I)
_FLOOR = re.compile(r'(?:этаж\s*[:\-]?\s*)?(\d{1,2})\s*(?:из|/)\s*(\d{1,2})', re.I)
_PRICE = re.compile(r'(\d[\d\s]{3,})\s*(?:₽|руб|rub)', re.I)
_DIGITS = re.compile(r'\d+')


class SourceBlocked(Exception):
    """Площадка ответила страницей с антибот-защитой."""


def json_ld_offers(html):
    """Достаёт Offer-объекты из JSON-LD блоков страницы."""
    seen = set()

    def walk(node):
        if isinstance(node, list):
            for item in node:
                yield from walk(item)
        elif isinstance(node, dict):
            if id(node) in seen:
                return
            seen.add(id(node))
            kind = str(node.get("@type", ""))
            if kind in ("Offer", "Accommodation", "Product", "Apartment") and ("name" in node or "price" in node):
                yield node
            for value in node.values():
                if isinstance(value, (list, dict)):
                    yield from walk(value)

    for block in _LD_BLOCK.findall(html):
        try:
            yield from walk(json.loads(block))
        except json.JSONDecodeError:
            continue


def _price_from(offer, text):
    raw = offer.get("price")
    if isinstance(raw, (int, float)) and 3000 <= raw <= 1_000_000:
        return int(raw)
    if isinstance(raw, str):
        match = _PRICE.search(raw)
        if match:
            value = int(re.sub(r"\D", "", match.group(1)))
        else:
            digits = _DIGITS.findall(raw)
            value = int("".join(digits)) if digits else 0
        if 3000 <= value <= 1_000_000:
            return value
    match = _PRICE.search(text)
    if match:
        value = int(re.sub(r"\D", "", match.group(1)))
        if 3000 <= value <= 1_000_000:
            return value
    return None


def parse_offer(offer, source, url=None):
    """Приводит Offer из JSON-LD к схеме каталога. Возвращает None, если цена не распознана."""
    name = str(offer.get("name") or "")
    description = str(offer.get("description") or "")
    text = f"{name} {description}"
    price = _price_from(offer, text)
    if price is None:
        return None

    rooms_match = _ROOMS.search(text.casefold())
    rooms = 0 if rooms_match and rooms_match.group(1) == "студи" else int(rooms_match.group(2)) if rooms_match else None
    if rooms is not None:
        rooms = min(rooms, 4)

    area_match = _AREA.search(text)
    area = round(float(area_match.group(1).replace(",", "."))) if area_match else None

    floor_match = _FLOOR.search(text)
    floor_number = int(floor_match.group(1)) if floor_match else None
    floors = int(floor_match.group(2)) if floor_match else None

    return {
        "address": _address_from(text) or name or "Адрес не распознан",
        "price": price,
        "rooms": rooms,
        "area": area,
        "floor_number": floor_number,
        "floors": floors,
        "floor": f"{floor_number} из {floors}" if floor_number and floors else "—",
        "url": url or offer.get("url"),
    }


_STREET_ADDRESS = re.compile(
    r"((?:улица|ул\.?|проспект|пр\.?|переулок|пер\.?|набережная|бульвар|шоссе|площадь|проезд)?\s*"
    r"[А-Яа-яЁё][\w\s\-]{2,40}?)\s*,\s*(\d{1,4}\s?[а-яё]?(?:\s*(?:/|к|корп)\.?\s*\d{1,3})?)",
    re.I,
)


def _address_from(text):
    """Ищет «улица, дом» в тексте объявления; иначе — самый похожий на адрес фрагмент."""
    match = _STREET_ADDRESS.search(text)
    if match:
        street = re.sub(r"\s+", " ", match.group(1)).strip(" .,-")
        number = re.sub(r"\s+", "", match.group(2))
        return f"{street}, {number}"
    cleaned = re.sub(r"\s+", " ", text)
    best = ""
    for segment in re.split(r"[,.]| — | - ", cleaned):
        segment = segment.strip()
        if any(character.isdigit() for character in segment) and 8 <= len(segment) <= 60 and len(segment) > len(best):
            best = segment
    return best or None


_GEO_STOP = {"улица", "ул", "проспект", "пр", "переулок", "пер", "площадь", "пл", "набережная", "бульвар", "шоссе", "дом", "корпус", "к", "область"}


def geocode(address):
    """Ищет координаты адреса в индексе OpenStreetMap. Возвращает (lat, lon) или None."""
    tokens = [token for token in words(address) if token not in _GEO_STOP]
    if not tokens:
        return None
    for _, lat, lon, terms in address_index():
        if all(token in terms for token in tokens):
            return lat, lon
    return None


def fetch_html(url):
    """Загружает HTML страницы. Бросает SourceBlocked, если сработала антибот-защита."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("Некорректный адрес страницы")
    with httpx.Client(timeout=20, follow_redirects=True, headers=BROWSER_HEADERS, trust_env=False) as client:
        response = client.get(url)
    body = response.text
    if response.status_code in (401, 403, 429) or _BLOCKED.search(body):
        raise SourceBlocked("Площадка не отдаёт страницу автоматически. Сохраните её из браузера (Ctrl+S) и вставьте HTML")
    response.raise_for_status()
    return body


def import_listings(source, html=None, url=None):
    """Разбирает страницу и добавляет объявления в каталог импорта."""
    if source not in SOURCES:
        raise ValueError("Неизвестная площадка")
    if url:
        html = fetch_html(url)
    if not html:
        raise ValueError("Нужен URL страницы или её HTML")

    imported = skipped = 0
    for offer in json_ld_offers(html):
        parsed = parse_offer(offer, source, url)
        if parsed is None or parsed["price"] is None:
            skipped += 1
            continue
        key = (parsed["address"].casefold(), parsed["price"], parsed["rooms"], parsed["area"])
        if any(existing["import_key"] == key for existing in IMPORTED.values()):
            skipped += 1
            continue
        coords = geocode(parsed["address"])
        if coords is None:
            skipped += 1
            continue
        lat, lon = coords
        home = {
            "id": f"{source}-{len(IMPORTED) + 1}",
            "address": parsed["address"],
            "district": None,
            "lat": lat,
            "lon": lon,
            "price": parsed["price"],
            "rooms": parsed["rooms"],
            "area": parsed["area"],
            "floor": parsed["floor"],
            "floor_number": parsed["floor_number"],
            "floors": parsed["floors"],
            "commission": None,
            "photo": None,
            "photo_number": None,
            "source": source,
            "import_key": key,
            "offers": [{"name": SOURCES[source]["label"], "price": parsed["price"]}],
        }
        IMPORTED[home["id"]] = home
        imported += 1
    return {"imported": imported, "skipped": skipped, "total": len(IMPORTED)}


def clear_import():
    IMPORTED.clear()
    return {"total": 0}


def sources_status():
    return [
        {"id": key, "label": value["label"], "url": value["url"], "imported": sum(1 for home in IMPORTED.values() if home["source"] == key)}
        for key, value in SOURCES.items()
    ]