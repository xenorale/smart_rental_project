import gzip
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html import unescape
from math import hypot
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import httpx
from shapely.geometry import Point, shape

from .routing import DATA
from .places import address_index

CHANNELS = {"adm_vrn":"Администрация Воронежа", "dor_vrn":"Дорожное хозяйство",
            "vkursevrn":"В курсе Воронеж", "vestivrnru":"Вести Воронеж",
            "gusev_36":"Губернатор области", "len_vrn":"Управа Ленинского района",
            "rvkvoronezh": "Росводоканал", "moeonline": "МОЁ! Online",
            "typicalvoronezh": "Типичный Воронеж", "bloknot_vrn": "Блокнот Воронеж"}
FEEDS = {"https://moe-online.ru/rss": "МОЁ! RSS", "https://riavrn.ru/rss/": "РИА Воронеж"}
pool = ThreadPoolExecutor(max_workers=8)
MOSCOW = timezone(timedelta(hours=3))


@lru_cache(maxsize=1)
def boundaries():
    with gzip.open(DATA / "districts.json.gz") as f:
        return {k: shape(v) for k, v in json.load(f).items()}


def district_at(lat, lon):
    return next((k for k, v in boundaries().items() if v.covers(Point(lon, lat))), "")


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def local_date(stamp):
    return stamp.astimezone(MOSCOW).date() if stamp.tzinfo else stamp.date()


def messages(channel, page):
    for block in page.split('data-post="')[1:]:
        post = re.match(re.escape(channel)+r'/\d+', block)
        stamp = re.search(r'datetime="([^"]+)"', block)
        body = re.search(r'js-message_text"[^>]*>(.*?)</div>', block, re.S)
        if post and stamp and body:
            try:
                day = local_date(datetime.fromisoformat(stamp[1]))
            except (ValueError, OverflowError):
                continue
            yield day, "https://t.me/"+post[0], clean(body[1])


def news(page):
    for row in ET.fromstring(page).findall(".//{*}item"):
        link = (row.findtext("{*}link") or "").strip()
        stamp = row.findtext("{*}pubDate")
        try:
            url = urlsplit(link)
            if not stamp or not url.hostname or url.scheme not in ("https", "http"):
                continue
            day = local_date(parsedate_to_datetime(stamp))
        except (ValueError, TypeError, OverflowError):
            continue
        yield day, link, clean(" ".join(row.findtext("{*}"+k) or "" for k in ("title","description")))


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
            return list(found.values()), "" if found and error == "нет доступных публикаций" else error
        for row in rows:
            found[row[1]] = row
        if source in FEEDS or (date.today()-min(row[0] for row in rows)).days >= days:
            break
        ids = [row[1].rsplit("/",1)[-1] for row in rows]
        cursor = min((int(id_) for id_ in ids if id_.isdigit()), default=0)
        if not cursor or (before and cursor >= int(before)):
            break
        before = str(cursor)
    return list(found.values()), ""


BUILDING = r"(?:строение|стр\.?|[сcs]\.?)"
CORPUS = r"(?:корпус|корп\.?|[кk]\.?)"
ADDRESS = (r"(?:\s+улиц[аеуы])?[ ,]+(?:д(?:ом)?\.?\s*)?№?\s*"
           rf"(\d+(?:/\d+)?(?:[а-яa-z])?(?:[ ,]*(?:{BUILDING}|{CORPUS})\s*\d+(?!\d|:\d))?)(?![\w/])")


def house_number(value):
    value = re.sub(rf"(?<=\d)[ ,]*{CORPUS}\s*(?=\d)", "к", value.lower())
    return re.sub(rf"(?<=\d)[ ,]*{BUILDING}\s*(?=\d)", " с", value)


def exact(text, street, number, *, include_base=False):
    numbers = {house_number(number)}
    if include_base:
        numbers.add(re.sub(r" с\d+$", "", house_number(number)))
    pattern = r"(?<!\w)(" + re.escape(street.replace("ё","е").replace("Ё","Е")) + ")" + ADDRESS
    text = text.replace("ё","е").replace("Ё","Е")
    return next((m for m in re.finditer(pattern,text,re.I) if house_number(m[2]) in numbers),None)


