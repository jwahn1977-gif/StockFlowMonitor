# -*- coding: utf-8 -*-
"""전투력 상황판 (v0.9.17): 종목마다 능력치 6 개 (추세 · 수급 · 거래 힘 · 재무 · 가치 · 안정, 0 ~ 100) 를 매긴다.

- base(extra)    대상 종목 (코스피 시총 상위 100 + 코스닥 50 + extra 의 국내 종목) 과 시장 동향
- rows(items)    items = [[코드, 업종 이름], ...] 의 능력치 · 최근 21 일 변화 · 근거 값. 화면이 나눠 불러 진행률을 보인다

비중을 곱해 전투력 (0 ~ 10,000) 으로 합치는 일은 화면 (power.js) 이 한다 (단기 · 균형 · 장기를 바로 바꾸게).
계산은 Rust 판 power.rs 와 값이 같아야 한다 (tests\\compare_full.py). 지금 상태를 모은 점수이고 매수 · 매도 추천이 아니다.
"""
import math
from concurrent.futures import ThreadPoolExecutor

import sfm_core as core
import sfm_market as market

TOP = (("코스피", "KOSPI", 100), ("코스닥", "KOSDAQ", 50))
FIN = ("은행", "증권", "손해보험", "생명보험", "카드")          # 부채비율을 보지 않는 업종
DAYS = 60                                                       # 이만큼 일별 자료가 있어야 점수를 매긴다


def lin(x, a, b):
    """x 가 a 이면 0, b 이면 100 (사이는 곧은 선, 밖은 잘라 냄). a > b 이면 작을수록 높은 점수"""
    return None if x is None else max(0.0, min(100.0, (x - a) / (b - a) * 100.0))


def wavg(ps):
    """[(값, 비중)] 의 가중 평균 - 값이 없는 항목은 빼고 나머지 비중으로"""
    ps = [(v, w) for v, w in ps if v is not None]
    t = sum(w for _, w in ps)
    return sum(v * w for v, w in ps) / t if t else None


def _rd(x, k):
    return None if x is None else round(x, k)


def _pre(xs):
    out = [0.0]
    for x in xs:
        out.append(out[-1] + x)
    return out


def price_stats(rows):
    """날마다 (추세, 수급, 거래 힘, 안정, 근거 값) - DAYS 일이 찬 날부터, 앞은 None"""
    n = len(rows)
    C, H, L, V = ([float(r[k]) for r in rows] for k in ("close", "high", "low", "volume"))
    H = [h or c for h, c in zip(H, C)]                          # 거래 정지일은 고가 · 저가가 0
    L = [x or c for x, c in zip(L, C)]
    fa, _ = core.avg_cost_series(C, [r["frgn"] for r in rows])
    cm, mf = core.cmf(H, L, C, V, 20), core.mfi(H, L, C, V, 14)
    pc, pv = _pre(C), _pre([c * v for c, v in zip(C, V)])
    pn = _pre([float(r["frgn"] + r["inst"]) * c for r, c in zip(rows, C)])
    lr = [0.0] + [math.log(C[i] / C[i - 1]) if C[i] > 0 and C[i - 1] > 0 else 0.0 for i in range(1, n)]
    out = [None] * n
    for i in range(DAYS - 1, n):
        c = C[i]
        m20, m60 = (pc[i + 1] - pc[i - 19]) / 20.0, (pc[i + 1] - pc[i - 59]) / 60.0
        if not m20 or not m60:
            continue
        hi, lo = max(H[i - 59:i + 1]), min(L[i - 59:i + 1])
        d20, m2060 = c / m20 - 1.0, m20 / m60 - 1.0
        tr = wavg([(lin(d20, -.10, .10), 35), (lin(m2060, -.10, .10), 35), (lin(c, lo, hi) if hi > lo else None, 30)])
        v20, v5 = pv[i + 1] - pv[i - 19], pv[i + 1] - pv[i - 4]
        r20 = (pn[i + 1] - pn[i - 19]) / v20 if v20 > 0 else None
        r5 = (pn[i + 1] - pn[i - 4]) / v5 if v5 > 0 else None
        gap = c / fa[i] - 1.0 if fa[i] else None
        fl = wavg([(lin(r20, -.10, .10), 50), (lin(r5, -.15, .15), 25), (lin(gap, -.10, .10), 25)])
        up = sum(V[k] for k in range(i - 19, i + 1) if C[k] > C[k - 1])
        dn = sum(V[k] for k in range(i - 19, i + 1) if C[k] < C[k - 1])
        us = up / (up + dn) if up + dn else None
        en = wavg([(lin(cm[i], -.25, .25), 40), (lin(mf[i], 20, 80), 30), (lin(us, .3, .7), 30)])
        xs = lr[i - 19:i + 1]
        mu = sum(xs) / 20.0
        vol = math.sqrt(sum((x - mu) * (x - mu) for x in xs) / 19.0) * math.sqrt(252.0)
        dd = c / max(C[i - 59:i + 1]) - 1.0
        st = wavg([(lin(vol, .90, .20), 60), (lin(dd, -.40, 0.0), 40)])
        out[i] = (tr, fl, en, st, {"d20": d20, "m2060": m2060, "pos60": (c - lo) / (hi - lo) if hi > lo else None, "r20": r20, "r5": r5,
                                   "gap": gap, "cmf": cm[i], "mfi": mf[i], "us": us, "vol": vol, "dd": dd})
    return out


