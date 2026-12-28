import gzip
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html import unescape
from xml.etree import ElementTree as ET

import httpx
from shapely.geometry import Point, shape

from .routing import DATA

CHANNELS = {"rvkvoronezh": "Росводоканал", "moeonline": "МОЁ! Online",
            "typicalvoronezh": "Типичный Воронеж", "bloknot_vrn": "Блокнот Воронеж"}
FEEDS = {"https://moe-online.ru/rss": "МОЁ! RSS", "https://riavrn.ru/rss/": "РИА Воронеж"}
pool = ThreadPoolExecutor(max_workers=8)


@lru_cache(maxsize=1)
def boundaries():
    with gzip.open(DATA / "districts.json.gz") as f:
        return {k: shape(v) for k, v in json.load(f).items()}


def district_at(lat, lon):
    return next((k for k, v in boundaries().items() if v.covers(Point(lon, lat))), "")


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def messages(channel, page):
    for block in page.split('data-post="')[1:]:
        post = re.match(re.escape(channel)+r'/\d+', block)
        stamp = re.search(r'datetime="(\d{4}-\d\d-\d\d)', block)
        body = re.search(r'js-message_text"[^>]*>(.*?)</div>', block, re.S)
        if post and stamp and body:
            yield date.fromisoformat(stamp[1]), "https://t.me/"+post[0], clean(body[1])


def news(page):
    for row in ET.fromstring(page).findall(".//{*}item"):
        link = row.findtext("{*}link") or ""
        stamp = row.findtext("{*}pubDate")
        if stamp and link.startswith(("https://", "http://")):
            yield parsedate_to_datetime(stamp).date(), link, clean(" ".join(row.findtext("{*}"+k) or "" for k in ("title","description")))


@lru_cache(maxsize=160)
def read(source, term, period):
    try:
        if source in CHANNELS:
            res = httpx.get("https://t.me/s/"+source, params={"q":term}, timeout=7)
        else:
            res = httpx.get(source, timeout=7, follow_redirects=True)
        res.raise_for_status()
        rows = list(messages(source,res.text) if source in CHANNELS else news(res.content))
        return rows, "" if rows else "нет доступных публикаций"
    except httpx.TimeoutException:
        return [], "истекло время ожидания"
    except httpx.HTTPStatusError as e:
        return [], f"HTTP {e.response.status_code}"
    except (httpx.HTTPError, ET.ParseError, ValueError, TypeError):
        return [], "ошибка подключения или формата"


def exact(text, street, number):
    pattern = re.escape(street)+r"(?:\s+улица)?[ ,]*(?:д(?:ом)?\.?\s*)?"+re.escape(number)
    return re.search(r"(?<!\w)"+pattern+r"(?![\w/]|[\s,]+(?:с|стр\.?|к|корп\.?)\s*\d)",text,re.I)


def updates(name, district):
    street, number = name.rsplit(", ",1)
    street = re.sub(r"\b(?:улица|переулок|проспект|бульвар|шоссе|проезд)\b","",street).strip() or street
    term = district[:-2] if district else street.split()[-1]
    pattern = (re.escape(term)+r"\w*\s+район\w*" if district else re.escape(street))
    sources = CHANNELS | FEEDS
    jobs = {k:pool.submit(read,k,term if k in CHANNELS else "",int(time.time()/900)) for k in sources}
    items, checks, seen = [], [], set()
    for key, job in jobs.items():
        rows, error = job.result()
        recent = [r for r in rows if 0 <= (date.today()-r[0]).days <= 180]
        checks.append({"name": sources[key], "count":len(recent), "error":error})
        for stamp, url, text in recent:
            match = re.search(r"(?<!\w)"+pattern+r"(?!\w)",text,re.I)
            if not match or text in seen:
                continue
            seen.add(text)
            house = None if district else exact(text,street,number)
            scope = "Район" if district else "Дом" if house else "Улица"
            start = max(0,(house or match).start()-95)
            excerpt = ("…" if start else "")+text[start:start+245]+("…" if len(text)>start+245 else "")
            items.append(dict(scope=scope,date=stamp.isoformat(),source=sources[key],text=excerpt,url=url))
    items.sort(key=lambda i:(i["scope"]=="Дом", i["date"]),reverse=True)
    return {"items":items[:10],"checks":checks}
