import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from server.catalog import IMPORTED
from server.main import app
from server.sources import SourceBlocked, geocode, import_listings, json_ld_offers, parse_offer


def offer_html(offers):
    return "<html><body><script type=\"application/ld+json\">" + json.dumps({"@graph": offers}, ensure_ascii=False) + "</script></body></html>"


def cian_offer(address="Кольцовская, 33", price=35000):
    return {
        "@type": "Offer",
        "name": f"{address} — 1-комнатная квартира, 45 м², этаж 5 из 9",
        "description": f"Сдаётся долгосрочно. Аренда {price} ₽ в месяц. Без комиссии.",
        "url": "https://cian.ru/offer/1",
    }


class SourceParsingTests(unittest.TestCase):
    def test_json_ld_finds_nested_offers(self):
        html = offer_html([cian_offer()])
        offers = list(json_ld_offers(html))
        self.assertEqual(len(offers), 1)

    def test_parse_offer_extracts_all_fields(self):
        parsed = parse_offer(cian_offer(), "cian", "https://cian.ru/page")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["address"], "Кольцовская, 33")
        self.assertEqual(parsed["price"], 35000)
        self.assertEqual(parsed["rooms"], 1)
        self.assertEqual(parsed["area"], 45)
        self.assertEqual(parsed["floor_number"], 5)
        self.assertEqual(parsed["floors"], 9)
        self.assertEqual(parsed["floor"], "5 из 9")
        self.assertEqual(parsed["url"], "https://cian.ru/page")

    def test_parse_offer_reads_studio_and_text_price(self):
        parsed = parse_offer({"@type": "Offer", "name": "Студия 28 м²", "description": "25 000 ₽ в месяц"}, "avito")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["price"], 25000)
        self.assertEqual(parsed["rooms"], 0)
        self.assertEqual(parsed["area"], 28)

    def test_parse_offer_without_price_is_rejected(self):
        self.assertIsNone(parse_offer({"@type": "Offer", "name": "Квартира в центре"}, "cian"))

    def test_geocode_finds_real_address(self):
        coords = geocode("Кольцовская, 1")
        self.assertIsNotNone(coords)
        self.assertAlmostEqual(coords[0], 51.678379, places=4)


class ImportTests(unittest.TestCase):
    def setUp(self):
        IMPORTED.clear()

    def tearDown(self):
        IMPORTED.clear()

    def test_import_adds_listings_and_dedupes(self):
        result = import_listings("cian", offer_html([cian_offer()]))
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["total"], 1)
        home = next(iter(IMPORTED.values()))
        self.assertEqual(home["source"], "cian")
        self.assertIsNotNone(home["lat"])

        again = import_listings("cian", offer_html([cian_offer()]))
        self.assertEqual(again["imported"], 0)
        self.assertEqual(again["skipped"], 1)

    def test_import_skips_addresses_outside_city(self):
        offer = cian_offer(address="Тупик Фантазии, 99")
        result = import_listings("avito", offer_html([offer]))
        self.assertEqual(result["imported"], 0)
        self.assertEqual(result["skipped"], 1)

    def test_import_rejects_unknown_source(self):
        with self.assertRaises(ValueError):
            import_listings("domclick", offer_html([cian_offer()]))

    def test_blocked_page_raises_source_blocked(self):
        def respond(request):
            return httpx.Response(403, text="Доступ ограничен")

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch("server.sources.httpx.Client", return_value=client):
            with self.assertRaises(SourceBlocked):
                import_listings("cian", url="https://cian.ru/cat.php")


class ImportApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        IMPORTED.clear()

    def tearDown(self):
        IMPORTED.clear()

    def test_health_endpoint(self):
        response = self.client.get("/api/health").json()
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["homes"], 25)

    def test_import_endpoints_round_trip(self):
        response = self.client.post("/api/import", json={"source": "cian", "html": offer_html([cian_offer()])})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["imported"], 1)

        sources = self.client.get("/api/sources").json()
        cian = next(item for item in sources if item["id"] == "cian")
        self.assertEqual(cian["imported"], 1)

        search = self.client.post("/api/search", json={"source": "cian"}).json()
        self.assertTrue(search["listings"])
        self.assertTrue(all(home["source"] == "cian" for home in search["listings"]))

        details = self.client.get("/api/homes/cian-1")
        self.assertEqual(details.status_code, 200)
        self.assertIn("sections", details.json())

        cleared = self.client.delete("/api/import").json()
        self.assertEqual(cleared["total"], 0)

    def test_import_reports_blocked_and_empty_pages(self):
        with patch("server.sources.fetch_html", side_effect=SourceBlocked("заблокировано")):
            response = self.client.post("/api/import", json={"source": "avito", "url": "https://www.avito.ru/x"})
        self.assertEqual(response.status_code, 422)

        response = self.client.post("/api/import", json={"source": "cian", "html": "<html></html>"})
        self.assertEqual(response.status_code, 422)

        with patch("server.sources.fetch_html", side_effect=httpx.ConnectError("down")):
            response = self.client.post("/api/import", json={"source": "cian", "url": "https://cian.ru/x"})
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()