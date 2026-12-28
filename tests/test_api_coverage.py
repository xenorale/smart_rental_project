import json
import subprocess
from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from server import main, place_reviews, updates, environment
from server.fetcher import run_cian_fetch, FetchError


def response(text, code=200):
    return httpx.Response(code, text=text, request=httpx.Request("GET","https://example.org"))


class ApiTests(TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.addCleanup(main.summaries.clear)
        self.addCleanup(place_reviews.cache.clear)

    def test_routes(self):
        for path in ["health","config","places?q=Кольцовская","map","sources","area/25171"]:
            self.assertEqual(self.client.get("/api/"+path).status_code,200,path)
        for path in ["area/-1","passport/999999","homes/missing"]:
            self.assertEqual(self.client.get("/api/"+path).status_code,404)
        for path in ["updates/1?days=40","updates/1?district=А","addresses?q=x"]:
            self.assertEqual(self.client.get("/api/"+path).status_code,422)

    @patch("server.main.merge_archive", lambda data, days: data)
    @patch("server.main.candidates")
    @patch("server.main.classify")
    def test_summary_cache(self, model, collect):
        row = dict(topic="Вода", url="https://example.org", text="Завтра отключат воду", date=date.today().isoformat())
        collect.return_value = dict(target="Тест",items=[row],checks=[])
        model.return_value = {"0":"plan"}
        for _ in range(2):
            data = self.client.get("/api/updates/1").json()
            self.assertEqual(data["groups"][0]["kind"],"plan")
        model.assert_called_once()
        row["text"]="Обновили сообщение"
        model.side_effect=httpx.ReadTimeout("timeout")
        self.assertTrue(self.client.get("/api/updates/1").json()["unavailable"])
        collect.return_value["items"]=[]
        self.assertEqual(self.client.get("/api/updates/1").json()["groups"],[])

    @patch("httpx.AsyncClient.post")
    def test_verified_summary(self, post):
        review = "Рядом тихий парк"
        payload = {"pros":[{"source":1,"quote":review}],"cons":[{"source":1,"quote":"Нет парковки"}]}
        post.return_value=response(json.dumps({"message":{"content":json.dumps(payload)}}))
        data=self.client.post("/api/analyse",json=[review]).json()
        self.assertEqual(data["pros"],payload["pros"])
        self.assertFalse(data["cons"])
        self.assertEqual(post.call_args.kwargs["json"]["options"]["num_gpu"],0)
        post.return_value=response('{"message":{"content":"{}"}}')
        self.assertEqual(self.client.post("/api/analyse",json=[review]).status_code,503)
        for invalid in [[],[" "],["a"*451],["a"]*7]:
            self.assertEqual(self.client.post("/api/analyse",json=invalid).status_code,422)

    @patch("server.main.ollama_pros_cons")
    @patch("subprocess.run")
    def test_place_cache_isolation(self, run, model):
        model.return_value={"pros":["ok"]}
        run.return_value=SimpleNamespace(stdout='{"ok":true,"organizations":[{"reviews":["отзыв"]}]}')
        url="/api/places/reviews?address=Воронеж"
        self.assertTrue(self.client.get(url+"&with_summary=true").json()["summary"])
        self.assertNotIn("summary",place_reviews.cached("Воронеж"))
        self.assertIsNone(self.client.get(url).json()["summary"])
        run.assert_called_once()
        run.side_effect=subprocess.TimeoutExpired("node",1)
        self.assertEqual(self.client.get(url+"2").status_code,502)
        with self.assertRaises(FetchError):
            run_cian_fetch(1)

    @patch("server.main.ollama_pros_cons")
    def test_catalog_summary(self, model):
        url="/api/homes/"+next(iter(main.all_homes()))+"/summary"
        model.return_value={"pros":[]}
        self.assertEqual(self.client.post(url).json(),model.return_value)
        self.client.post(url)
        model.assert_called_once()
        model.side_effect=httpx.ReadTimeout("offline")
        self.assertEqual(self.client.post(url+"?scope=flat").status_code,503)
        self.assertEqual(self.client.post("/api/homes/unknown/summary").status_code,404)

    @patch("httpx.Client.get")
    def test_passport(self,get):
        get.side_effect=[response('<a href="/dom/7">г. Воронеж, ул. Тестовая, д. 7</a>'),
                         response('<div property="content:encoded">Тестовая, д. 7. построен в 1998 году, 5 этажный</div>')]
        self.assertEqual(environment.passport("улица Тестовая, 7")["facts"]["Этажей"],"5")
        get.side_effect=None
        get.return_value=response("нет совпадений")
        with patch("httpx.get",return_value=response("<title>Воронеж, ул. Тестовая, д. 7 — дом</title>Воронеж, ул. Тестовая, д. 7: год постройки — 2020, 19 этажей")):
            self.assertEqual(environment.passport("улица Тестовая, 7")["source"],"OSSDoc")
            self.assertIn("error",environment.passport("улица Тестовая, 7к1"))

    @patch("httpx.Client.get")
    def test_passport_rejects_another_building(self,get):
        get.side_effect=[response('<a href="/dom/7">г. Воронеж, ул. Тестовая, д. 7</a>'),
                         response('<div property="content:encoded">Тестовая, д. 7к1. построен в 1998 году, 5 этажный</div>')]
        self.assertIn("error",environment.domdata("улица Тестовая, 7"))

    @patch("httpx.get")
    def test_feed_failures(self,get):
        feed=next(iter(updates.FEEDS))
        get.return_value=response('<rss><channel><item><pubDate>Mon, 28 Dec 2026 10:00:00 GMT</pubDate><link>https://example.org</link><title>Парк</title></item></channel></rss>')
        self.assertEqual(updates.read(feed,"",1)[0][0][2],"Парк")
        get.return_value=response("bad",429)
        self.assertIn("429",updates.read(feed,"",2)[1])
        get.side_effect=httpx.ReadTimeout("offline")
        self.assertTrue(updates.read("adm_vrn","район",3)[1])
