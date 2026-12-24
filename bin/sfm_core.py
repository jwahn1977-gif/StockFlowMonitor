# -*- coding: utf-8 -*-
"""StockFlowMonitor 계산 모듈 - 자료 수집 · 투자자별 매수평단 · 거래량 / 자금 흐름 지표 · 타점 · 백테스트.

파이썬 기본 라이브러리만 쓴다. 자료 출처: 네이버 금융 (일봉 · 투자자별 순매수 수량).
평단은 '순매수량 x 종가' 로 만든 추정값이다 (실제 체결 단가가 아니다).
"""
import datetime
import json
import os
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("SFM_ROOT") or (os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(HERE))   # exe 는 자기 폴더 기준, 안드로이드는 앱 저장소 (SFM_ROOT)

# 날짜는 기기 시간대가 아니라 한국 시간 (KST) 으로 - 해외에서 써도 오늘 일봉 · 분봉 · 알림 날짜가 맞게 (2026-12-13 검토 P8)
KST = datetime.timezone(datetime.timedelta(hours=9))


def kst(fmt="%Y%m%d", days_ago=0):
    """지금 한국 시각을 fmt 글자로 (days_ago 일 전)."""
    return (datetime.datetime.now(KST) - datetime.timedelta(days=days_ago)).strftime(fmt)
DATA_DIR = os.path.join(ROOT, "data")
CONFIG_PATH = os.path.join(ROOT, "config", "settings.json")
UA = {"User-Agent": "Mozilla/5.0"}

DEFAULT_SETTINGS = {
    "start": "20260601",
    "stocks": [
        {"code": "005930", "name": "삼성전자"},
        {"code": "000660", "name": "SK하이닉스"},
        {"code": "006400", "name": "삼성SDI"},
        {"code": "034020", "name": "두산에너빌리티"},
        {"code": "066570", "name": "LG전자"},
    ],
    "rule": {
        "flat_days": 1,        # 평단이 이 일수 이상 멈춰 있다가 다시 오르면 '평단 상승 시작'
        "near_pct": 2.0,       # 종가가 평단 아래 이 % 안이면 '평단 부근' 으로 본다
        "vol_window": 20,      # 거래량 평균 기간
        "vol_mult": 1.2,       # 거래량 배율이 이 값 이상이면 거래량 확인
        "flow_days": 5,        # 외국인 순매수 금액 누적 기간
        "mfi_days": 14,
        "exit_pct": 0.0,       # 종가가 평단보다 이 % 넘게 아래면 손절
        "min_score": 0,        # 백테스트에서 확인 조건이 이 개수 이상인 매수 신호만 쓴다
        "cost_pct": 0.25,      # 백테스트 왕복 비용 % (세금 + 수수료, 가정값 - 2026-12-23)
    },
}


def _hold(x):
    """외국인 보유 비율 (%) 글자 → 숫자, 없으면 None."""
    try:
        return round(float(str(x).replace("%", "").replace(",", "")), 2)
    except (TypeError, ValueError):
        return None


def is_kr(code):
    """국내 종목 코드 (6 자리, 숫자로 시작) 인가 - 미국 종목은 AAPL.O 꼴."""
    c = str(code)
    return len(c) == 6 and c[0].isdigit()


# 규칙 값의 허용 범위 (2026-12-12 검토 P5: 기간 0 → 0 으로 나누기로 모든 분석 실패)
RULE_RANGE = {"flat_days": (1, 60), "near_pct": (0.0, 50.0), "vol_window": (1, 250), "vol_mult": (0.0, 20.0),
              "flow_days": (1, 250), "mfi_days": (1, 250), "exit_pct": (-50.0, 50.0), "min_score": (0, 10),
              "cost_pct": (0.0, 5.0)}


def clean_rule(rule):
    """규칙 값을 기본값의 형 (int · float) 으로 바꾸고 RULE_RANGE 안으로 묶는다. 바꿀 수 없는 값은 기본값."""
    R = dict(DEFAULT_SETTINGS["rule"])
    for k, v in (rule or {}).items():
        if k not in R:
            R[k] = v
            continue
        typ = type(DEFAULT_SETTINGS["rule"][k])
        try:
            x = typ(float(v)) if typ is int else typ(v)
        except Exception:
            continue
        if x != x:                      # NaN
            continue
        lo, hi = RULE_RANGE.get(k, (x, x))
        R[k] = min(max(x, lo), hi)
    return R


