import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from .updates import nearby_matcher, nearby_address

DB = Path(__file__).resolve().parents[1] / ".local" / "events.sqlite3"


def merge_archive(data, days):
    today = date.today()
    nearby = nearby_matcher(tuple(data["center"])) if data.get("center") else None
    earliest = (today-timedelta(days=179)).isoformat()
    DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS events (
            target TEXT, url TEXT, date TEXT, source TEXT, topic TEXT, text TEXT,
            PRIMARY KEY(target,url))""")
        db.execute("DELETE FROM events WHERE date < ? OR date > ?", (earliest,today.isoformat()))
        db.executemany("INSERT OR REPLACE INTO events VALUES (:target,:url,:date,:source,:topic,:text)",
                       (dict(row,target=data["target"]) for row in data["items"]
                        if earliest <= row["date"] <= today.isoformat()))
        records = db.execute("""SELECT url,date,source,topic,text FROM events
            WHERE target=? AND date BETWEEN ? AND ? ORDER BY date DESC,url""",
            (data["target"], (today-timedelta(days=days-1)).isoformat(),today.isoformat()))
        live = {row["url"] for row in data["items"]}
        seen = {}
        for record in records:
            row = dict(record)
            if nearby:
                match = nearby(row["text"])
                if not match:
                    continue
                row["address"] = nearby_address(match)
            fingerprint = row["date"], " ".join(row["text"].lower().split())
            if fingerprint not in seen or row["url"] in live:
                seen[fingerprint] = row
        rows = list(seen.values())
        data["archived"] = sum(row["url"] not in live for row in rows)
        data["items"] = rows
    return data
