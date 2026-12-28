import gzip
import json
import math
import re
from functools import lru_cache
from html import unescape

import httpx

from .property_notes import amenities
from .routing import DATA, road_graph

LABELS = {"stop": "Остановка", "shop": "Продукты", "park": "Парк", "pharmacy": "Аптека",
          "school": "Школа", "kindergarten": "Детский сад", "clinic": "Поликлиника",
          "hospital": "Больница", "paid": "По OSM платная", "free": "По OSM без оплаты", "parking": "Тариф неизвестен"}


@lru_cache(maxsize=1)
def services():
    with gzip.open(DATA / "services.json.gz", "rt", encoding="utf8") as file:
        return amenities() + json.load(file)


@lru_cache(maxsize=1)
def parking_data():
    with gzip.open(DATA / "parking.json.gz", "rt", encoding="utf8") as file:
        return json.load(file)


def parking_info(ref, lat, lon):
    access, barriers = parking_data()
    limit = {"private":"Частная территория", "customers":"Только для клиентов", "no":"Въезд запрещён", "residents":"Только для жителей",
             "permissive": "Въезд на усмотрение владельца", "yes": "Отмечен общий доступ",
             "public": "Отмечен общий доступ"}.get(access.get(ref), "Доступ неизвестен" if access.get(ref) in (None,"unknown") else "Въезд ограничен")
    nearby = [(math.hypot((lat-y)*111190,(lon-x)*69000),kind) for y,x,kind in barriers
              if abs(lat-y)<0.00055 and abs(lon-x)<0.00088]
    distance, kind = min(nearby, default=(100,None))
    obstacle = {"lift_gate":"Шлагбаум", "gate":"Ворота", "swing_gate":"Ворота",
                "bollard":"Столбик", "chain":"Цепь"}.get(kind)
    return {"access":limit, "barrier": f"{obstacle} в {round(distance)} м от точки" if distance<=60 else "Шлагбаум не проверен",
            "source":"https://www.openstreetmap.org/"+ref}


@lru_cache(maxsize=128)
def surroundings(lat, lon):
    graph = road_graph()
    times = graph.times_to(lat, lon, "walk", 1800)
    closest = {}
    lots = []
    for kind, name, y, x, osm_type, osm_id in services():
        if kind == "school" and re.search("искусств|музыкальн|спортивн|художественн|сдюш|дюсш|автошкол", name, re.I):
            continue
        if kind == "kindergarten" and "развивающий центр" in name.lower():
            continue
        distance = math.hypot((lat-y)*111190, (lon-x)*69000)
        if distance > (500 if kind in {"paid","free","parking"} else 1500):
            continue
        lot = kind in {"paid","free","parking"}
        if kind in closest and closest[kind]["meters"] <= distance:
            continue
        seconds = graph.time_from(y, x, "walk", times)
        item = dict(kind=kind, point=[y,x], label=LABELS[kind], name=name, meters=round(distance, 1),
                             minutes=max(1, math.ceil(seconds/60)) if seconds is not None else None,
                             route=f"https://yandex.ru/maps/?rtext={lat},{lon}~{y},{x}&rtt=pd",
                             map=f"https://yandex.ru/maps/193/voronezh/?ll={x},{y}&z=18&pt={x},{y},pm2rdm")
        if lot:
            item["parking"] = parking_info(f"{osm_type}/{osm_id}",y,x)
            lots.append(item)
        else:
            closest[kind] = item
    lots.sort(key=lambda p:p["meters"])
    shown = lots[:6]
    for item in lots[6:]:
        if not any(p["kind"] == item["kind"] for p in shown):
            shown.append(item)
    return [closest[k] for k in LABELS if k in closest] + shown


BASE = "https://voronezh.domdata.ru"


def domdata(name):
    street, number = name.rsplit(", ", 1)
    short = re.sub(r"\b(улица|проспект|переулок|бульвар|проезд|набережная|шоссе)\b", "", street).strip()
    query = f"{short}, д. {number}"
    try:
        with httpx.Client(base_url=BASE, timeout=7) as client:
            response = client.get("/search", params={"adres": query})
            response.raise_for_status()
            links = re.findall(r'/dom/(\d+)">([^<]+)</a>', response.text)
            matches = [uid for uid, title in links if unescape(title).casefold().endswith(" "+query.casefold())]
            if len(matches) != 1:
                return {"error": "DomData не нашёл дом" if not matches else "В DomData несколько совпадений"}
            page = client.get("/dom/"+matches[0])
            page.raise_for_status()
    except httpx.TimeoutException:
        return {"error": "DomData не ответил вовремя"}
    except httpx.HTTPError:
        return {"error": "Не удалось загрузить страницу DomData"}
    body = re.search(r'property="content:encoded">([^<]+)', page.text)
    if not body or not re.search(re.escape(query)+r"(?![\w/-]|\s+(?:к|с|корп\.?|стр\.?)\s*\d)", unescape(body[1]), re.I):
        return {"error": "Не удалось подтвердить адрес в карточке дома"}
    patterns = {"Год постройки": r"построен в (\d{4})", "Этажей": r"(\d+) этажный",
                "Подъездов": r"подъездов: (\d+)", "Лифтов": r"лифтов: (\d+)",
                "Стены": r"Материал несущих стен: ([^.]{1,60})", "Перекрытия": r"Тип перекрытий: ([^.]{1,60})"}
    facts = {label: m[1] for label, pattern in patterns.items() if (m := re.search(pattern, body[1]))}
    district = re.search(r"г\. Воронеж, ([А-Яа-яё-]+) р-н", page.text)
    return {"facts": facts, "url": str(page.url), "district": district[1] if district else ""}


def passport(name):
    result = domdata(name)
    if result.get("facts"):
        return {**result, "source":"DomData"}
    street, number = name.rsplit(", ",1)
    if not re.search(r"\bулица\b",street):
        return result
    short = re.sub(r"\bулица\b","",street).strip()
    letters = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                       "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya".split()))
    slug = "".join(letters.get(c,c) for c in f"{short}-{number}".lower()).replace("_","")
    slug = re.sub("[^a-z0-9]+","-",slug)
    url = "https://ossdoc.ru/mkd/voronezhskaya-oblast/voronezh/ul-"+slug
    try:
        page = httpx.get(url,timeout=6)
        page.raise_for_status()
        expected = f"Воронеж, ул. {short}, д. {number}"
        if re.search(r"<title>"+re.escape(expected)+r"\s+[—|-]",page.text,re.I):
            match = re.search(re.escape(expected)+r": год постройки — (\d{4}), (\d+) этаж",page.text,re.I)
            if match:
                return {"source":"OSSDoc","url":url,"facts":{"Год постройки":match[1],"Этажей":match[2]}}
    except httpx.HTTPError:
        pass
    return {"error":result.get("error","Нет характеристик в DomData")+". В OSSDoc адрес не подтвердился"}
