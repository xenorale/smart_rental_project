"""Отзывы о месте из Яндекс Карт (scripts/yandex-reviews.cjs) с кэшем по адресу.

У Яндекса нет публичного API отзывов, поэтому скрипт открывает карты в
настоящем браузере: находит координаты адреса и организации рядом,
собирает их отзывы со серверных страниц /reviews/.
"""

import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "yandex-reviews.cjs"
CACHE_TTL = 6 * 3600
cache: dict = {}


class PlaceReviewsError(Exception):
    """Не удалось собрать данные о месте."""


def cached(address):
    entry = cache.get(address)
    if entry and time.time() - entry["time"] < CACHE_TTL:
        return entry["data"]
    return None


def place_reviews(address):
    """Возвращает {coords, organizations} для адреса; результат кэшируется."""
    existing = cached(address)
    if existing is not None:
        return existing
    if not SCRIPT.exists():
        raise PlaceReviewsError("Скрипт отзывов не найден в scripts/yandex-reviews.cjs")
    try:
        completed = subprocess.run(
            ["node", str(SCRIPT), address],
            capture_output=True, encoding="utf-8", errors="replace", timeout=240, cwd=ROOT,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise PlaceReviewsError("Сборщик отзывов недоступен или не успел ответить") from exc
    try:
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        raise PlaceReviewsError("Яндекс Карты не вернули данные о месте") from None
    if not payload.get("ok"):
        raise PlaceReviewsError(payload.get("failure") or "Не удалось собрать отзывы о месте")
    cache[address] = {"time": time.time(), "data": payload}
    return payload