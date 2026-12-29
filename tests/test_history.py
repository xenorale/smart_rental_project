from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server.history import merge_archive


class HistoryTests(TestCase):
    def test_day_and_address_survive_offline_read(self):
        today = date.today()
        def event(day, url):
            return dict(date=day.isoformat(),text="Хользунова, 41 без света",url=url,topic="Электричество",source="Тест")
        with TemporaryDirectory() as folder, patch("server.history.DB",Path(folder)/"events.db"):
            query=dict(target="До 3 км от дома · улица Хользунова, 41",center=(51.701795,39.183884))
            events=[event(today,"a"),event(today-timedelta(days=1),"b")]
            merge_archive(dict(query,items=events),30)
            data = merge_archive(dict(query,items=[event(today,"c")]),30)
            self.assertEqual([r["url"] for r in data["items"]],["c","b"])
            self.assertEqual(data["archived"],1)
            self.assertEqual(data["items"][1]["address"],"Хользунова, 41")

    def test_retention_duplicates_and_scope(self):
        def event(days):
            return dict(date=(date.today()-timedelta(days=days)).isoformat(),text=str(days),url=str(days),topic="Вода",source="Тест")
        with TemporaryDirectory() as folder, patch("server.history.DB",Path(folder)/"events.db"):
            data=dict(target="Станкевича, 45",items=[event(1),event(1),event(30),event(179),event(180)])
            self.assertEqual(len(merge_archive(data,180)["items"]),3)
            offline=merge_archive(dict(target=data["target"],items=[]),30)
            self.assertEqual(offline["archived"],1)
            self.assertEqual(offline["items"][0]["text"],"1")
            self.assertFalse(merge_archive(dict(target="Станкевича, 45к1",items=[]),180)["items"])
            changed=dict(event(1),text="Исправлено")
            refreshed=merge_archive(dict(target=data["target"],items=[changed]),180)
            self.assertEqual(refreshed["archived"],2)
            self.assertEqual(refreshed["items"][0]["text"],"Исправлено")
