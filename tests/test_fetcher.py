import unittest

from server.fetcher import parse_cian_card, parse_location, pick_offer_url

FULL_CARD = """Ещё фото
1-комн. квартира, 34 м², 4/10 этаж
Хорошая цена
Воронежская область, Воронеж, р-н Железнодорожный, мкр. Больница Электроника, Минская улица, 67/1
17 000 ₽/мес.
На несколько месяцев, 17 000 ₽ + 3 500 ₽ комм. платежи (без счётчиков), комиссия 58%, залог 17 000 ₽
Код объекта: 2404819. Светлая квартира на Минской, 67/1 — четвертый этаж кирпичного дома 2012 года."""

STUDIO_CARD = """Студия, 20 м², 1/1 этаж
Хорошая цена
Только на Циан
Воронежская область, Воронеж, р-н Коминтерновский, улица 45-й Стрелковой Дивизии, 236
20 000 ₽/мес.
На несколько месяцев, комм. платежи включены (счётчики включены), без комиссии, залог 5 000 ₽"""


class CianCardParsingTests(unittest.TestCase):
    def test_parse_location_splits_district_and_address(self):
        district, address = parse_location("р-н Железнодорожный, мкр. Больница Электроника, Минская улица, 67/1")
        self.assertEqual(district, "Железнодорожный")
        self.assertEqual(address, "Минская улица, 67/1")

    def test_parse_location_without_district(self):
        district, address = parse_location("улица Куколкина, 18")
        self.assertIsNone(district)
        self.assertEqual(address, "улица Куколкина, 18")

    def test_full_card_fields(self):
        parsed = parse_cian_card(FULL_CARD, url="https://cian.ru/offer/1", photo="https://cdn/1.jpg")
        self.assertEqual(parsed["price"], 17000)
        self.assertEqual(parsed["rooms"], 1)
        self.assertEqual(parsed["area"], 34)
        self.assertEqual(parsed["floor_number"], 4)
        self.assertEqual(parsed["floors"], 10)
        self.assertEqual(parsed["floor"], "4 из 10")
        self.assertEqual(parsed["district"], "Железнодорожный")
        self.assertEqual(parsed["address"], "Минская улица, 67/1")
        self.assertEqual(parsed["commission"], 58)
        self.assertEqual(parsed["url"], "https://cian.ru/offer/1")
        self.assertEqual(parsed["photo"], "https://cdn/1.jpg")

    def test_studio_without_commission(self):
        parsed = parse_cian_card(STUDIO_CARD)
        self.assertEqual(parsed["rooms"], 0)
        self.assertEqual(parsed["price"], 20000)
        self.assertEqual(parsed["commission"], 0)
        self.assertEqual(parsed["address"], "улица 45-й Стрелковой Дивизии, 236")

    def test_card_without_price_is_rejected(self):
        self.assertIsNone(parse_cian_card("Квартира в Воронеже, позвоните"))

    def test_unrealistic_price_is_rejected(self):
        self.assertIsNone(parse_cian_card("Воронежская область, Воронеж, р-н Центральный, улица, 1\n500 ₽/мес."))

    def test_pick_offer_url_patterns(self):
        self.assertEqual(
            pick_offer_url(None, ["https://cian.ru/cat.php?region=4713", "https://cian.ru/offer/2404819/"]),
            "https://cian.ru/offer/2404819/",
        )
        self.assertEqual(
            pick_offer_url(None, ["https://voronezh.cian.ru/rent/flat/335298648/?context=abc"]),
            "https://voronezh.cian.ru/rent/flat/335298648/",
        )
        self.assertEqual(pick_offer_url(None, ["https://www.cian.ru/page/2404819/"]), "https://www.cian.ru/page/2404819/")
        self.assertIsNone(pick_offer_url(None, ["https://cian.ru/cat.php?region=4713"]))
        self.assertEqual(pick_offer_url("https://cian.ru/sale/123/", []), "https://cian.ru/sale/123/")


if __name__ == "__main__":
    unittest.main()