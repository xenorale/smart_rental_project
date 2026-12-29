import unittest
from unittest.mock import patch

from ddgs.exceptions import TimeoutException

from server.check import Check, area, evidence
from server.updates import exact, district_at, messages
from server.check import house
from server.environment import surroundings
from scripts.farmiya import pharmacies


class EnvironmentTests(unittest.TestCase):
    def test_nevskogo_services(self):
        places = {p["kind"]:p for p in area(17119)["places"]}
        for kind, title in [("school","Школа № 1"),("kindergarten","№118"),
                            ("clinic","поликлиника № 4"),("hospital","БСМП")]:
            self.assertIn(title, places[kind]["name"])
        pharmacy = places["pharmacy"]
        second = pharmacy["alternatives"][0]
        self.assertEqual(pharmacy["name"],"36,6")
        self.assertIn("Фармия",second["name"])
        self.assertIn("53316344122",second["map"])
        self.assertEqual(pharmacy["minutes"],second["minutes"])
        self.assertLess(pharmacy["seconds"],second["seconds"])
        self.assertGreater(pharmacy["meters"],second["meters"])
        self.assertTrue(all(p["name"]!="Прогимназия № 2" for p in places["school"]["alternatives"]))

    @patch("scripts.farmiya.address_index")
    def test_chain_import(self, addresses):
        addresses.return_value = [("переулок Смирнова, 8А",51,39,[]),
                                  ("Загородная улица, 7",52,40,[]),
                                  ("Загородная улица, 8",53,41,[]),
                                  ("улица Загородная, 8",54,42,[])]
        def card(address, badge):
            return (f'<div class="d-stores__item-wr"><span class="d-stores__s-name">Аптека &quot;А&quot;</span>'
                    f'<br/>{address}<iframe src="rating-badge/{badge}"></iframe></div>')
        html = (card("пер. Смирнова, 8а",1)*2 + card("ул. Загородная, д.7, пом. 1/1",2)
                + card("ул. Загородная, 8",3) + card("пр-т Загородная, 7",4))
        rows = list(pharmacies(html))
        self.assertEqual([row[2:] for row in rows], [[51,39,"farmiya","1"], [52,40,"farmiya","2"]])
        self.assertIn('"А"',rows[0][1])

    @patch("server.environment.parking_data",return_value=({"node/7":"yes"},[]))
    @patch("server.environment.services")
    @patch("server.environment.road_graph")
    def test_public_parking_and_specialized_services(self, graph, services, _):
        services.return_value = [["parking","",51+i*0.0001,39,"node",i] for i in range(1,9)]
        services.return_value.extend([
            ["school","Воскресная школа",51,39,"node",10],
            ["clinic","Гарнизонная поликлиника",51,39,"node",11],
            ["hospital","Клиническая офтальмологическая больница",51,39,"node",12],
            ["kindergarten","Детский\u00a0сад № 5",51,39,"node",13],
        ])
        graph.return_value.time_from.return_value = None
        garden, *lots = surroundings.__wrapped__(51,39)
        self.assertEqual(garden["kind"],"kindergarten")
        self.assertIsNone(garden["seconds"])
        self.assertIsNone(garden["minutes"])
        self.assertEqual(len(lots),7)
        self.assertTrue(lots[-1]["parking"]["public"])
        self.assertFalse(lots[0]["parking"]["public"])

    def test_nearby(self):
        from server.updates import nearby_matcher
        match = nearby_matcher(house(26398)[1:3])
        self.assertTrue(match("На Хользунова, 41 обновили двор"))
        self.assertFalse(match("На Станкевича, 45к1 обновили двор"))
        self.assertFalse(match("В Коминтерновском районе открыли парк"))
        lots = [p for p in area(26398)["places"] if "parking" in p]
        self.assertGreaterEqual(len(lots), 3)
        self.assertLess(lots[2]["meters"], 160)
        self.assertTrue(any("клиентов" in p["parking"]["access"] for p in lots))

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
