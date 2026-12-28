import gzip
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html import unescape
from xml.etree import ElementTree as ET

import httpx
from shapely.geometry import Point, shape

from .routing import DATA

CHANNELS = {"adm_vrn":"Администрация Воронежа", "dor_vrn":"Дорожное хозяйство",
            "vkursevrn":"В курсе Воронеж", "vestivrnru":"Вести Воронеж",
            "gusev_36":"Губернатор области", "len_vrn":"Управа Ленинского района",
            "rvkvoronezh": "Росводоканал", "moeonline": "МОЁ! Online",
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
def read(source, term, period, before=""):
    try:
        if source in CHANNELS:
            res = httpx.get("https://t.me/s/"+source, params={"q":term, **({"before":before} if before else {})}, timeout=6)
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


def archive(source, term, days):
    period = int(time.time()/900)
    found = {}
    before = ""
    for _ in range(3):
        rows, error = read(source, term, period, before)
        if error or not rows:
            return list(found.values()), error if not found else ""
        for row in rows:
            found[row[1]] = row
        if source in FEEDS or (date.today()-min(row[0] for row in rows)).days >= days:
            break
        cursor = rows[0][1].rsplit("/",1)[-1]
        if cursor == before or not cursor.isdigit():
            break
        before = cursor
    return list(found.values()), ""


def exact(text, street, number):
    text = re.sub(r"(?<=\d)\s*(?:корпус|корп\.?|[kк])\s*(?=\d)", "к", text, flags=re.I)
    pattern = re.escape(street)+r"(?:\s+улица)?[ ,]*(?:д(?:ом)?\.?\s*)?"+re.escape(number)
    return re.search(r"(?<!\w)"+pattern+r"(?![\w/]|[\s,]+(?:с|стр\.?|к|корп\.?)\s*\d)",text,re.I)


TOPICS = {
    "Вода": r"отключени\w* (?:холодной |горячей )?воды|качество воды|отключили воду|без (?:холодной |горячей )?воды|водоснабж|водовод|подач[ауи] (?:холодной |горячей )?воды|отключ\w* (?:холодную |горячую )?вод[уы]|прорыв труб",
    "Отопление": r"отоплени|теплоснабж|теплотрасс|холодные батареи",
    "Электричество": r"без света|электроснабж|отключ\w* (?:свет|электрич)|без электрич",
    "Состояние дома": r"протечк|затопило|теч[её]т крыша|плесен|капремонт|ремонт подъезд|лифт\w* (?:не работа|слома)",
    "Двор и уборка": r"антисанитари|вывоз\w* мусор|мусор\w* (?:не вывоз|во дворе)|благоустро\w+|игров\w+ комплекс|озеленени|высадили дерев|обновили двор|уборк\w* снег|снег очищ|детск\w+ площадк",
    "Улицы и транспорт": r"отремонтир\w* (?:тротуар|дорог|останов)|нов\w+ (?:маршрут|остановк|светофор)|уличн\w+ освещен|велодорож|ремонт дорог|пешеходн\w+ переход",
    "Отдых и спорт": r"(?:открыли|обновили|отремонтировали|обустроили|появился|появилась) .{0,35}(?:парк\b|сквер|спортплощадк|спортивн\w+ комплекс|каток|бассейн)|бесплатн\w+ (?:заняти|тренировк|концерт)",
    "Образование и здоровье": r"(?:открыли|построили|отремонтировали|открылась|появилась) .{0,35}(?:школ|поликлиник|детск\w+ сад|амбулатори)",
    "Шум и воздух": r"жал\w+ на (?:шум|запах)|неприятн\w* запах|зловони|шум по ночам",
    "Парковка": r"платн\w+ парковк|парковочн\w+ мест",
}


def nearby_matcher(center):
    from .places import address_index
    from math import hypot

    streets = {}
    for address, lat, lon, _ in address_index():
        if hypot((lat-center[0])*111190, (lon-center[1])*69000) > 3000:
            continue
        street, _, number = address.rpartition(", ")
        street = re.sub(r"\b(?:улица|переулок|проспект|бульвар|шоссе|проезд)\b","",street).strip().lower()
        if street and number:
            streets.setdefault(street,set()).add(number.lower())
    pattern = re.compile(r"(?<!\w)("+"|".join(map(re.escape,sorted(streets,key=len,reverse=True)))+
                         r")(?:\s+улица)?[ ,]+(?:д(?:ом)?\.?\s*)?(\d+[\w/]*)(?![\w/]|[\s,]+(?:с|стр\.?|к|корп\.?)\s*\d)",re.I)

    def match(text):
        return next((m for m in pattern.finditer(text) if m[2].lower() in streets.get(m[1].lower(),())),None)
    return match


def candidates(name, district, days, center=None):
    street, number = name.rsplit(", ",1)
    street = re.sub(r"\b(?:улица|переулок|проспект|бульвар|шоссе|проезд)\b","",street).strip() or street
    number = re.sub(r"\s+(?:с|стр\.?)\s*\d+$", "", number, flags=re.I)
    term = district[:-2] if district else street.split()[-1]
    nearby = nearby_matcher(center) if center else None
    sources = CHANNELS | FEEDS
    jobs = {k:pool.submit(archive,k,(term+"ом районе" if district else term) if k in CHANNELS and not nearby else "",days) for k in sources}
    items, checks, seen = [], [], set()
    for key, job in jobs.items():
        rows, error = job.result()
        recent = [r for r in rows if 0 <= (date.today()-r[0]).days < days]
        checks.append({"name": sources[key], "count":len(recent), "error":error,
                       "oldest":min((r[0].isoformat() for r in recent),default="")})
        for stamp, url, text in recent:
            match = nearby(text) if nearby else (re.search(r"\b"+re.escape(term)+r"\w*\s+район(?:а|е|у|ом|ах|ы|ов)?\b", text, re.I)
                     if district else exact(text,street,number))
            if not match:
                continue
            excerpt = text[max(0,match.start()-140):match.end()+250]
            if district and match.start()>160:
                excerpt = text[:105]+" … "+excerpt
            if re.search(r"\b(?:дтп|сбил[аи]?|погиб\w*|наехал\w*|столкновени\w*)\b",excerpt,re.I):
                continue
            topic = next((t for t, pattern in TOPICS.items() if re.search(pattern,excerpt,re.I)),None)
            fingerprint = re.sub(r"\W","",excerpt.lower())[:110]
            if topic and fingerprint not in seen:
                seen.add(fingerprint)
                items.append(dict(topic=topic,date=stamp.isoformat(),source=sources[key],text=excerpt,url=url))
    items.sort(key=lambda i:i["date"], reverse=True)
    return {"target":("До 3 км от дома · "+name) if nearby else district+" район" if district else street+", "+number,"items":items,"checks":checks}
