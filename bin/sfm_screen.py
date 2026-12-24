# -*- coding: utf-8 -*-
"""타점 전략 · 조건검색 · 목표가 / 리포트 · 일정 (v0.9.15).

- strategies(code)          전략별 타점과 백테스트: 외인평단 (기본 규칙) · 일목균형표 · 볼린저 밴드 돌파 · 이동평균 교차
- screen(market, n)         시가총액 상위 n 종목의 조건검색 자료 (전략별 마지막 타점 · 확인 조건 · RSI · 거래량 배율 · 규칙 백테스트). 거르기는 화면이 한다
- last_signal(code, strat)  하루 자료가 확정된 마지막 거래일에 난 타점 (타점 알림이 씀)
- stock_info(code)          목표가 평균 · 투자의견 · 증권사 리포트 (네이버 증권)
- calendar()                공모주 청약 · 상장, 관심 종목의 일정 관련 공시, 정기보고서 제출 기한

전략 타점은 '조건이 새로 맞은 날' (전날은 안 맞음) 이다. 앞에 자료가 모자라 전날을 알 수 없으면 타점으로 보지 않는다.
계산은 Rust 판 screen.rs 와 값이 같아야 한다 (tests\\compare_full.py). 매수 · 매도 추천이 아니다.
"""
import datetime
import math
from concurrent.futures import ThreadPoolExecutor

import sfm_core as core
import sfm_market as market

STRATS = [("favg", "외인평단"), ("ichi", "일목균형표"), ("boll", "볼린저 밴드 돌파"), ("ma", "이동평균 교차")]
WHY = {"ichi": ("구름대 위 · 전환선 > 기준선 · 종가 > 기준선", "종가가 기준선 아래로 이탈"),
       "boll": ("종가가 볼린저 상단 (20, 2σ) 돌파", "종가가 20일선 아래로 이탈"),
       "ma": ("5일선이 20일선을 상향 돌파", "5일선이 20일선을 하향 돌파")}
WARM = 90                          # 계산 시작일 앞에 붙이는 일봉 수 (일목균형표 52 + 26 일)


# ------------------------------------------------------------ 전략 타점
def _mid(H, L, n):
    """최근 n 일 (최고 + 최저) / 2"""
    return [((max(H[i - n + 1:i + 1]) + min(L[i - n + 1:i + 1])) / 2.0 if i >= n - 1 else None) for i in range(len(H))]


def _conds(rows, key):
    """날마다 (매수 조건, 매도 조건) - 자료가 모자라면 None"""
    C = [r["close"] for r in rows]
    H = [r["high"] or r["close"] for r in rows]          # 거래 정지일은 고가 · 저가가 0
    L = [r["low"] or r["close"] for r in rows]
    n = len(C)
    buy, sell = [None] * n, [None] * n
    if key == "ichi":
        conv, base, long_ = _mid(H, L, 9), _mid(H, L, 26), _mid(H, L, 52)
        for i in range(n):
            if base[i] is None:
                continue
            sell[i] = C[i] < base[i]
            j = i - 26                                    # 선행스팬은 26 일 앞으로 그린다
            if j >= 0 and long_[j] is not None:
                top = max((conv[j] + base[j]) / 2.0, long_[j])
                buy[i] = C[i] > top and conv[i] > base[i] and C[i] > base[i]
    elif key == "boll":
        for i in range(19, n):
            w = C[i - 19:i + 1]
            s, q = sum(w), sum(x * x for x in w)          # 정수로 더해 두 판의 끝자리가 같게
            sd = math.sqrt(20 * q - s * s) / 20.0
            buy[i], sell[i] = C[i] > s / 20.0 + 2.0 * sd, C[i] < s / 20.0
    elif key == "ma":
        for i in range(19, n):
            a, b = sum(C[i - 4:i + 1]) * 4, sum(C[i - 19:i + 1])     # 5 일 평균 x 20 과 20 일 평균 x 20 비교
            buy[i], sell[i] = a > b, a < b
    return buy, sell


def signals(rows, key, warm=()):
    """rows 안의 타점 목록 (i = rows 기준). warm = rows 앞에 붙일 일봉 (지표 준비용, 타점은 내지 않음)"""
    allr, w = list(warm) + list(rows), len(warm)
    buy, sell = _conds(allr, key)
    out = []
    for i in range(max(1, w), len(allr)):
        t = 0 if buy[i] and buy[i - 1] is False else 1 if sell[i] and sell[i - 1] is False else None
        if t is not None:
            out.append({"i": i - w, "date": allr[i]["date"], "type": ("BUY", "SELL")[t], "why": WHY[key][t],
                        "close": allr[i]["close"], "score": 0})
    return out


def _warm(code, first):
    """계산 시작일 앞의 일봉 (3 년 일봉에서). 못 받으면 빈 목록"""
    try:
        return [r for r in core.period_rows(code, "day", 21600)["rows"] if r["date"] < first][-WARM:]
    except Exception:
        return []


