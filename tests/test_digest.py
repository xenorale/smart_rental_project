from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

from server.digest import digest
from server.updates import candidates


class DigestTest(TestCase):
    @patch("server.updates.read")
    def test_district_changes(self, read):
        read.return_value = ([
            (date.today(),"a","В Ленинском районе благоустроили дворы и установили новый игровой комплекс"),
            (date.today(),"b","На Ленинском проспекте отключили воду"),
            (date.today(),"c","В городе отключили воду. В Ленинском районе будет снижено давление воды"),
            (date.today(),"d","В Ленинском районе открыли новый сквер"),
        ],"")
        data = candidates("улица Станкевича, 45к1", "Ленинский", 180)
        self.assertEqual(len(data["items"]),3)
        groups = digest(data, {"0":"skip","1":"problem","2":"better"})
        self.assertEqual([g["kind"] for g in groups],["better","plan","better"])
        self.assertIn("давления",groups[1]["summary"])

    def test_corpus(self):
        from server.check import addresses
        self.assertEqual(addresses("Станкевича 45K1")[0]["name"],"улица Станкевича, 45к1")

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
