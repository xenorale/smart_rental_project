import unittest
from unittest.mock import patch

from ddgs.exceptions import TimeoutException

from server.check import Check, area, evidence
from server.discussions import comments


class EnvironmentTests(unittest.TestCase):
    def test_routes(self):
        places = area(4410)["places"]
        self.assertTrue(any(p["kind"] == "paid" and p["meters"] <= 500 for p in places))
        self.assertTrue(all(p["minutes"] and p["route"].endswith("rtt=pd") for p in places))

    @patch("server.check.search_web", side_effect=TimeoutException())
    def test_timeout(self, _):
        self.assertIn("не успели", evidence(Check(index=4410))["reason"])

    def test_district(self):
        page = '<div id="post-42"><meta itemprop="datePublished" content="2022-01-05"><div itemprop="text"><p>В Советском районе мне нравятся парки и скверы.</p></div>'
        self.assertEqual(comments(page,"url","Советский")[0]["url"], "url#post-42")
        self.assertEqual(comments(page,"url","Ленинский"), [])