def quality(f, bank):
    """재무 점수와 근거. 추정치는 빼고 값이 있는 마지막 기간을 쓴다"""
    def last(kind, title):
        t = f[kind]
        row = next((r for r in t["rows"] if r["title"] == title), None)
        ks = [p["key"] for p in t["periods"] if not p["est"]] if row else []
        return [(k, row["values"].get(k)) for k in ks if row["values"].get(k) is not None]

    def end(xs):
        return xs[-1][1] if xs else None
    op, g, gt = last("quarter", "영업이익"), None, None
    if op:
        k, v = op[-1]
        prev = dict(op).get(str(int(k[:4]) - 1) + k[4:])
        if prev is not None:                                    # 1 년 전이 적자면 배율이 뜻이 없어 점수만 위 · 아래 끝으로
            g = v / prev - 1.0 if prev > 0 else (1.0 if v > 0 else -1.0)
            gt = ("up" if v > 0 else "loss") if prev <= 0 else ("down" if v < 0 else None)
    r = {"roe": end(last("annual", "ROE")), "opm": end(last("annual", "영업이익률")), "debt": None if bank else end(last("annual", "부채비율")), "g": g, "gt": gt}
    return wavg([(lin(r["roe"], 0, 20), 30), (lin(r["opm"], 0, 20), 25), (lin(r["debt"], 200, 40), 20), (lin(g, -.3, .5), 25)]), r


def _num(s):
    return market._n(str(s if s is not None else "").replace("배", "").replace("원", ""))


def value(info, close):
    """가치 점수와 근거 (추정 PER · EPS 가 있으면 그것부터)"""
    t = {x.get("key"): x.get("value") for x in info.get("totalInfos") or []}
    per, eps = _num(t.get("추정PER")) or _num(t.get("PER")), _num(t.get("추정EPS")) or _num(t.get("EPS"))
    pbr, dy = _num(t.get("PBR")), _num(t.get("배당수익률"))
    tg = _num((info.get("consensusInfo") or {}).get("priceTargetMean"))
    up = tg / close - 1.0 if tg and close else None
    loss = eps is not None and eps < 0
    r = {"per": per, "pbr": pbr, "div": dy, "up": up, "loss": loss}
    if per is None and pbr is None and up is None and dy is None and not loss:
        return None, r
    return wavg([(0.0 if loss else lin(per, 30, 6), 35), (lin(pbr, 4, .5), 25), (lin(up, 0, .5), 25), (lin(dy or 0.0, 0, 5), 15)]), r


