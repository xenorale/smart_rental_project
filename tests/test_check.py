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

    def test_house_suffixes(self):
        for text in ("Невского 48 S3", "Владимира Невского 48стр3", "Невского, 48, строение 3"):
            self.assertEqual([a["id"] for a in addresses(text) if a["exact"]], [17119])
        self.assertEqual(sum(a["exact"] for a in addresses("Ленина 1")), 2)
        self.assertEqual([a["id"] for a in addresses("Станкевича 45") if a["exact"]], [25171])

    def test_path_follows_walk_graph(self):
        from server.check import area, road_graph
        graph = road_graph()
        report = area(17119)
        root, start = graph.snap(*report["center"], "walk")
        nodes = {tuple(p):i for i,p in enumerate(graph.points)}
        for place in report["places"]:
            if place["minutes"] is None:
                continue
            end, finish = graph.snap(*place["point"], "walk")
            path = [nodes[tuple(p)] for p in place["path"]]
            self.assertEqual((path[0],path[-1]), (root,end))
            cost = sum(min(c for n,c in graph.reverse["walk"][a] if n==b) for a,b in zip(path,path[1:]))
            self.assertEqual(start+cost+finish,place["seconds"])