def read_json(path):
    """json 파일 읽기. 없거나 깨졌으면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def write_json(path, obj, indent=None, keep_bak=False):
    """json 을 .tmp 에 다 쓴 뒤 os.replace 로 바꾼다 (쓰는 중에 앱이 죽어도 원본이 깨지지 않음, 2026-12-12 검토 P4 · P7).
    keep_bak = 바꾸기 전 파일을 .bak 으로 남김 (설정 파일)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = "%s.%d.tmp" % (path, threading.get_ident())
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:     # 줄 끝 LF - Rust 판과 같은 바이트 (2026-12-13 두 판 비교)
        json.dump(obj, f, ensure_ascii=False, indent=indent)
    if keep_bak and os.path.exists(path) and read_json(path) is not None:
        try:
            import shutil
            shutil.copyfile(path, path + ".bak")
        except OSError:
            pass
    os.replace(tmp, path)


def load_settings():
    s = json.loads(json.dumps(DEFAULT_SETTINGS))
    if os.path.exists(CONFIG_PATH):
        u = read_json(CONFIG_PATH)
        if not isinstance(u, dict):     # 깨진 설정 → 마지막으로 잘 저장된 .bak (관심 종목이 사라지지 않게, 검토 P4)
            u = read_json(CONFIG_PATH + ".bak")
        for k, v in (u if isinstance(u, dict) else {}).items():
            if k == "rule":
                s["rule"].update(v if isinstance(v, dict) else {})
            else:
                s[k] = v
    return s


def save_settings(s):
    write_json(CONFIG_PATH, s, indent=1, keep_bak=True)