TOPICS = {
    "Вода": r"отключени\w* (?:холодной |горячей )?воды|качество воды|давлени[ея] воды|отключили воду|без (?:холодной |горячей )?воды|водоснабж|водовод|подач[ауи] (?:холодной |горячей )?воды|отключ\w* (?:холодную |горячую )?вод[уы]|прорыв труб",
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


def street_name(value):
    return re.sub(r"\b(?:улица|переулок|проспект|бульвар|шоссе|проезд)\b","",value,flags=re.I).strip() or value


@lru_cache(maxsize=16)
def nearby_matcher(center):

    streets = {}
    for address, lat, lon, _ in address_index():
        if hypot((lat-center[0])*111190, (lon-center[1])*69000) > 3000:
            continue
        street, _, number = address.rpartition(", ")
        street = street_name(street).lower().replace("ё","е")
        if street and number:
            streets.setdefault(street,set()).add(house_number(number))
    pattern = re.compile(r"(?<!\w)("+"|".join(map(re.escape,sorted(streets,key=len,reverse=True)))+")"+ADDRESS,re.I)

    def match(text):
        text = text.replace("ё","е").replace("Ё","Е")
        return next((m for m in pattern.finditer(text) if house_number(m[2]) in streets.get(m[1].lower(),())),None)
    return match


def nearby_address(match):
    return match[1]+", "+house_number(match[2])


def candidates(name, district, days, center=None):
    street, number = name.rsplit(", ",1)
    street = street_name(street)
    nearby = nearby_matcher(tuple(center)) if center else None
    term = district[:-2] if district and not nearby else street.split()[-1]
    sources = CHANNELS | FEEDS
    query = term+"ом районе" if district and not nearby else term
    jobs = {k:pool.submit(archive,k,query if k in CHANNELS else "",days) for k in sources}
    feeds = {k:pool.submit(archive,k,"",days) for k in CHANNELS} if nearby else {}
    items, checks, seen = [], [], set()
    for key, job in jobs.items():
        rows, error = job.result()
        if key in feeds:
            more, warning = feeds[key].result()
            rows = list({r[1]:r for r in rows+more}.values())
            error = next((e for e in (error,warning) if e and e!="нет доступных публикаций"),"" if rows else error)
        recent = [r for r in rows if 0 <= (date.today()-r[0]).days < days]
        checks.append({"name": sources[key], "count":len(recent), "error":error if not rows else "",
                       "partial":error if rows else "",
                       "oldest":min((r[0].isoformat() for r in recent),default="")})
        for stamp, url, text in recent:
            match = nearby(text) if nearby else (re.search(r"\b"+re.escape(term)+r"\w*\s+район(?:а|е|у|ом|ах|ы|ов)?\b", text, re.I)
                     if district else exact(text,street,number,include_base=True))
            if not match:
                continue
            excerpt = text[max(0,match.start()-140):match.end()+250]
            if district and not nearby and match.start()>160:
                excerpt = text[:105]+" … "+excerpt
            if re.search(r"\b(?:дтп|сбил[аи]?|погиб\w*|наехал\w*|столкновени\w*)\b",excerpt,re.I):
                continue
            topic = next((t for t, pattern in TOPICS.items() if re.search(pattern,excerpt,re.I)),None)
            fingerprint = stamp, re.sub(r"\W","",excerpt.lower())
            if topic and fingerprint not in seen:
                seen.add(fingerprint)
                items.append(dict(topic=topic,date=stamp.isoformat(),source=sources[key],text=excerpt,url=url))
                if nearby:
                    items[-1]["address"] = nearby_address(match)
    items.sort(key=lambda i:i["date"], reverse=True)
    return {"target":("До 3 км от дома · "+name) if nearby else district+" район" if district else street+", "+number,
            "items":items, "checks":checks, "center":center}
