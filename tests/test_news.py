# -*- coding: utf-8 -*-
"""sfm_news: 네이버 금융 응답 꼴 → 화면 자료 (네트워크 없이, _get 을 바꿔 끼움)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_news as N  # noqa: E402

FAKE = {
    "news/stock": [{"total": 1, "items": [{"officeId": "023", "articleId": "0004014460", "officeName": "조선일보",
                                           "datetime": "202612100038", "title": "제목", "titleFull": "제목 전체",
                                           "body": "본문 " * 80, "mobileNewsUrl": "https://n.news.naver.com/mnews/article/023/0004014460"}]}],
    "news/list": [{"tit": "시황 제목", "ohnm": "파이낸셜뉴스", "oid": "014", "aid": "0005616575", "dt": "20261209133710",
                   "subcontent": "요약"}],
    "disclosure/": {"disclosure": {"contents": '<div onclick="x()">본문<script>alert(1)</script></div>'}},
    "disclosure?": [{"disclosureId": 218716522, "title": "공시 제목", "datetime": "2026-12-09T07:55:37", "author": "KOSCOM"}],
    "integration": {"stockName": "삼성전자", "totalInfos": [{"key": "시가", "value": "185,400",
                                                          "compareToPreviousPrice": {"name": "FALLING"}}]},
    "askingPrice": {"lastClosePrice": 187000, "totalSell": "40,585", "totalBuy": "92,224",
                    "sellInfo": [{"price": "182,800", "count": "3,664", "rate": 24}],
                    "buyInfos": [{"price": "182,300", "count": "3,107", "rate": 21}]},
    "polling": {"datas": [{"closePrice": "182,400", "compareToPreviousClosePrice": "-4,600", "fluctuationsRatio": "-2.46",
                           "compareToPreviousPrice": {"name": "FALLING"}, "marketStatus": "CLOSE"}]},
}


def fake_get(url, ttl=60, timeout=12):
    for k, v in FAKE.items():
        if k in url:
            return v
    raise AssertionError(url)


class NewsTest(unittest.TestCase):
    def setUp(self):
        self._g = N._get
        N._get = fake_get

    def tearDown(self):
        N._get = self._g

    def test_stock_news(self):
        it = N.stock_news("005930")["items"][0]
        self.assertEqual(it["title"], "제목 전체")
        self.assertEqual(it["time"], "2026-12-10 00:38")
        self.assertTrue(it["summary"].endswith("…") and len(it["summary"]) <= 111)

    def test_market_news(self):
        r = N.market_news("없는분류")
        self.assertEqual(r["cat"], "mainnews")
        self.assertEqual(r["items"][0]["url"], "https://n.news.naver.com/mnews/article/014/0005616575")
        self.assertEqual(r["items"][0]["time"], "2026-12-09 13:37")

    def test_disclosure(self):
        self.assertEqual(N.disclosures("005930")["items"][0]["time"], "2026-12-09 07:55")
        h = N.disclosure_body("005930", 218716522)["html"]
        self.assertNotIn("<script", h)
        self.assertNotIn("onclick", h)
        self.assertIn("본문", h)

    def test_quote(self):
        q = N.quote_board("005930")
        self.assertEqual((q["price"], q["ratio"], q["dir"]), ("182,400", "-2.46", "FALLING"))
        self.assertEqual(q["sell"][0]["qty"], "3,664")
        self.assertEqual(q["info"][0]["dir"], "FALLING")


if __name__ == "__main__":
    unittest.main()
