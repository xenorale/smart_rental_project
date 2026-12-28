import os
import re
from urllib.parse import urlsplit

import httpx
from ddgs import DDGS
from ddgs.exceptions import DDGSException
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field

from .updates import district_at, updates, exact
from .places import address_index, words
from .environment import surroundings, passport
from ddgs.exceptions import TimeoutException, RatelimitException
from .search import DISTRICTS

router = APIRouter()


@router.get("/api/addresses")
def addresses(q: str = Query(min_length=2, max_length=100)):
    tokens = [w for w in words(q) if w not in {"воронеж", "ул", "улица", "д", "дом", "г"}]
    if not tokens:
        return []
    matches = []
    for i, (name, _, _, terms) in enumerate(address_index()):
        if all(any(t.startswith(w) for t in terms) for w in tokens):
            matches.append((sum(w not in terms for w in tokens) + (2 if tokens[-1].isdigit() and name.split(", ")[-1] != tokens[-1] else 0), len(name), i, name))
    return [{"id": i, "name": name} for _, _, i, name in sorted(matches)[:7]]


def house(index):
    if not 0 <= index < len(address_index()):
        raise HTTPException(404, "Дом не найден")
    return address_index()[index]


@router.get("/api/area/{index}")
def area(index: int):
    name, lat, lon, _ = house(index)
    return {"name": name, "places": surroundings(lat, lon), "districts": DISTRICTS, "district": district_at(lat, lon)}


@router.get("/api/updates/{index}")
def headlines(index: int, district: str = ""):
    if district and district not in DISTRICTS:
        raise HTTPException(422, "Неизвестный район")
    return updates(house(index)[0], district)


@router.get("/api/passport/{index}")
def building(index: int):
    return passport(house(index)[0])


class Check(BaseModel):
    index: int
    flat: str = Field(default="", pattern=r"^[0-9]{0,5}$")
    district: str = ""


def search_web(query):
    key = os.getenv("BRAVE_SEARCH_KEY")
    if key:
        response = httpx.get("https://api.search.brave.com/res/v1/web/search",
                             headers={"X-Subscription-Token": key},
                             params={"q": query, "search_lang": "ru", "count": 10, "freshness": "pm"}, timeout=10)
        response.raise_for_status()
        return [(r["url"], r["description"]) for r in response.json().get("web", {}).get("results", [])]
    rows = DDGS(timeout=6).text(query, region="ru-ru", timelimit="m", backend="yandex,bing,duckduckgo", max_results=10)
    return [(r["href"], r["body"]) for r in rows]


@router.post("/api/evidence")
def evidence(check: Check):
    name, _, _, terms = house(check.index)
    if check.district and (check.district not in DISTRICTS or check.flat):
        raise HTTPException(422, "Проверьте район")
    target = check.district + " район" if check.district else name
    if check.flat:
        target += ", кв. " + check.flat
    query = "Воронеж " + target + " отзывы " + ("жителей" if check.district else "жильцов")
    try:
        rows = search_web(query)
    except (TimeoutException, httpx.TimeoutException):
        reason = "Поисковики не успели ответить. Попробуйте ещё раз через минуту."
    except RatelimitException:
        reason = "Поисковик временно ограничил число запросов."
    except httpx.HTTPStatusError as exc:
        reason = f"Поисковый сервис отклонил запрос (HTTP {exc.response.status_code})."
    except DDGSException:
        reason = "Поисковики не отдали выдачу. Причину установить не удалось."
    except (httpx.HTTPError, ValueError, KeyError):
        reason = "Не удалось подключиться к поиску или прочитать ответ."
    else:
        reason = None
    if reason:
        return {"query": query, "failed": True, "reason": reason, "items": []}
    items = []
    seen = set()
    for url, body in rows:
        if not url.startswith(("https://", "http://")) or not urlsplit(url).hostname:
            continue
        body = re.sub("<[^>]+>", "", body)[:450]
        tokens = words(body)
        if not any(w.startswith("воронеж") for w in tokens):
            continue
        if check.district:
            if check.district.lower() not in tokens or "район" not in tokens:
                continue
        else:
            skip = {"ул", "улица", "д", "дом", "проспект", "пр", "пер", "переулок"}
            street = " ".join(w for w in terms if w not in skip)
            text = " ".join(w for w in tokens if w not in skip)
            number = name.rsplit(", ",1)[-1].lower()
            road = street.removesuffix(" "+number)
            if not exact(" ".join(re.sub(r"\b(?:ул|улица|дом|проспект|пер|переулок)\b", "", body.lower().replace("ё","е")).split()), road, number):
                continue
            if check.flat and not re.search(rf"\b(?:кв|квартира)\s*{check.flat}\b", text):
                continue
        if body not in seen and re.search("живу|живём|живем|жильц|сосед|подъезд|шум|парков|двор|слышимость|жителей", body.lower()):
            items.append({"url": url, "text": body})
            seen.add(body)
    return {"query": query, "checked": len(rows), "items": items[:6]}
