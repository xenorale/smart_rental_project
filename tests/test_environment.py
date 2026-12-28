import unittest
from unittest.mock import patch

from ddgs.exceptions import TimeoutException

from server.check import Check, area, evidence
from server.updates import exact, district_at, messages
from server.check import house


class EnvironmentTests(unittest.TestCase):
    def test_parking_access(self):
        lots = [p for p in area(25171)["places"] if p["kind"] == "free"]
        self.assertIn("владельца", lots[0]["parking"]["access"])
        self.assertIn("Ворота", lots[0]["parking"]["barrier"])

    def test_routes(self):
        places = area(4410)["places"]
        self.assertTrue(any(p["kind"] == "paid" and p["meters"] <= 500 for p in places))
        self.assertTrue(all(p["minutes"] and p["route"].endswith("rtt=pd") for p in places))

    @patch("server.check.search_web", side_effect=TimeoutException())
    def test_timeout(self, _):
        self.assertIn("не успели", evidence(Check(index=4410))["reason"])

    def test_district(self):
        for index in (17116,17119):
            self.assertEqual(district_at(*house(index)[1:3]), "Коминтерновский")
        self.assertFalse(exact("Невского, 48 с3", "Невского", "48"))
        self.assertFalse(exact("Невского, 48/1", "Невского", "48"))
        self.assertTrue(exact("Невского, 48 с3", "Невского", "48 с3"))

    def test_messages(self):
        page = 'data-post="test/4"><div class="js-message_text">Невского, 48</div><time datetime="2026-12-01T10:00">'
        self.assertEqual(list(messages("test",page))[0][1], "https://t.me/test/4")
