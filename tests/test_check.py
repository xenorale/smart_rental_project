import unittest
from unittest.mock import patch

from server.check import Check, addresses, evidence


class CheckTests(unittest.TestCase):
    @patch("server.check.search_web")
    def test_scopes(self, search):
        index = addresses("Кольцовская 10")[0]["id"]
        search.return_value = [
            ("https://example.org/1", "Воронеж, Кольцовская 100, шумный двор"),
            ("https://example.org/2", "Воронеж, Кольцовская 10, кв. 21, шумный двор"),
            ("https://example.org/3", "Воронеж, Кольцовская 10, тихий двор"),
        ]
        self.assertEqual(len(evidence(Check(index=index))["items"]), 2)
        self.assertEqual(len(evidence(Check(index=index, flat="21"))["items"]), 1)
        self.assertFalse(evidence(Check(index=index, flat="2"))["items"])
