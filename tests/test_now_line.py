# -*- coding: utf-8 -*-
"""[타점 목록] 현재 상태 줄 (v0.9.14, index.html nowCond) 이 말하는 다음 타점 조건이 sfm_core.analyze 의 실제 타점과 같은지.
화면의 함수를 그대로 node 로 돌린다 (node 가 없으면 건너뜀). 네트워크는 쓰지 않는다."""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_core as core  # noqa: E402


def row(i, close, net):
    return {"date": str(20260601 + i), "open": close, "high": close, "low": close, "close": close, "volume": 100,
            "frgn": net, "inst": 0, "indiv": 0, "hold": "", "has_flow": True}


@unittest.skipUnless(shutil.which("node"), "node 없음")
class NowLine(unittest.TestCase):
    def cond(self, cases):
        with open(os.path.join(HERE, "..", "bin", "ui", "index.html"), encoding="utf-8") as f:
            fn = re.search(r"function nowCond\(S, R\)\{.*?\n  return o; \}", f.read(), re.S).group(0)
        js = fn + "\nvar c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(c.map(function(x){return nowCond(x[0],x[1]);})));"
        r = subprocess.run(["node", "-e", js], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_next_signal(self):
        """임의 자료 600 개: 다음 날 종가 · 순매수를 넣었을 때의 타점 = 상태 줄 조건으로 예상한 타점."""
        rnd, cases, nxt = random.Random(7), [], []
        for _ in range(600):
            n, px, rows = rnd.randint(1, 25), 10000, []
            for i in range(n + 1):
                px = max(1000, px + rnd.randint(-400, 400))
                rows.append(row(i, px, rnd.choice([-3, -2, -1, 0, 1, 2]) * 10))
            rule = {"flat_days": rnd.choice([1, 2, 3])}
            a = core.analyze(rows[:-1], rule)
            cases.append([a["series"], a["rule"]])
            g = core.analyze(rows, rule)["signals"]
            nxt.append((rows[-1], g[-1]["type"] if g and g[-1]["i"] == n else None))
        seen = set()
        for (S, R), o, (r, real) in zip(cases, self.cond(cases), nxt):
            c, net = r["close"], r["frgn"]
            if o["avg"] is not None and abs(c - o["avg"]) <= 1:
                continue                       # 화면 평단은 원 단위로 반올림한 값이라 1 원 차이는 판정하지 않음
            want = None
            if o["restart"] and net > 0:
                want = "BUY"
            elif o["zone"] == "below" and c >= o["floor"]:
                want = "BUY"
            elif o["zone"] == "above" and c < o["floor"]:
                want = "SELL"
            elif o["zone"] == "above" and not o["restart"] and net > 0 and o["flatLeft"] == 0:
                want = "BUY"
            self.assertEqual(want, real, (o, r))
            seen.add((o["zone"], real))
        self.assertTrue({("below", "BUY"), ("above", "SELL"), ("above", "BUY"), ("none", "BUY")} <= seen, seen)

    def test_days_and_pending(self):
        rows = [row(0, 1000, 10), row(1, 900, -10), row(2, 890, -10), row(3, 880, 0)]
        rows[-1]["has_flow"] = False
        a = core.analyze(rows)
        o = self.cond([[a["series"], a["rule"]]])[0]
        self.assertEqual((o["zone"], o["days"], o["floor"], o["restart"], o["pending"]), ("below", 3, 1000, True, True))


if __name__ == "__main__":
    unittest.main()