# ---------------------------------------------------------------- 자료 수집
def _get(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _num(s):
    s = str(s).replace(",", "").replace("+", "").strip()
    if s in ("", "-"):
        return 0
    return int(float(s))


def fetch_ohlcv(code, start, end):
    """일봉 [날짜, 시가, 고가, 저가, 종가, 거래량]."""
    url = ("https://api.finance.naver.com/siseJson.naver?symbol=%s&requestType=1"
           "&startTime=%s&endTime=%s&timeframe=day" % (code, start, end))
    txt = _get(url).strip().replace("'", '"')
    rows = json.loads(txt)
    out = {}
    for r in rows[1:]:
        d = str(r[0])
        out[d] = {"date": d, "open": int(r[1]), "high": int(r[2]), "low": int(r[3]),
                  "close": int(r[4]), "volume": int(r[5])}
    return out


PERIOD_YEARS = {"day": 3, "week": 10, "month": 20}   # 일봉 3 년 (일반 차트) · 주봉 10 년 (약 520 봉) · 월봉 20 년 (240 봉)


def fetch_period(code, unit="week", start=None, end=None):
    """일봉 · 주봉 · 월봉 [날짜, 시가, 고가, 저가, 종가, 거래량] (수정주가). 날짜 = 그 날 · 그 주 · 그 달의 마지막 거래일.
    네이버 siseJson timeframe=week · month. 일봉을 같은 주 · 달로 묶은 값과 같다 (tests/test_period.py)."""
    if unit not in PERIOD_YEARS:
        raise ValueError("unit 은 day · week · month: %s" % unit)
    end = end or kst()
    start = start or "%04d0101" % (int(end[:4]) - PERIOD_YEARS[unit])
    url = ("https://api.finance.naver.com/siseJson.naver?symbol=%s&requestType=1"
           "&startTime=%s&endTime=%s&timeframe=%s" % (code, start, end, unit))
    rows = json.loads(_get(url).strip().replace("'", '"'))
    return [{"date": str(r[0]), "open": int(r[1]), "high": int(r[2]), "low": int(r[3]), "close": int(r[4]),
             "volume": int(r[5])} for r in rows[1:]]


def period_key(date, unit):
    """일봉 날짜 (YYYYMMDD) → 묶을 열쇠: week = 그 주 월요일, month = YYYYMM."""
    if unit == "month":
        return date[:6]
    import datetime as _dt
    d = _dt.date(int(date[:4]), int(date[4:6]), int(date[6:8]))
    return (d - _dt.timedelta(days=d.weekday())).strftime("%Y%m%d")


def aggregate_rows(rows, unit):
    """일봉 목록을 주 · 달로 묶는다 (날짜 = 묶음의 마지막 거래일). 거래 정지일처럼 시가 · 고가 · 저가가 0 인 날은
    종가 · 거래량만 쓴다 (네이버 주 · 월봉과 같은 규칙)."""
    out, idx = [], {}
    for r in sorted(rows, key=lambda x: x["date"]):
        k = period_key(r["date"], unit)
        o, h, l = r["open"], r["high"], r["low"]
        if k not in idx:
            idx[k] = len(out)
            out.append({"date": r["date"], "open": o or r["close"], "high": h or r["close"], "low": l or r["close"],
                        "close": r["close"], "volume": r["volume"]})
            continue
        x = out[idx[k]]
        x["date"] = r["date"]
        if h:
            x["high"] = max(x["high"], h)
        if l:
            x["low"] = min(x["low"], l)
        x["close"] = r["close"]
        x["volume"] += r["volume"]
    return out


def period_rows(code, unit="week", use_cache_sec=600):
    """주봉 · 월봉을 받아 data\\<code>_<unit>.json 에 둔다 (최근에 받은 것이 있으면 그것)."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "%s_%s.json" % (code, unit))
    if use_cache_sec and os.path.exists(path) and time.time() - os.path.getmtime(path) < use_cache_sec:
        d = read_json(path)              # 깨진 캐시면 None → 새로 받음 (2026-12-12 검토 P7)
        if d is not None:
            return d
    try:
        rows = fetch_period(code, unit)
    except Exception:
        d = read_json(path)
        if d is not None:
            d["stale"] = True
            return d
        raise
    data = {"code": code, "unit": unit, "fetched": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": rows}
    write_json(path, data)
    return data


def fetch_investor(code, start):
    """투자자별 순매수 수량 (외국인 · 기관 · 개인), 최신부터 start 까지 거슬러 받는다."""
    out = {}
    cursor = ""
    for _ in range(80):
        url = "https://m.stock.naver.com/api/stock/%s/trend?pageSize=60" % code
        if cursor:
            url += "&bizdate=" + cursor
        rows = json.loads(_get(url))
        if not rows:
            break
        for r in rows:
            out[r["bizdate"]] = {
                "frgn": _num(r.get("foreignerPureBuyQuant")),
                "inst": _num(r.get("organPureBuyQuant")),
                "indiv": _num(r.get("individualPureBuyQuant")),
                "hold": str(r.get("foreignerHoldRatio", "")).replace("%", ""),
            }
        last = rows[-1]["bizdate"]
        if last <= start or last == cursor:
            break
        cursor = last
        time.sleep(0.15)
    return out


def fetch_rows(code, start, use_cache_sec=600):
    """종목 일별 자료를 받아 data\\<code>.json 에 둔다. 최근에 받은 것이 있으면 그것을 쓴다."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "%s_%s.json" % (code, start))
    if use_cache_sec and os.path.exists(path) and time.time() - os.path.getmtime(path) < use_cache_sec:
        d = read_json(path)              # 깨진 캐시면 None → 새로 받음 (2026-12-12 검토 P7)
        if d is not None:
            return d
    end = kst()
    try:
        px = fetch_ohlcv(code, start, end)
        inv = fetch_investor(code, start)
    except Exception:
        d = read_json(path)               # 접속 실패 - 이전에 받은 자료
        if d is not None:
            d["stale"] = True
            return d
        raise
    rows = []
    for d in sorted(px):
        if d < start:
            continue
        r = dict(px[d])
        i = inv.get(d)
        r["has_flow"] = i is not None
        r.update(i or {"frgn": 0, "inst": 0, "indiv": 0, "hold": ""})
        rows.append(r)
    data = {"code": code, "start": start, "fetched": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": rows}
    write_json(path, data)
    return data


# ---------------------------------------------------------------- 매수평단
def avg_cost_series(prices, nets):
    """누적 순매수 보유량 Q 와 가중평균 단가.

    순매수한 날: 평단 = (평단 x Q + 종가 x 순매수량) / (Q + 순매수량)
    순매도한 날: 평단 그대로, Q 만 줄어든다. Q 가 0 이하가 되면 0 으로 두고 다음 순매수에서 새로 시작한다.
    돌려주는 값: (평단 목록 - 아직 없으면 None, Q 목록)
    """
    avg, q = None, 0.0
    out_a, out_q = [], []
    for p, n in zip(prices, nets):
        if n > 0:
            if q <= 0 or avg is None:
                avg, q = float(p), float(n)
            else:
                avg = (avg * q + p * n) / (q + n)
                q += n
        elif n < 0:
            q = max(0.0, q + n)
        out_a.append(avg)
        out_q.append(q)
    return out_a, out_q


# ---------------------------------------------------------------- 거래량 · 자금 흐름
def sma(xs, n):
    out, s = [], 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def rolling_sum(xs, n):
    out, s = [], 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        out.append(s)
    return out


def obv(closes, vols):
    out, v = [], 0
    for i, c in enumerate(closes):
        if i and c > closes[i - 1]:
            v += vols[i]
        elif i and c < closes[i - 1]:
            v -= vols[i]
        out.append(v)
    return out


def mfi(highs, lows, closes, vols, n=14):
    """자금 흐름 지수 (Money Flow Index, 0 ~ 100)."""
    tp = [(h + l + c) / 3.0 for h, l, c in zip(highs, lows, closes)]
    pos, neg = [0.0], [0.0]
    for i in range(1, len(tp)):
        mf = tp[i] * vols[i]
        pos.append(mf if tp[i] > tp[i - 1] else 0.0)
        neg.append(mf if tp[i] < tp[i - 1] else 0.0)
    ps, ns = rolling_sum(pos, n), rolling_sum(neg, n)
    out = []
    for i in range(len(tp)):
        if i < n:
            out.append(None)
        elif ns[i] == 0:
            out.append(100.0)
        else:
            out.append(100.0 - 100.0 / (1.0 + ps[i] / ns[i]))
    return out


# ---------------------------------------------------------------- 분석
TREND_DAYS, CMF_DAYS = 60, 20      # 확인 조건 '60일선 위' · 'CMF 유입' 의 기간 (0.9.14)


def cmf(highs, lows, closes, vols, n=20):
    """차이킨 자금 흐름 (Chaikin Money Flow, -1 ~ 1): 종가가 하루 폭의 위쪽이면 +, 아래쪽이면 - 로 거래량을 n 일 합쳐 나눈 값."""
    mf = [(((c - l) - (h - c)) / float(h - l) * v if h > l else 0.0) for h, l, c, v in zip(highs, lows, closes, vols)]
    a, b = rolling_sum(mf, n), rolling_sum(vols, n)
    return [(a[i] / b[i] if i >= n - 1 and b[i] else None) for i in range(len(mf))]


def analyze(rows, rule=None):
    """일별 자료 -> 평단 · 지표 · 신호 · 백테스트."""
    R = clean_rule(rule)
    n = len(rows)
    C = [r["close"] for r in rows]
    H = [r["high"] for r in rows]
    L = [r["low"] for r in rows]
    V = [r["volume"] for r in rows]
    fa, fq = avg_cost_series(C, [r["frgn"] for r in rows])
    ia, iq = avg_cost_series(C, [r["inst"] for r in rows])
    pa, pq = avg_cost_series(C, [r["indiv"] for r in rows])
    tp = [(h + l + c) / 3.0 for h, l, c in zip(H, L, C)]
    value = [t * v for t, v in zip(tp, V)]                       # 거래대금 (추정, 원)
    vma = sma(V, R["vol_window"])
    vratio = [(v / m if m else None) for v, m in zip(V, vma)]
    f_amt = [r["frgn"] * r["close"] for r in rows]               # 외국인 순매수 금액 (추정)
    i_amt = [r["inst"] * r["close"] for r in rows]
    p_amt = [r["indiv"] * r["close"] for r in rows]
    f_flow = rolling_sum(f_amt, R["flow_days"])
    i_flow = rolling_sum(i_amt, R["flow_days"])
    f_cum = rolling_sum(f_amt, n + 1)
    i_cum = rolling_sum(i_amt, n + 1)
    p_cum = rolling_sum(p_amt, n + 1)
    ob = obv(C, V)
    mf = mfi(H, L, C, V, R["mfi_days"])
    ma_t = sma(C, TREND_DAYS)
    cm = cmf(H, L, C, V, CMF_DAYS)

    signals, chk = [], []
    flat = 0            # 외인평단이 오르지 않고 멈춰 있던 일수
    was_below = False   # 전날 종가가 외인평단 아래였는가
    for i in range(n):
        a = fa[i]
        prev = fa[i - 1] if i else None
        net = rows[i]["frgn"]
        restart = a is not None and net > 0 and (i == 0 or fq[i - 1] <= 0)   # 보유량 0 뒤 새로 시작
        rising = a is not None and prev is not None and a > prev + 1e-9 and not restart
        gap = (C[i] / a - 1.0) * 100.0 if a else None
        below = a is not None and C[i] < a * (1.0 - R["exit_pct"] / 100.0)
        # 확인 조건 (거래량 · 자금 흐름)
        chk = []
        if vratio[i] is not None and vratio[i] >= R["vol_mult"]:
            chk.append("거래량")
        if f_flow[i] > 0:
            chk.append("외인 자금 유입")
        if mf[i] is not None and i and mf[i - 1] is not None and mf[i] > mf[i - 1] and mf[i] < 80:
            chk.append("MFI 상승")
        if i and ob[i] > ob[i - 1]:
            chk.append("OBV 상승")
        if ma_t[i] is not None and C[i] > ma_t[i]:              # 여기부터 0.9.14 - 타점은 그대로, 확인 조건만 늘림
            chk.append("60일선 위")
        if f_flow[i] > 0 and i_flow[i] > 0:
            chk.append("외인·기관 동반")
        if cm[i] is not None and cm[i] > 0:
            chk.append("CMF 유입")
        sig = None
        if a is not None:
            if below and not was_below:
                sig = ("SELL", "종가가 외인평단 아래로 이탈")
            elif not below and rising and flat >= R["flat_days"]:
                sig = ("BUY", "외인평단 상승 시작 (순매수 재개)")
            elif not below and restart:
                sig = ("BUY", "외인 순매수 재개 (평단 새로 시작)")
            elif not below and was_below:
                sig = ("BUY", "종가가 외인평단을 상향 돌파")
        if sig:
            signals.append({"i": i, "date": rows[i]["date"], "type": sig[0], "why": sig[1],
                            "close": C[i], "avg": round(a), "gap": round(gap, 2),
                            "vratio": round(vratio[i], 2) if vratio[i] else None,
                            "flow": round(f_flow[i]), "mfi": round(mf[i], 1) if mf[i] is not None else None,
                            "checks": chk, "score": len(chk)})
        flat = 0 if rising else flat + 1
        was_below = below

    def rd(xs, k=0):
        return [None if x is None else round(x, k) for x in xs]

    series = {
        "date": [r["date"] for r in rows], "open": [r["open"] for r in rows], "high": H, "low": L,
        "close": C, "volume": V, "value": rd(value),
        "frgn": [r["frgn"] for r in rows], "inst": [r["inst"] for r in rows], "indiv": [r["indiv"] for r in rows],
        "has_flow": [r.get("has_flow", True) for r in rows],
        "f_avg": rd(fa), "i_avg": rd(ia), "p_avg": rd(pa), "f_q": rd(fq), "i_q": rd(iq), "p_q": rd(pq),
        "vma": rd(vma), "vratio": rd(vratio, 2), "f_amt": rd(f_amt), "f_flow": rd(f_flow),
        "f_cum": rd(f_cum), "i_cum": rd(i_cum), "p_cum": rd(p_cum), "obv": ob, "mfi": rd(mf, 1),
        "i_amt": rd(i_amt), "p_amt": rd(p_amt),
        "hold": [_hold(r.get("hold")) for r in rows],
    }
    return {"series": series, "signals": signals, "state": current_state(series, signals, R, chk),
            "backtest": backtest(series, signals, int(R.get("min_score", 0)), R["cost_pct"]), "rule": R}


def current_state(S, signals, R, checks=()):
    i = len(S["date"]) - 1
    if i < 0:
        return {}
    a = S["f_avg"][i]
    c = S["close"][i]
    gap = (c / a - 1.0) * 100.0 if a else None
    if a is None:
        zone, text = "none", "외인평단 없음 (기간 안에 외국인 순매수가 없음)"
    elif c < a * (1.0 - R.get("exit_pct", 0.0) / 100.0):     # 타점 (SELL) 과 같은 문턱 (2026-12-13 검토 P9)
        zone, text = "below", "종가가 외인평단 아래 - 규칙의 손절 조건 구간"
    else:
        rising = i > 0 and S["f_avg"][i - 1] is not None and a > S["f_avg"][i - 1]
        if rising:
            zone, text = "rising", "종가가 외인평단 위 · 평단 상승 중 - 규칙의 보유 조건 구간"
        else:
            zone, text = "above", "종가가 외인평단 위 · 평단 멈춤 - 평단이 다시 오르는지 관찰"
    return {"date": S["date"][i], "close": c, "f_avg": a, "i_avg": S["i_avg"][i], "p_avg": S["p_avg"][i],
            "gap": None if gap is None else round(gap, 2), "zone": zone, "text": text,
            "vratio": S["vratio"][i], "f_flow": S["f_flow"][i], "mfi": S["mfi"][i],
            "frgn": S["frgn"][i], "has_flow": S["has_flow"][i], "checks": list(checks),      # 마지막 날의 확인 조건 (조건검색, 0.9.15)
            "last_signal": signals[-1] if signals else None}


def backtest(S, signals, min_score=0, cost_pct=0.25):
    """타점 다음 거래일 시가에 사고판다 (외국인 순매수는 장 마감 뒤 확정되므로 당일 종가로는 살 수 없음, 0.9.14).
    왕복 비용 cost_pct % 는 팔 때 한 번에 뺀다 (보유 중 · 단순 보유도 지금 판 것으로 봄). 시가가 0 인 날 (거래 정지) 은 종가."""
    O, C, D, n = S["open"], S["close"], S["date"], len(S["close"])
    keep = 1.0 - cost_pct / 100.0
    trades, spans, pos, pending = [], [], None, None

    def close_trade(j, px, is_open):
        s, i0, px0 = pos
        g = px / px0 * keep
        trades.append({"in": D[i0], "in_px": px0, "out": D[j], "out_px": px, "ret": round((g - 1.0) * 100.0, 2),
                       "days": j - i0, "score": s["score"], "open": is_open})
        spans.append((i0, n if is_open else j, px0, g))

    for s in signals:
        j = s["i"] + 1
        if s["type"] == "BUY" and pos is None and s["score"] >= min_score:
            if j < n:
                pos = (s, j, O[j] or C[j])
            else:
                pending = {"type": "BUY", "date": s["date"]}     # 마지막 날 타점 - 다음 거래일 시가 예정
        elif s["type"] == "SELL" and pos is not None:
            if j < n:
                close_trade(j, O[j] or C[j], False)
                pos = None
            else:
                pending = {"type": "SELL", "date": s["date"]}
    if pos is not None:
        close_trade(n - 1, C[-1], True)
    # 최대 낙폭: 날마다 종가로 잰 자산이 그때까지의 최고에서 가장 많이 내려간 %
    eq, peak, mdd, k = 1.0, 1.0, 0.0, 0
    h_peak, h_mdd = 0.0, 0.0
    for i in range(n):
        if k < len(spans) and spans[k][1] == i:
            eq *= spans[k][3]
            k += 1
        m = eq * (C[i] / spans[k][2]) if k < len(spans) and spans[k][0] <= i else eq
        peak = max(peak, m)
        mdd = min(mdd, m / peak - 1.0)
        h_peak = max(h_peak, float(C[i]))
        h_mdd = min(h_mdd, C[i] / h_peak - 1.0 if h_peak else 0.0)
    rets = [t["ret"] for t in trades]
    wins = [r for r in rets if r > 0]
    total = 1.0
    for r in rets:
        total *= 1.0 + r / 100.0
    bh = (C[-1] / C[0] * keep - 1.0) * 100.0 if C else 0.0
    return {"trades": trades, "count": len(trades),
            "win_rate": round(100.0 * len(wins) / len(rets), 1) if rets else None,
            "avg_ret": round(sum(rets) / len(rets), 2) if rets else None,
            "worst": min(rets) if rets else None, "best": max(rets) if rets else None,
            "total": round((total - 1.0) * 100.0, 2), "buy_hold": round(bh, 2),
            "mdd": round(mdd * 100.0, 2), "hold_mdd": round(h_mdd * 100.0, 2), "cost_pct": cost_pct, "pending": pending}


def run(code, start=None, rule=None, cache_sec=600):
    s = load_settings()
    data = fetch_rows(code, start or s["start"], cache_sec)
    res = analyze(data["rows"], rule or s["rule"])
    res.update({"code": code, "fetched": data["fetched"], "stale": data.get("stale", False),
                "start": data["start"]})
    return res


if __name__ == "__main__":
    import sys
    r = run(sys.argv[1] if len(sys.argv) > 1 else "005930", cache_sec=0)
    S = r["series"]
    for i in range(max(0, len(S["date"]) - 10), len(S["date"])):
        print(S["date"][i], S["close"][i], S["frgn"][i], S["f_avg"][i], S["i_avg"][i], S["p_avg"][i],
              S["vratio"][i], S["mfi"][i])
    for g in r["signals"]:
        print(g["date"], g["type"], g["why"], g["close"], g["avg"], g["checks"])
    print(r["state"]["text"])
    print({k: v for k, v in r["backtest"].items() if k != "trades"})