def strategies(code):
    code = str(code or "").strip().upper()
    if not core.is_kr(code):
        raise ValueError("타점 전략은 국내 종목만 됩니다.")
    s = core.load_settings()
    rows = core.fetch_rows(code, s["start"], 600)["rows"]
    if not rows:
        raise ValueError("일별 자료가 없습니다.")
    R = core.analyze(rows, s["rule"])
    warm = _warm(code, rows[0]["date"])
    items = []
    for key, name in STRATS:
        if key == "favg":
            sg = [{k: x[k] for k in ("i", "date", "type", "why", "close", "score")} for x in R["signals"]]
            bt = R["backtest"]
        else:
            sg = signals(rows, key, warm)
            bt = core.backtest(R["series"], sg, 0, R["rule"]["cost_pct"])
        items.append({"key": key, "name": name, "signals": sg, "backtest": bt, "last": sg[-1] if sg else None})
    return {"code": code, "from": rows[0]["date"], "to": rows[-1]["date"], "days": len(rows), "warm": len(warm), "items": items}


def last_signal(code, strat, today=None, hm=None):
    """확정된 마지막 거래일에 난 타점, 없으면 None. 오늘 일봉은 15:40 뒤부터, 외인평단은 외국인 순매수가 나온 날까지만 본다."""
    s = core.load_settings()
    rows = core.fetch_rows(code, s["start"], 600)["rows"]
    today, hm = today or core.kst(), hm or core.kst("%H%M")
    if rows and rows[-1]["date"] == today and hm < "1540":
        rows = rows[:-1]
    if strat == "favg":
        while rows and not rows[-1].get("has_flow", True):
            rows = rows[:-1]
    if not rows:
        return None
    sg = core.analyze(rows, s["rule"])["signals"] if strat == "favg" else signals(rows, strat, _warm(code, rows[0]["date"]))
    return sg[-1] if sg and sg[-1]["i"] == len(rows) - 1 else None


# ------------------------------------------------------------ 조건검색
def rsi(C, n=14):
    """RSI (와일더 평활) 마지막 값 - 차트 (chart.js rsi) 와 같은 식"""
    if len(C) <= n:
        return None
    ag = al = 0.0
    for i in range(1, len(C)):
        d = C[i] - C[i - 1]
        g, l = float(max(d, 0)), float(max(-d, 0))
        if i <= n:
            ag, al = ag + g / n, al + l / n
        else:
            ag, al = (ag * (n - 1) + g) / n, (al * (n - 1) + l) / n
    return 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)


def _ago(sg, n):
    return {"type": sg[-1]["type"], "date": sg[-1]["date"], "ago": n - 1 - sg[-1]["i"]} if sg else None


def metrics(rows, rule):
    """한 종목의 조건검색 값 (마지막 날 기준)"""
    R = core.analyze(rows, rule)
    st, bt, n = R["state"], R["backtest"], len(rows)
    C = [r["close"] for r in rows]
    top = max(r["high"] or r["close"] for r in rows)
    x = rsi(C)

    def ret(k):
        return round((C[-1] / C[-1 - k] - 1.0) * 100.0, 2) if n > k and C[-1 - k] else None
    sig = {"favg": _ago(R["signals"], n)}
    for key, _ in STRATS[1:]:
        sig[key] = _ago(signals(rows, key), n)
    return {"date": st["date"], "close": C[-1], "zone": st["zone"], "gap": st["gap"], "checks": st["checks"], "score": len(st["checks"]),
            "vratio": st["vratio"], "mfi": st["mfi"], "rsi": None if x is None else round(x, 1), "ret5": ret(5), "ret20": ret(20),
            "high": round((C[-1] / top - 1.0) * 100.0, 2) if top else None, "sig": sig,
            "bt": {"count": bt["count"], "win_rate": bt["win_rate"], "total": bt["total"], "buy_hold": bt["buy_hold"], "mdd": bt["mdd"]}}


def screen(mk="KOSPI", n=100):
    """시가총액 상위 n 종목 (ETF · ETN 뺌). 일별 자료는 30 분 동안 다시 받지 않는다."""
    mk = mk if mk in market.MARKETS else "KOSPI"
    n = max(20, min(200, int(n)))
    big = []
    for page in range(1, 5):
        got = market._get("%s/stocks/marketValue/%s?page=%d&pageSize=100" % (market.BASE, mk, page), ttl=600).get("stocks", [])
        big += [x for x in got if x.get("stockEndType", "stock") == "stock"]
        if len(big) >= n or not got:
            break
    big = big[:n]
    s = core.load_settings()

    def one(x):
        t = market._stock(x)
        try:
            rows = core.fetch_rows(t["code"], s["start"], 1800)["rows"]
            m = metrics(rows, s["rule"]) if rows else None
        except Exception:
            m = None
        return dict({"code": t["code"], "name": t["name"], "price": t["price"], "ratio": t["ratio"], "mcap": t["mcap"]}, **m) if m else None
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = list(ex.map(one, big))
    ok = [x for x in res if x]
    return {"market": mk, "n": len(big), "count": len(ok), "failed": len(res) - len(ok), "start": s["start"],
            "strats": [{"key": k, "name": v} for k, v in STRATS], "rows": ok}


