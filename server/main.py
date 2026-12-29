import asyncio
import sqlite3
from .history import merge_archive
from datetime import date
import json
import os
import re
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .check import router, house
from .updates import candidates
from .digest import classify, digest
from .catalog import IMPORTED, PLACES, all_homes
from .fetcher import FetchError, import_cian_offers, run_cian_fetch
from .live_routes import YANDEX_KEY
from .place_reviews import PlaceReviewsError, place_reviews
from .places import suggest
from .property_notes import notes_for
from .routing import DATA
from .search import DISTRICTS, Search, find_homes
from .sources import SourceBlocked, clear_import, import_listings, sources_status

ROOT = Path(__file__).resolve().parents[1]
MODEL = os.getenv("RENTAL_MODEL", "qwen2.5:1.5b")
OLLAMA = os.getenv("RENTAL_OLLAMA_URL", "http://127.0.0.1:11435")
model_lock = asyncio.Lock()
SUMMARY_CACHE_LIMIT = 64
summaries: dict = {}
app = FastAPI(title="Ближе")


@app.get("/api/config")
def config():
    return {"places": PLACES, "districts": DISTRICTS, "model": MODEL, "traffic_configured": bool(YANDEX_KEY), "sources": sources_status()}


@app.get("/api/places")
def places(q: str = Query(max_length=80, default="")):
    return suggest(q)


@app.get("/api/health")
def health():
    return {"status": "ok", "homes": len(all_homes()), "imported": len(IMPORTED), "model": MODEL}


@app.get("/api/map")
def map_data():
    return FileResponse(
        DATA / "voronezh-map.json.gz",
        media_type="application/json",
        headers={"Content-Encoding": "gzip", "Cache-Control": "public, max-age=86400"},
    )


@app.post("/api/search")
def search(query: Search):
    return find_homes(query)


@app.get("/api/homes/{home_id}")
def details(home_id: str):
    home = all_homes().get(home_id)
    if home is None:
        raise HTTPException(404, "Такой квартиры нет")
    return {"sections": notes_for(home)}


class ImportRequest(BaseModel):
    source: Literal["cian", "avito"]
    url: str | None = Field(default=None, max_length=500)
    html: str | None = Field(default=None, max_length=2_000_000)


@app.get("/api/sources")
def sources():
    return sources_status()


