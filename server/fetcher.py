"""Автосбор объявлений Циана через настоящий браузер (scripts/fetch-cian.cjs).

Циан блокирует автоматические запросы (headless-браузеры и голый HTTP),
поэтому сбор идёт через системный Chrome с живым IP. Текст карточки
разбирается на стороне сервера, поэтому логика парсинга покрыта юнит-тестами.
Координаты определяются по локальному индексу OSM, при неудаче — через
публичный Nominatim (не чаще одного запроса в секунду).
"""

import json
import re
import subprocess
import time
from pathlib import Path

import httpx

from .catalog import IMPORTED
from .sources import geocode

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fetch-cian.cjs"

_PRICE = re.compile(r"(\d[\d \u00a0]*)\s*₽\s*/\s*мес")
_ROOMS = re.compile(r"(студи|(\d)\s*-\s*комн)", re.I)
_AREA = re.compile(r"(\d+(?:[.,]\d+)?)\s*м²")
_FLOOR = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})\s*этаж")
_COMMISSION = re.compile(r"комиссия\s*(\d+)\s*%", re.I)
_NO_COMMISSION = re.compile(r"без\s+комиссии", re.I)
_LOCATION = re.compile(r"Воронежская область,\s*Воронеж,\s*(.+)", re.I)
_SKIP_LINES = {"Ещё фото", "Хорошая цена", "Низкая цена", "Только на Циан", "Срочная цена"}

NOMINATIM = "https://nominatim.openstreetmap.org/search"
_OFFER_URL = re.compile(r"/(?:offer|sale|apartment|flat|rent)/\d+")
_DIGIT_URL = re.compile(r"/\d{6,}")
_nominatim_cache: dict = {}


class FetchError(Exception):
    """Сборщик не смог получить объявления."""


def pick_offer_url(url, links):
    """Выбирает ссылку на объявление: явная, затем по паттерну, затем с длинным числом."""
    candidates = [url, *(links or [])]
    for href in candidates:
        if href and _OFFER_URL.search(href):
            return href.split("?")[0]
    for href in candidates:
        if href and _DIGIT_URL.search(href) and "cat.php" not in href and "search" not in href:
            return href.split("?")[0]
    return url


def parse_location(line):
    """«р-н Левобережный, Ростовская улица, 100БкБ» → (район, адрес)."""
    parts = [part.strip() for part in line.split(",") if part.strip()]
    district = None
    if parts and parts[0].lower().startswith("р-н"):
        district = parts[0][4:].strip() or None
        parts = parts[1:]
    parts = [part for part in parts if not part.lower().startswith("мкр")]
    return district, ", ".join(parts) or None


def parse_cian_card(text, url=None, photo=None, links=None):
    """Разбирает innerText карточки Циана. None, если цена или адрес не распознаны."""
    price_match = _PRICE.search(text)
    price = int(re.sub(r"\D", "", price_match.group(1))) if price_match else None
    if price is None or not 3_000 <= price <= 1_000_000:
        return None

    rooms_match = _ROOMS.search(text)
    rooms = 0 if rooms_match and rooms_match.group(1).lower().startswith("студи") else int(rooms_match.group(2)) if rooms_match else None
    if rooms is not None:
        rooms = min(rooms, 4)

    area_match = _AREA.search(text)
    area = round(float(area_match.group(1).replace(",", "."))) if area_match else None

    floor_match = _FLOOR.search(text)
    floor_number = int(floor_match.group(1)) if floor_match else None
    floors = int(floor_match.group(2)) if floor_match else None

    location_match = _LOCATION.search(text)
    district, address = parse_location(location_match.group(1)) if location_match else (None, None)

    commission_match = _COMMISSION.search(text)
    commission = int(commission_match.group(1)) if commission_match else (0 if _NO_COMMISSION.search(text) else None)

    return {
        "address": address,
        "price": price,
        "rooms": rooms,
        "area": area,
        "floor_number": floor_number,
        "floors": floors,
        "floor": f"{floor_number} из {floors}" if floor_number and floors else "—",
        "district": district,
        "commission": commission,
        "url": pick_offer_url(url, links),
        "photo": photo,
    }


def geocode_online(address):
    """Резервный геокодер Nominatim; кэш и пауза 1.1 с по правилам использования."""
    if address in _nominatim_cache:
        return _nominatim_cache[address]
    coords = None
    try:
        response = httpx.get(
            NOMINATIM,
            params={"q": address + ", Воронеж", "format": "json", "limit": 1},
            headers={"User-Agent": "BlizheRental/1.0 (учебный прототип)"},
            timeout=12,
            trust_env=False,
        )
        results = response.json() if response.status_code == 200 else []
        if results:
            coords = (float(results[0]["lat"]), float(results[0]["lon"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        results = []
    finally:
        time.sleep(1.1)
    _nominatim_cache[address] = coords
    return coords


def run_cian_fetch(pages=1):
    """Запускает браузерного сборщика и возвращает список карточек."""
    if not SCRIPT.exists():
        raise FetchError("Скрипт автоcбора не найден в scripts/fetch-cian.cjs")
    try:
        completed = subprocess.run(
            ["node", str(SCRIPT), f"--pages={pages}"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=ROOT,
        )
    except (subprocess.TimeoutExpired, OSError):
        raise FetchError("Сборщик не успел ответить — Cian может быть занят, повторите позже") from None
    try:
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        raise FetchError("Сборщик не вернул данные") from None
    if payload.get("blocked") or not payload.get("ok") or not payload.get("offers"):
        message = payload.get("failure") or ("Cian временно блокирует автоматический доступ — повторите позже или импортируйте HTML вручную")
        raise FetchError(message)
    return payload["offers"]


def import_cian_offers(cards):
    """Нормализует карточки Циана и добавляет их в каталог импорта."""
    imported = skipped = 0
    for card in cards:
        parsed = parse_cian_card(card.get("text", ""), card.get("url"), card.get("photo"), card.get("links"))
        if parsed is None or parsed["address"] is None:
            skipped += 1
            continue
        key = (parsed["address"].casefold(), parsed["price"], parsed["rooms"], parsed["area"])
        if any(existing["import_key"] == key for existing in IMPORTED.values()):
            skipped += 1
            continue
        coords = geocode(parsed["address"]) or geocode_online(parsed["address"])
        if coords is None:
            skipped += 1
            continue
        lat, lon = coords
        home = {
            "id": f"cian-{len(IMPORTED) + 1}",
            "address": parsed["address"],
            "district": parsed["district"],
            "lat": lat,
            "lon": lon,
            "price": parsed["price"],
            "rooms": parsed["rooms"],
            "area": parsed["area"],
            "floor": parsed["floor"],
            "floor_number": parsed["floor_number"],
            "floors": parsed["floors"],
            "commission": parsed["commission"],
            "photo": parsed["photo"],
            "photo_number": None,
            "source": "cian",
            "url": parsed["url"],
            "import_key": key,
            "offers": [{"name": "Cian", "price": parsed["price"]}],
        }
        IMPORTED[home["id"]] = home
        imported += 1
    return {"imported": imported, "skipped": skipped, "total": len(IMPORTED)}