def _start(s):
    """규칙 설정의 시작일. 너무 가까우면 (60 거래일이 안 차면) 200 일쯤 앞 달의 1 일"""
    return min(str(s["start"]), core.kst(days_ago=200)[:6] + "01")


def one(code, group, start, rule):
    """한 종목. 자료가 DAYS 일보다 짧으면 None"""
    import sfm_fin
    import sfm_screen
    rows = core.fetch_rows(code, start, 1800)["rows"]
    ps = price_stats(rows) if len(rows) >= DAYS else []
    if not ps or ps[-1] is None:
        return None
    miss, q, v, qr, vr = 0, None, None, {}, {}
    try:
        q, qr = quality(sfm_fin.summary(code), group in FIN)
    except Exception:
        miss += 1
    try:
        v, vr = value(market._get("%s/stock/%s/integration" % (market.BASE, code), ttl=1800), rows[-1]["close"])
    except Exception:
        miss += 1
    p, sg = ps[-1], core.analyze(rows, rule)["signals"]
    x = sfm_screen.rsi([r["close"] for r in rows])
    r = {k: (_rd(w, 4) if isinstance(w, float) else w) for k, w in dict(p[4], **qr, **vr).items()}
    return {"c": code, "date": rows[-1]["date"], "st": [_rd(w, 1) for w in (p[0], p[1], p[2], q, v, p[3])],
            "h": [[None if w is None else round(w) for w in d[:4]] for d in ps[-21:] if d], "rsi": _rd(x, 1),
            "sell": len(rows) - 1 - sg[-1]["i"] if sg and sg[-1]["type"] == "SELL" else None, "miss": miss, "r": r}


def rows(items):
    """[[코드, 업종], ...] (한 번에 40 까지) → rows · short (자료가 짧음) · failed (받기 실패)"""
    s = core.load_settings()
    start = _start(s)
    jobs = [(str(x[0]).strip().upper(), str(x[1])) for x in (items or [])[:40]]
    jobs = [x for x in jobs if core.is_kr(x[0])]

    def run(x):
        try:
            return one(x[0], x[1], start, s["rule"]) or "short"
        except Exception:
            return "failed"
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = list(ex.map(run, jobs))
    return {"rows": [r for r in res if isinstance(r, dict)], "short": [j[0] for j, r in zip(jobs, res) if r == "short"],
            "failed": [j[0] for j, r in zip(jobs, res) if r == "failed"]}


def base(extra=None):
    """대상 종목 목록 (시가총액 큰 순서) 과 두 시장의 20 일 동향"""
    import sfm_us
    with ThreadPoolExecutor(max_workers=2) as ex:
        fl = ex.submit(lambda: sfm_us._cached("power", 60, lambda: sfm_us._kr_list("kr", 100000)))
        ft = ex.submit(market.market_trend, 20)
        every, trend = fl.result(), ft.result()
    if not every:
        raise ValueError("종목 목록을 받지 못했습니다. 잠시 뒤 다시 해 주세요.")
    want = [str(c).strip().upper() for c in (extra or [])]
    want = [c for c in want if core.is_kr(c)][:60]
    left, out = {k: n for k, _, n in TOP}, []
    for x in every:
        if left[x["sub"]] > 0:
            left[x["sub"]] -= 1
        elif x["code"] not in want:
            continue
        out.append({"c": x["code"], "n": x["name"], "m": "KOSPI" if x["sub"] == "코스피" else "KOSDAQ", "g": x["group"],
                    "cap": round(x["cap"] / 1e8, 1), "px": x["price"], "pct": x["pct"]})
    have = {x["c"] for x in out}
    return {"time": core.kst("%Y-%m-%d %H:%M"), "stocks": out, "skipped": [c for c in dict.fromkeys(want) if c not in have], "market": trend["markets"]}