@app.post("/api/import")
async def import_endpoint(request: ImportRequest):
    try:
        result = await asyncio.to_thread(import_listings, request.source, request.html, request.url)
    except SourceBlocked as error:
        raise HTTPException(422, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except httpx.HTTPError as error:
        raise HTTPException(502, "Площадка не ответила. Попробуйте вставить HTML сохранённой страницы") from error
    if not result["imported"]:
        raise HTTPException(422, "На странице не найдено объявлений с ценой и адресом в Воронеже")
    return result


@app.delete("/api/import")
def clear_import_endpoint():
    return clear_import()


SUMMARY_SCHEMA = {
    "type": "object",
    "required": ["pros", "cons"],
    "properties": {
        key: {"type": "array", "items": {
            "type": "object", "required": ["source", "quote"],
            "properties": {"source": {"type": "integer"}, "quote": {"type": "string"}},
            "additionalProperties": False,
        }} for key in ("pros", "cons")
    },
    "additionalProperties": False,
}


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def verified_quotes(payload, reviews):
    result = {"pros": [], "cons": []}
    seen = set()
    normalized_reviews = [normalize(review) for review in reviews]
    if not isinstance(payload, dict):
        return result
    for key in result:
        if not isinstance(payload.get(key),list):
            continue
        for item in payload[key][:3]:
            if not isinstance(item,dict) or not isinstance(item.get("quote"),str) or "source" not in item:
                continue
            source, quote = item["source"], normalize(item["quote"])
            if type(source) is int and 1 <= source <= len(reviews) and len(quote) >= 8 and quote in normalized_reviews[source - 1] and source not in seen:
                result[key].append({"source": source, "quote": quote})
                seen.add(source)
    return result


def remember_summary(key, value):
    if len(summaries) >= SUMMARY_CACHE_LIMIT:
        summaries.pop(next(iter(summaries)))
    summaries[key] = value


async def ollama_pros_cons(reviews):
    """Просит локальную модель расписать отзывы на плюсы и минусы с проверяемыми цитатами."""
    text = "\n".join(f"{index}. {review}" for index, review in enumerate(reviews, 1))
    async with model_lock:
        async with httpx.AsyncClient(timeout=55, trust_env=False) as client:
            response = await client.post(f"{OLLAMA}/api/chat", json={
                "model": MODEL,
                "stream": False,
                "keep_alive": 0,
                "format": SUMMARY_SCHEMA,
                "options": {"num_gpu": 0, "num_thread": 4, "num_ctx": 4096, "num_predict": 650, "temperature": 0},
                "messages": [
                    {"role": "system", "content": "Распредели исходные отзывы в pros (плюсы) и cons (минусы). В каждом пункте укажи source (номер отзыва) и quote (дословное предложение на русском). Скопируй предложения точно, без пересказа. Каждый отзыв используй один раз. Формат JSON."},
                    {"role": "user", "content": text},
                ],
            })
            response.raise_for_status()
        payload = json.loads(response.json()["message"]["content"])
    result = verified_quotes(payload, reviews)
    if not result["pros"] and not result["cons"]:
        raise ValueError("No verified excerpts")
    return {**result, "model": MODEL}


@app.post("/api/homes/{home_id}/summary")
async def summary(home_id: str, scope: Literal["flat", "building", "district"] = "building"):
    home = all_homes().get(home_id)
    if home is None:
        raise HTTPException(404, "Такой квартиры нет")
    key = (home_id, scope)
    if key in summaries:
        return summaries[key]
    reviews = notes_for(home)[scope]["reviews"]
    if not reviews:
        raise HTTPException(422, "Для этого раздела отзывов пока нет")
    try:
        result = await ollama_pros_cons(reviews)
    except httpx.HTTPError as error:
        raise HTTPException(503, "Локальная модель недоступна. Исходные отзывы можно прочитать ниже") from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise HTTPException(502, "Модель не вернула проверяемые цитаты. Исходные отзывы доступны ниже") from error
    remember_summary(key, result)
    return summaries[key]


@app.post("/api/autofetch")
async def autofetch(pages: int = Query(default=1, ge=1, le=3)):
    """Автоматически собирает свежие объявления Циана через настоящий браузер."""
    try:
        cards = await asyncio.to_thread(run_cian_fetch, pages)
    except FetchError as error:
        raise HTTPException(502, str(error)) from error
    result = await asyncio.to_thread(import_cian_offers, cards)
    if not result["imported"]:
        raise HTTPException(422, "Не удалось добавить объявления — возможно, они уже есть в каталоге")
    return result


@app.get("/api/places/reviews")
async def place_reviews_endpoint(
    address: str = Query(min_length=5, max_length=200),
    with_summary: bool = False,
):
    """Отзывы о месте из Яндекс Карт: координаты адреса и организации рядом."""
    try:
        data = (await asyncio.to_thread(place_reviews, address)).copy()
    except PlaceReviewsError as error:
        raise HTTPException(502, str(error)) from error
    data["summary"] = None
    if with_summary:
        reviews = [review for organization in data["organizations"] for review in organization["reviews"]]
        if reviews:
            try:
                data["summary"] = await ollama_pros_cons(reviews[:12])
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                pass
    return data


@app.get("/api/updates/{index}")
async def housing_digest(index: int, district: str = "", days: int = 180, nearby: bool = False):
    if days not in (30,180):
        raise HTTPException(422, "Неизвестный период")
    if district and district not in DISTRICTS:
        raise HTTPException(422, "Неизвестный район")
    name, lat, lon, _ = house(index)
    data = await asyncio.to_thread(candidates, name, district, days, (lat,lon) if nearby else None)
    try:
        await asyncio.to_thread(merge_archive, data, days)
    except (sqlite3.Error, OSError):
        data["archive_error"] = True
    rows = data["items"]
    result = {"archived": data.get("archived", 0), "archive_error": data.get("archive_error", False),
              "target": data["target"], "checks": data["checks"], "groups": [], "matched": len(rows)}
    if not rows:
        return result
    key = ("digest", data["target"], tuple((r["url"], r["text"], r["date"], r["topic"],
                                            r.get("address", "")) for r in rows))
    async with model_lock:
        if key not in summaries:
            decisions = {}
            try:
                start = 0
                while start < len(rows):
                    batch = rows[start:start+8]
                    window = (date.today()-date.fromisoformat(batch[0]["date"])).days // 30
                    batch = [row for row in batch if (date.today()-date.fromisoformat(row["date"])).days // 30 == window]
                    labels = await classify(batch,data["target"],OLLAMA,MODEL)
                    for i in range(len(batch)):
                        decisions[str(start+i)] = labels[str(i)]
                    start += len(batch)
                remember_summary(key,digest(data,decisions))
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                return {**result, "unavailable": True, "unclassified": rows[:8]}
        return {**result,"groups":summaries[key],"model":MODEL}


app.include_router(router)


@app.post("/api/analyse")
async def analyse(reviews: list[str]):
    if not 1 <= len(reviews) <= 6 or any(not r.strip() or len(r) > 450 for r in reviews):
        raise HTTPException(422, "Можно передать до шести фрагментов по 450 символов")
    try:
        return await ollama_pros_cons(reviews)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise HTTPException(503, "Модель не смогла выделить точные цитаты. Проверьте исходные тексты")


if (ROOT / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "dist", html=True), name="web")