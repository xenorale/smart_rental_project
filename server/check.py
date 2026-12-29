import os
import re
from functools import lru_cache
from html import unescape
from urllib.parse import urlsplit

import httpx
from ddgs import DDGS
from ddgs.exceptions import DDGSException
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field

from .updates import district_at, exact, house_number
from .places import address_index, words
from .routing import road_graph
from .environment import surroundings, passport
from ddgs.exceptions import TimeoutException, RatelimitException
from .search import DISTRICTS

router = APIRouter()


@lru_cache(maxsize=1)
def search_index():
    result = []
    for name, *_ in address_index():
        street, number = name.rsplit(", ", 1)
        result.append((name, words(street), house_number(number.lower())))
    return result


@router.get("/api/addresses")
def addresses(q: str = Query(min_length=2, max_length=100)):
    q = house_number(q.lower().strip())
    q = re.sub(r"\bпр-т\b", "проспект", q)
    q = re.sub(r"\bул\.?(?=\s|$)", "улица", q)
    q = re.sub(r"\bпер\.?(?=\s|$)", "переулок", q)
    suffix = re.search(r"(?:^|[,\s])(?:д(?:ом)?\.?\s*)?(\d+[\w/]*(?: с\d+)?)$",q)
    number = suffix[1] if suffix else ""
    tokens = [w for w in words(q[:suffix.start()] if suffix else q) if w not in {"воронеж","г","д","дом"}]
    if not tokens:
        return []
    matches = []
    for i, (name, street, house_no) in enumerate(search_index()):
        if number and not house_no.startswith(number):
            continue
        if not all(any(t.startswith(w) for t in street) for w in tokens):
            continue
        partial = sum(w not in street for w in tokens)
        exact_name = name.casefold() == q
        exact_match = exact_name or bool(number and number == house_no and not partial)
        matches.append((not exact_name, not exact_match, house_no != number, partial, len(name), i, name))
    return [{"id": i, "name": name, "exact": not partial_match}
            for _, partial_match, _, _, _, i, name in sorted(matches)[:7]]


def house(index):
    if not 0 <= index < len(address_index()):
        raise HTTPException(404, "Дом не найден")
    return address_index()[index]


@router.get("/api/area/{index}")
def area(index: int):
    name, lat, lon, _ = house(index)
    places = surroundings(lat, lon)
    graph = road_graph()
    times = graph.times_to(lat, lon, "walk", 1800)

    def with_path(item):
        result = dict(item)
        if item["minutes"] is not None:
            result["path"] = graph.walk_path(*item["point"], times)
        if item.get("alternatives"):
            result["alternatives"] = [with_path(other) for other in item["alternatives"]]
        return result

    return {"name": name, "center":[lat,lon], "places": [with_path(p) for p in places],
            "districts": DISTRICTS, "district": district_at(lat, lon)}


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
    name = house(check.index)[0]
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
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        reason = "Не удалось подключиться к поиску или прочитать ответ."
    else:
        reason = None
    if reason:
        return {"query": query, "failed": True, "reason": reason, "items": []}
    items = []
    seen = set()
    for url, body in rows:
        if not isinstance(url,str) or not isinstance(body,str):
            continue
        try:
            if not url.startswith(("https://", "http://")) or not urlsplit(url).hostname:
                continue
        except ValueError:
            continue
        body = " ".join(unescape(re.sub("<[^>]+>", "", body)).split())[:450]
        tokens = words(body)
        if not any(w.startswith("воронеж") for w in tokens):
            continue
        if check.district:
            if not re.search(r"\b"+re.escape(check.district[:-2])+r"\w*\s+район\w*\b",body,re.I):
                continue
        else:
            street, number = name.lower().replace("ё","е").rsplit(", ",1)
            road = re.sub(r"\b(?:улица|проспект|переулок)\b", "", street).strip()
            text = house_number(body.lower().replace("ё","е"))
            text = " ".join(re.sub(r"\b(?:ул|улица|проспект|пер|переулок)\b\.?", "", text).split())
            match = exact(text,road,house_number(number))
            if not match:
                continue
            if check.flat and not re.match(rf"[\s,;]*(?:кв\.?|квартира)\s*№?\s*{check.flat}(?![\w/])", text[match.end():]):
                continue
        if body not in seen and re.search("живу|живём|живем|жильц|сосед|подъезд|шум|парков|двор|слышимость|жителей", body.lower()):
            items.append({"url": url, "text": body})
            seen.add(body)
    return {"query": query, "checked": len(rows), "items": items[:6]}
