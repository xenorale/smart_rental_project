from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

from server.digest import digest
from server.updates import candidates


class DigestTest(TestCase):
    @patch("server.updates.read")
    def test_house_and_period(self, read):
        today = date.today()
        read.return_value = ([
            (today, "a", "На улице Владимира Невского, 48 отключат воду"),
            (today, "b", "Владимира Невского, 55 без отопления"),
            (today, "c", "Владимира Невского, 48 произошло ДТП"),
            (today-timedelta(days=50), "d", "Владимира Невского, 48 без света"),
        ], "")
        name = "улица Владимира Невского, 48 с3"
        monthly = candidates(name, "", 30)
        self.assertEqual([r["url"] for r in monthly["items"]], ["a"])
        self.assertEqual(len(candidates(name, "", 180)["items"]), 2)
        self.assertIn("Предупреждали", digest(monthly, {"0":"problem"})[0]["summary"])
        self.assertEqual(digest(monthly, {"0":"skip"}), [])
