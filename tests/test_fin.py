# -*- coding: utf-8 -*-
"""재무 보기: DART 응답 꼴 (fnlttSinglAcntAll) 시험 자료로 주요 계정 뽑기 · 연결 → 별도 대체 · 키 검사."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_fin as F  # noqa: E402


def row(sj, aid, nm, th, fr, bf="", detail="-", ordv=1, add=""):
    return {"sj_div": sj, "account_id": aid, "account_nm": nm, "account_detail": detail, "thstrm_nm": "제 57 기",
            "frmtrm_nm": "제 56 기", "bfefrmtrm_nm": "제 55 기", "thstrm_amount": th, "frmtrm_amount": fr,
            "bfefrmtrm_amount": bf, "thstrm_add_amount": add, "ord": str(ordv), "currency": "KRW"}


SAMPLE = [
    row("IS", "ifrs-full_Revenue", "매출액", "300,000,000,000", "250,000,000,000", "200,000,000,000", ordv=1),
    row("IS", "ifrs-full_CostOfSales", "매출원가", "180000000000", "160000000000", "130000000000", ordv=2),
    row("IS", "ifrs-full_GrossProfit", "매출총이익", "120000000000", "90000000000", "70000000000", ordv=3),
    row("IS", "dart_OperatingIncomeLoss", "영업이익", "40000000000", "-5000000000", "20000000000", ordv=4),
    row("IS", "ifrs-full_ProfitLossBeforeTax", "법인세비용차감전순이익", "42000000000", "-3000000000", "21000000000", ordv=5),
    row("IS", "ifrs-full_ProfitLoss", "당기순이익", "33000000000", "-2000000000", "16000000000", ordv=6),
    row("CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", "50000000000", "10000000000", "30000000000", ordv=1),
    row("CF", "ifrs-full_CashFlowsFromUsedInInvestingActivities", "투자활동현금흐름", "-30000000000", "-20000000000", "-25000000000", ordv=2),
    row("CF", "-표준계정코드 미사용-", "재무활동으로 인한 현금흐름", "-5000000000", "8000000000", "1000000000", ordv=3),
    row("BS", "ifrs-full_CurrentProvisions", "유동충당부채", "1000000000", "900000000", "", ordv=1),
    row("BS", "ifrs-full_NoncurrentProvisions", "비유동충당부채", "2000000000", "1500000000", "", ordv=2),
    row("BS", "ifrs-full_RetainedEarnings", "이익잉여금", "500000000000", "470000000000", "", ordv=3),
    row("BS", "ifrs-full_RetainedEarnings", "이익잉여금", "1", "1", "", detail="자본 [member]|지배기업", ordv=4),
]


class FinTest(unittest.TestCase):
    def setUp(self):
        self._cc, self._dj, self._cache = F.corp_code, F._dart_json, dict(F._cache)
        F._cache.clear()
        F.corp_code = lambda code: ("00999999", "시험회사")
        self.calls = []

        def fake(api, **p):
            self.calls.append(p)
            if p["fs_div"] == "CFS":
                return {"status": "013", "list": []}      # 연결 없음 → 별도로 다시
            return {"status": "000", "list": SAMPLE if p["bsns_year"] == "2025" else []}
        F._dart_json = fake

    def tearDown(self):
        F.corp_code, F._dart_json = self._cc, self._dj
        F._cache.clear()
        F._cache.update(self._cache)

    def test_keys_and_fallback(self):
        r = F.statements("123450", 2025, "11011", "CFS")
        self.assertEqual(r["fs_div"], "OFS")
        self.assertEqual([c["k"] for c in r["cols"]], ["th", "fr", "bf"])
        K = {k["k"]: k["values"] for k in r["keys"]}
        self.assertEqual(K["rev"]["th"], 300e9)
        self.assertEqual(K["op"]["fr"], -5e9)
        self.assertEqual(K["pbt"]["bf"], 21e9)
        self.assertEqual(K["cff"]["th"], -5e9)                 # 이름으로 찾기
        self.assertEqual(K["prov"]["th"], 3e9)                 # 유동 + 비유동
        self.assertEqual(K["re"]["th"], 500e9)                 # 세부 (member) 줄은 빼기
        self.assertEqual([g["sj"] for g in r["groups"]], ["IS", "CF", "BS"])

    def test_latest_year_search(self):
        F._dart_json = lambda api, **p: {"status": "000", "list": SAMPLE if p["bsns_year"] == "2025" else []}
        r = F.statements("123450", None, "11011", "CFS")
        self.assertEqual(r["year"], 2025)

    def test_key_check(self):
        old = F.KEY_PATH
        F.KEY_PATH = os.path.join(tempfile.mkdtemp(), "dart.json")
        try:
            with self.assertRaises(ValueError):
                F.key_set("short")
            st = F.key_set("a" * 40)
            self.assertTrue(st["set"])
            self.assertEqual(st["masked"], "aaaa…aaaa")
            self.assertFalse(F.key_set("")["set"])
        finally:
            F.KEY_PATH = old


if __name__ == "__main__":
    unittest.main()
