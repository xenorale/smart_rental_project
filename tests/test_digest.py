from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

from server.digest import digest
from server.updates import candidates, exact, messages, news


class DigestTest(TestCase):
    def test_address_forms(self):
        self.assertTrue(exact("Станкевича, д. №45, корп. 1","Станкевича","45к1"))
        self.assertTrue(exact("Невского, 48 строение 3","Невского","48 с3"))
        self.assertTrue(exact("Невского, 48 с 20:00","Невского","48"))
        self.assertFalse(exact("Невского, 48 с 20:00","Невского","48 с20"))
        self.assertFalse(exact("Невского, 48 строение 2","Невского","48 с3",include_base=True))
        self.assertFalse(exact("Невского, 48 корпус 2","Невского","48",include_base=True))

    @patch("server.updates.archive")
    def test_building_and_parent_do_not_include_siblings(self, archive):
        archive.return_value = ([(date.today(),n,"Владимира Невского, "+n+" без воды")
                                 for n in ("48","48 с3","48 с2","48к1","48/1")],"")
        for n, wanted in (("48",{"48"}),("48 с3",{"48","48 с3"}),("48к1",{"48к1"})):
            data = candidates("улица Владимира Невского, "+n,"",30)
            self.assertEqual({row["url"] for row in data["items"]}, wanted)
            self.assertEqual(data["target"], "Владимира Невского, "+n)

    @patch("server.updates.archive")
    def test_local_groups_preserve_event_address(self, archive):
        def search(key,query,days):
            if query:
                return [(date.today(),"a","На улице Владимира Невского, 48 с3 отключили воду")],""
            return [(date.today(),"b","На улице Владимира Невского, 48 с2 отключили воду"),
                    (date.today(),"c","Станкевича, 45к1 отключили воду")],"истекло время ожидания"
        archive.side_effect = search
        data = candidates("улица Владимира Невского, 48 с3","",30,(51.718549,39.176545))
        self.assertTrue(data["checks"][0]["partial"])
        self.assertFalse(data["checks"][0]["error"])
        groups = digest(data, {"0":"problem","1":"problem"})
        self.assertEqual({g["address"] for g in groups},{"Владимира Невского, 48 с3","Владимира Невского, 48 с2"})
        self.assertFalse(digest(data,{"0":"skip","1":"skip"}))

    def test_moscow_publication_day_and_malformed_items(self):
        page = "".join(f'data-post="vrn/{i}"><div class="js-message_text">текст</div><time datetime="{stamp}">'
                       for i,stamp in enumerate(("2025-02-31T12:00:00Z","2025-12-31T22:30:00+00:00")))
        self.assertEqual(list(messages("vrn",page)),[(date(2026,1,1),"https://t.me/vrn/1","текст")])
        xml = """<rss><channel><item><pubDate>bad</pubDate><link>https://example.org</link></item>
            <item><pubDate>Wed, 31 Dec 2025 22:30:00 GMT</pubDate><link>https://example.org</link>
            <title>Текст</title></item></channel></rss>"""
        self.assertEqual(list(news(xml)),[(date(2026,1,1),"https://example.org","Текст")])

    def test_cancellation_and_negation(self):
        data = {"items":[dict(topic="Вода",text="Воду не отключат"),
                         dict(topic="Двор и уборка",text="Двор так и не благоустроили")]}
        self.assertFalse(digest(data,{"0":"plan","1":"better"}))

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
