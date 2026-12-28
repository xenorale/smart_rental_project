from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server.history import merge_archive


class HistoryTests(TestCase):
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
