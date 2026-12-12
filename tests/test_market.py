# -*- coding: utf-8 -*-
"""sfm_market: 네이버 증권 응답 꼴 → 매매동향 · 시장 동향 화면 자료 (네트워크 없이, _get 을 바꿔 끼움)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_market as M  # noqa: E402

TREND = [  # 최신부터
    {"bizdate": "20261209", "foreignerPureBuyQuant": "-687,747", "foreignerHoldRatio": "45.98%", "organPureBuyQuant": "-1,732,537",
     "individualPureBuyQuant": "+2,287,148", "closePrice": "182,400", "compareToPreviousClosePrice": "-4,600",
     "compareToPreviousPrice": {"name": "FALLING"}, "accumulatedTradingVolume": "11,518,412"},
    {"bizdate": "20261208", "foreignerPureBuyQuant": "-1,102,295", "foreignerHoldRatio": "45.99%", "organPureBuyQuant": "-56,744",
     "individualPureBuyQuant": "+1,119,988", "closePrice": "187,000", "compareToPreviousClosePrice": "700",
     "compareToPreviousPrice": {"name": "RISING"}, "accumulatedTradingVolume": "9,000,000"},
]


def stk(code, name, end="stock", ratio="1.00", value="100000000000", mcap="1000000000000"):
    return {"itemCode": code, "stockName": name, "stockEndType": end, "closePriceRaw": "10000", "compareToPreviousClosePriceRaw": "100",
            "fluctuationsRatio": ratio, "compareToPreviousPrice": {"name": "RISING"}, "accumulatedTradingVolumeRaw": "5000",
            "accumulatedTradingValueRaw": value, "marketValueRaw": mcap}


FAKE = [
    ("/stock/AAA/trend", [dict(TREND[0], closePrice="1,000", foreignerPureBuyQuant="+500,000", organPureBuyQuant="-100,000")]),
    ("/stock/BBB/trend", [dict(TREND[0], closePrice="1,000", foreignerPureBuyQuant="-300,000", organPureBuyQuant="+900,000")]),
    ("/stock/005930/trend", TREND),
    ("/index/KOSPI/integration", {"dealTrendInfo": {"bizdate": "20261209", "personalValue": "+3,409", "foreignValue": "-9,306", "institutionalValue": "-3,592"},
                                  "programTrendInfo": {"bizdate": "20261209", "indexDifferenceReal": "-459", "indexBiDifferenceReal": "-6,039", "indexTotalReal": "-6,498"},
                                  "upDownStockInfo": {"upperCount": "4", "riseCount": "475", "lowerCount": "0", "fallCount": "390", "steadyCount": "44"}}),
    ("/index/KOSDAQ/integration", {"dealTrendInfo": {"bizdate": "20261209", "personalValue": "+604", "foreignValue": "-1,227", "institutionalValue": "+795"},
                                   "programTrendInfo": {}, "upDownStockInfo": {}}),
    ("/basic", {"closePrice": "5,260.88", "compareToPreviousClosePrice": "-67.53", "fluctuationsRatio": "-1.27",
                "compareToPreviousPrice": {"name": "FALLING"}, "marketStatus": "CLOSE", "localTradedAt": "2026-12-09T20:15:00+09:00"}),
    ("/price?", [{"localTradedAt": "2026-12-09", "closePrice": "5,260.88", "fluctuationsRatio": "-1.27", "compareToPreviousPrice": {"name": "FALLING"}},
                 {"localTradedAt": "2026-12-08", "closePrice": "5,328.41", "fluctuationsRatio": "2.00", "compareToPreviousPrice": {"name": "RISING"}}]),
    ("trend?bizdate=20261209", {"bizdate": "20261209", "personalValue": "+3,409", "foreignValue": "-9,306", "institutionalValue": "-3,592"}),
    ("trend?bizdate=20261208", {"bizdate": "20261208", "personalValue": "-1,523", "foreignValue": "-10,520", "institutionalValue": "+2,850"}),
    ("/stocks/up/", {"marketStatus": "CLOSE", "stocks": [stk("111111", "가", ratio="29.98"), stk("222222", "KODEX 가", end="etf"), stk("333333", "나", ratio="10.0")]}),
    ("/stocks/theme/497", {"groupInfo": {"name": "토스(toss)", "changeRate": "3.90"}, "themeDescription": "설명",
                           "themeItemInfoMap": {"444444": "토스뱅크 지분 보유."}, "stocks": [stk("444444", "다"), stk("555555", "라")]}),
    ("/stocks/theme?", {"totalCount": 263, "groups": [{"no": 497, "name": "토스(toss)", "changeRate": "3.90", "riseCount": 4, "fallCount": 2, "steadyCount": 0, "totalCount": 6}]}),
    ("/stocks/marketValue/KOSPI?page=1", {"stocks": [stk("AAA", "에이"), stk("ETF1", "KODEX", end="etf"), stk("BBB", "비")]}),
    ("/stocks/marketValue/KOSPI?page=2", {"stocks": []}),
    ("/broker-trades", {"tradingDateKst": "2026-12-09", "foreignEstimate": {"askVolume": "2295078", "bidVolume": "58458", "netVolume": "-2236620"},
                        "items": [{"brokerDisplayName": "한국증권", "askVolume": "1887117", "bidVolume": "238721"},
                                  {"brokerDisplayName": "미래에셋증권", "askVolume": "0", "bidVolume": "203604"},
                                  {"brokerName": "유진투자증권(주)", "askVolume": "70215", "bidVolume": "0"},
                                  {"brokerDisplayName": "KB증권", "askVolume": "1016201", "bidVolume": "1270187"}]}),
]

KRX_FAKE = {
    "dbms/comm/finder/finder_srtisu": {"block1": [{"full_code": "KR7005930003", "short_code": "005930"}]},
    "dbms/MDC_OUT/STAT/srt/MDCSTAT30102_OUT": {"OutBlock_1": [
        {"TRD_DD": "2026/12/10", "CVSRTSELL_TRDVOL": "0", "CVSRTSELL_TRDVAL": "0", "ACC_TRDVOL": "0", "TRDVOL_WT": "0", "UPTICKRULE_EXCPT_TRDVOL": "0"},
        {"TRD_DD": "2026/12/09", "CVSRTSELL_TRDVOL": "230,549", "CVSRTSELL_TRDVAL": "42,036,590,650", "ACC_TRDVOL": "15,804,853", "TRDVOL_WT": "1.46", "UPTICKRULE_EXCPT_TRDVOL": "2,746"},
        {"TRD_DD": "2026/12/07", "CVSRTSELL_TRDVOL": "177,989", "CVSRTSELL_TRDVAL": "33,127,182,450", "ACC_TRDVOL": "21,975,019", "TRDVOL_WT": "0.81", "UPTICKRULE_EXCPT_TRDVOL": "132,000"}]},
    "dbms/MDC_OUT/STAT/srt/MDCSTAT30502_OUT": {"OutBlock_1": [
        {"RPT_DUTY_OCCR_DD": "2026/12/07", "BAL_QTY": "3,623,914", "BAL_AMT": "672,236,047,000", "BAL_RTO": "0.06"}]},
}


def fake_krx(screen, data, ttl=300):
    return KRX_FAKE[data["bld"]]


KOFIA_FAKE = {   # 금융투자협회 공식 화면 12/08 · 12/07 값 (백만 원)
    "STATSCU0100000060BO": [{"TMPV1": "20261208", "TMPV2": 91325878, "TMPV3": 30636435, "TMPV4": 109922120, "TMPV5": 970518, "TMPV6": 3590, "TMPV7": 0.4},
                            {"TMPV1": "20261207", "TMPV2": 92424029, "TMPV3": 31045753, "TMPV4": 109570989, "TMPV5": 867954, "TMPV6": 1971, "TMPV7": 0.2}],
    "STATSCU0100000070BO": [{"TMPV1": "20261208", "TMPV2": 24846105, "TMPV3": 18860839, "TMPV4": 5985266, "TMPV5": 34864, "TMPV6": 30365, "TMPV7": 4498, "TMPV8": 0, "TMPV9": 24628888},
                            {"TMPV1": "20261207", "TMPV2": 24611509, "TMPV3": 18715673, "TMPV4": 5895836, "TMPV5": 44134, "TMPV6": 39513, "TMPV7": 4621, "TMPV8": 0, "TMPV9": 24438630}],
}


def fake_kofia(obj, days, ttl=1800):
    return KOFIA_FAKE[obj]


def fake_get(url, ttl=60, timeout=10):
    for k, v in FAKE:
        if k in url:
            return v
    raise AssertionError(url)


class MarketTest(unittest.TestCase):
    def setUp(self):
        self._g, self._k, self._f = M._get, M._krx_post, M._kofia
        M._get, M._krx_post, M._kofia = fake_get, fake_krx, fake_kofia
        M._FLOW.clear()
        M._ISIN.clear()

    def tearDown(self):
        M._get, M._krx_post, M._kofia = self._g, self._k, self._f

    def test_funds(self):
        f = M.market_funds(20)
        self.assertEqual((f["from"], f["to"], f["days"]), ("2026-12-07", "2026-12-08", 2))
        t = f["rows"][0]
        self.assertEqual((t["deposit"], t["credit"], t["credit_kospi"], t["credit_kosdaq"]), (913258.8, 248461.0, 188608.4, 59852.7))   # 백만 원 ÷ 100 = 억 원
        self.assertEqual((t["misu"], t["bandae"], t["bandae_ratio"], t["stock_loan"]), (9705.2, 35.9, 0.4, 246288.9))
        self.assertAlmostEqual(t["credit"], t["credit_kospi"] + t["credit_kosdaq"], places=0)   # 전체 = 유가증권 + 코스닥
        self.assertEqual(f["chg"]["deposit"]["day"], round(913258.8 - 924240.3, 1))

    def test_broker(self):
        b = M.broker_trades("005930", 5)
        self.assertEqual(b["date"], "2026-12-09")
        self.assertEqual([x["name"] for x in b["sell"]], ["한국증권", "KB증권", "유진투자증권(주)"])   # 0 은 그쪽 상위가 아님 → 뺌
        self.assertEqual([x["name"] for x in b["buy"]], ["KB증권", "한국증권", "미래에셋증권"])
        self.assertEqual(b["foreign"], {"sell": 2295078, "buy": 58458, "net": -2236620})

    def test_short(self):
        s = M.short_sell("005930", 20)
        self.assertEqual(s["isin"], "KR7005930003")
        self.assertEqual([r["date"] for r in s["rows"]], ["2026-12-09", "2026-12-07"])     # 거래량 0 인 날 (장 시작 전) 뺌
        r = s["rows"][0]
        self.assertEqual((r["qty"], r["amt"], r["ratio"], r["bal"]), (230549, 420.4, 1.46, None))
        self.assertEqual((s["rows"][1]["bal"], s["rows"][1]["bal_ratio"]), (3623914, 0.06))
        self.assertEqual(s["sum"]["ratio"], round((230549 + 177989) / (15804853 + 21975019) * 100, 2))
        self.assertEqual((s["sum"]["bal"], s["sum"]["bal_date"], s["sum"]["bal_amt"]), (3623914, "2026-12-07", 6722.4))
        with self.assertRaises(ValueError):
            M.short_sell("069500")

    def test_stock_flow(self):
        d = M.stock_flow("005930", 2)
        self.assertEqual((d["from"], d["to"], d["days"]), ("2026-12-08", "2026-12-09", 2))
        r = d["rows"][0]
        self.assertEqual((r["f"], r["i"], r["p"], r["hold"]), (-687747, -1732537, 2287148, 45.98))
        self.assertAlmostEqual(r["fa"], round(-687747 * 182400 / 1e8, 1))          # 금액 = 수량 × 그날 종가 (억 원)
        self.assertAlmostEqual(r["ratio"], round(-4600 / 187000 * 100, 2))
        self.assertEqual(d["sum"]["f"], -687747 - 1102295)
        self.assertAlmostEqual(d["sum"]["hold_chg"], -0.01)                        # 최신 - 가장 옛날

    def test_market_trend(self):
        m = M.market_trend(2)["markets"]
        k = m["KOSPI"]
        self.assertEqual(k["deal"], {"date": "2026-12-09", "p": 3409, "f": -9306, "i": -3592})
        self.assertEqual(k["program"]["total"], -6498)
        self.assertEqual(k["updown"], {"upper": 4, "rise": 475, "steady": 44, "fall": 390, "lower": 0})
        self.assertEqual([(r["date"], r["f"], r["close"]) for r in k["daily"]], [("2026-12-09", -9306, 5260.88), ("2026-12-08", -10520, 5328.41)])
        self.assertEqual(k["index"]["status"], "CLOSE")
        self.assertEqual(m["KOSDAQ"]["updown"]["rise"], 0)                         # 빈 자료 → 0

    def test_rank_etf_and_kind(self):
        r = M.market_rank("up", "KOSPI", 10, False)
        self.assertEqual([x["code"] for x in r["items"]], ["111111", "333333"])     # ETF 뺌
        self.assertEqual(len(M.market_rank("up", "KOSPI", 10, True)["items"]), 3)
        self.assertEqual(r["items"][0]["value"], 1000.0)                           # 원 → 억 원
        with self.assertRaises(ValueError):
            M.market_rank("nope")

    def test_themes(self):
        t = M.themes(5)
        self.assertEqual((t["total"], t["items"][0]["name"], t["items"][0]["ratio"]), (263, "토스(toss)", 3.9))
        s = M.theme_stocks(497, 5)
        self.assertEqual((s["name"], s["desc"], s["items"][0]["code"]), ("토스(toss)", "설명", "444444"))
        self.assertEqual([x["why"] for x in s["items"]], ["토스뱅크 지분 보유.", ""])     # 편입 사유 (없으면 빈 글)

    def test_flow_rank(self):
        f = M.flow_rank("KOSPI", 1, 5)
        self.assertEqual(f["count"], 2)                                            # ETF 뺌
        self.assertEqual([x["code"] for x in f["f_buy"]], ["AAA", "BBB"])
        self.assertEqual([x["code"] for x in f["i_buy"]], ["BBB", "AAA"])
        self.assertAlmostEqual(f["f_buy"][0]["fa"], 5.0)                           # 500,000 × 1,000 원 = 5 억


if __name__ == "__main__":
    unittest.main()
