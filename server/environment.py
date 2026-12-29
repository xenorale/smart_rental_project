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
        return amenities() + json.load(file) + json.loads((DATA / "farmiya.json").read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def parking_data():
    with gzip.open(DATA / "parking.json.gz", "rt", encoding="utf8") as file:
        return json.load(file)


def parking_info(ref, lat, lon):
    access, barriers = parking_data()
    status = access.get(ref)
    limit = {"private":"Частная территория", "customers":"Только для клиентов", "no":"Въезд запрещён", "residents":"Только для жителей",
             "permissive": "Въезд на усмотрение владельца", "yes": "Отмечен общий доступ",
             "public": "Отмечен общий доступ"}.get(status, "Доступ неизвестен" if status in (None,"unknown") else "Въезд ограничен")
    nearby = [(math.hypot((lat-y)*111190,(lon-x)*69000),kind) for y,x,kind in barriers
              if abs(lat-y)<0.00055 and abs(lon-x)<0.00088]
    distance, kind = min(nearby, default=(100,None))
    obstacle = {"lift_gate":"Шлагбаум", "gate":"Ворота", "swing_gate":"Ворота",
                "bollard":"Столбик", "chain":"Цепь"}.get(kind)
    return {"access":limit, "public":status in {"public","yes"}, "barrier": f"{obstacle} в {round(distance)} м от точки" if distance<=60 else "Шлагбаум не проверен",
            "source":"https://www.openstreetmap.org/"+ref}


@lru_cache(maxsize=128)
def surroundings(lat, lon):
    graph = road_graph()
    times = graph.times_to(lat, lon, "walk", 1800)
    closest = {}
    lots = []
    for kind, name, y, x, osm_type, osm_id in services():
        distance = math.hypot((lat-y)*111190, (lon-x)*69000)
        lot = kind in {"paid","free","parking"}
        if distance > (500 if lot else 1500):
            continue
        title = " ".join(name.casefold().replace("ё","е").split())
        if kind == "school":
            if not re.search(r"\b(школа|сош|оош|лицей|гимназия|сш)\b",title) or re.search(
                "искусств|музыкальн|спортивн|художественн|интернат|домашн|языков|танц|дошкольн|воскресн|сменн|вечерн|начальн",title):
                continue
        if kind == "kindergarten" and not re.search(r"\b(детский сад|детсад|[мбкаг]*доу|ясли|дошкольное отделение)\b",title):
            continue
        if kind in {"clinic","hospital"}:
            if re.search("военн|ведомствен|гарнизон|ювжд|медико-санитарн|студенческ|стомат|нарколог|психиатр|ветеринар|туберкул|экспертиз|стационар|офтальмолог|инфекционн|реабилитаци",title):
                continue
            if re.search(r"\b(поликлиника|вгкп|гкп|вгп)\b",title):
                kind = "clinic"
            elif re.search(r"\b(больница|бсмп|вгкб|гкб|одкб)\b",title):
                kind = "hospital"
            else:
                continue
        seconds = graph.time_from(y, x, "walk", times)
        item = dict(kind=kind, point=[y,x], label=LABELS[kind], name=name, meters=round(distance, 1),
                    seconds=seconds, minutes=max(1, math.ceil(seconds/60)) if seconds is not None else None,
                    route=f"https://yandex.ru/maps/?rtext={lat},{lon}~{y},{x}&rtt=pd",
                    map=f"https://yandex.ru/maps/193/voronezh/?ll={x},{y}&z=18&pt={x},{y},pm2rdm")
        if osm_type == "farmiya":
            item["map"] = f"https://yandex.ru/maps/org/{osm_id}/"
            item["source"] = "https://farmiya.ru/pharmacies/voronezh"
        elif not lot:
            item["osm_source"] = f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
        if lot:
            item["parking"] = parking_info(f"{osm_type}/{osm_id}",y,x)
            lots.append(item)
        else:
            closest.setdefault(kind,[]).append((seconds if seconds is not None else math.inf,distance,item))
    lots.sort(key=lambda p:p["meters"])
    shown = lots[:6]
    for item in lots[6:]:
        first_public = item["parking"]["public"] and not any(p["parking"]["public"] for p in shown)
        if first_public or not any(p["kind"] == item["kind"] for p in shown):
            shown.append(item)
    result = []
    for kind in LABELS:
        if kind not in closest:
            continue
        ranked = sorted(closest[kind],key=lambda row:row[:2])
        best = ranked[0][2]
        if kind in {"school","kindergarten","clinic","hospital","pharmacy"}:
            best["alternatives"] = [row[2] for row in ranked[1:3]]
        result.append(best)
    return result + shown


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