# ------------------------------------------------------------ 목표가 · 투자의견 · 리포트
def stock_info(code, n=10):
    code = str(code or "").strip().upper()
    if not core.is_kr(code):
        raise ValueError("목표가 · 리포트는 국내 종목만 됩니다.")
    j = market._get("%s/stock/%s/integration" % (market.BASE, code), ttl=600)
    c = j.get("consensusInfo") or {}
    deal = j.get("dealTrendInfos") or []
    px = market._n(deal[0].get("closePrice")) if deal else None
    target = market._n(c.get("priceTargetMean"))
    raw = (market._get("%s/research/stock/%s?pageSize=%d&page=1" % (market.BASE, code, n), ttl=1800) or [])[:n]

    def one(x):
        rid = x.get("researchId")
        try:
            d = market._get("%s/research/company/%s" % (market.BASE, rid), ttl=86400).get("researchContent") or {}
        except Exception:
            d = {}
        goal = market._n(d.get("goalPrice"))
        return {"id": rid, "title": x.get("title", ""), "broker": x.get("brokerName", ""), "date": market._date(x.get("writeDate")),
                "opinion": d.get("opinion") or "", "goal": goal if goal else None,
                "url": "https://m.stock.naver.com/research/company/%s" % rid, "pdf": d.get("attachUrl") or ""}
    with ThreadPoolExecutor(max_workers=6) as ex:
        reports = list(ex.map(one, raw))
    return {"code": code, "name": j.get("stockName", ""), "close": px, "close_date": market._date(deal[0].get("bizdate")) if deal else "", "target": target, "opinion": market._n(c.get("recommMean")),
            "date": market._date(c.get("createDate")), "upside": round((target / px - 1.0) * 100.0, 1) if target and px else None,
            "reports": reports}


# ------------------------------------------------------------ 일정
DISC = [("실적", ("잠정)실적", "잠정실적", "실적공시", "실적 공시", "매출액또는손익")), ("IR", ("기업설명회", "IR개최")), ("주총", ("주주총회",)),
        ("배당", ("배당", "주주명부폐쇄", "기준일")), ("증자", ("유상증자", "무상증자", "전환사채"))]


def disc_kind(title):
    t = str(title or "")
    return next((k for k, ws in DISC if any(w in t for w in ws)), None)


def report_due(today):
    """12 월 결산 상장사의 정기보고서 제출 기한 가운데 오늘 이후 3 개 (사업보고서 = 사업연도 끝 + 90 일, 분기 · 반기 = + 45 일, 주말이면 다음 월요일)"""
    out = []
    for y in (today.year, today.year + 1):
        for name, end, d in (("사업보고서 (%d 년)" % (y - 1), datetime.date(y - 1, 12, 31), 90), ("1분기보고서", datetime.date(y, 3, 31), 45),
                             ("반기보고서", datetime.date(y, 6, 30), 45), ("3분기보고서", datetime.date(y, 9, 30), 45)):
            t = end + datetime.timedelta(days=d)
            t += datetime.timedelta(days={5: 2, 6: 1}.get(t.weekday(), 0))
            if t >= today:
                out.append({"date": t.strftime("%Y-%m-%d"), "name": name})
    return sorted(out, key=lambda x: x["date"])[:3]


def calendar():
    today = core.kst("%Y-%m-%d")
    out = {"today": today, "due": report_due(datetime.date.fromisoformat(today)), "ipo": [], "ipo_wait": 0, "disc": [], "errors": []}
    try:
        for x in market._get("%s/stocks/ipo?page=1&pageSize=60" % market.BASE, ttl=1800).get("ipoCoInfos") or []:
            a, b, c = (market._date(x.get(k)) for k in ("poStartDate", "poEndDate", "listedDueDate"))
            if not a and not c:
                out["ipo_wait"] += 1
            elif max(a, b, c) >= today:
                out["ipo"].append({"name": x.get("itemName", ""), "biz": x.get("bizCategory") or "", "status": x.get("ipoStatus") or "",
                                   "price": market._n(x.get("poPrice")), "lo": market._n(x.get("expectedPoStart")), "hi": market._n(x.get("expectedPoEnd")),
                                   "start": a, "end": b, "list": c, "manager": x.get("leadManager") or ""})
        out["ipo"].sort(key=lambda x: x["start"] or x["list"])
    except Exception as e:
        out["errors"].append("공모주: %s" % type(e).__name__)
    import sfm_news
    ks = [x for x in core.load_settings()["stocks"] if core.is_kr(x["code"])][:40]

    def one(x):
        try:
            return [dict(it, code=x["code"], name=x["name"], kind=disc_kind(it["title"]))
                    for it in sfm_news.disclosures(x["code"], 1, 30)["items"] if disc_kind(it["title"])]
        except Exception:
            return None
    with ThreadPoolExecutor(max_workers=8) as ex:
        got = list(ex.map(one, ks))
    if any(g is None for g in got):
        out["errors"].append("공시: %d 종목 못 받음" % sum(1 for g in got if g is None))
    out["disc"] = sorted((d for g in got if g for d in g), key=lambda d: d["time"], reverse=True)[:60]
    return out
