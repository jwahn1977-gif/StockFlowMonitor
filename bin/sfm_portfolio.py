# -*- coding: utf-8 -*-
"""StockFlowMonitor 계좌 평단 관리 (사용자가 넣은 매매 기록) · 차트 그림 (추세선 · 설명선 · 메모) 저장.

계좌 기록: config\\portfolio.json - 이 PC 에만 저장, 증권사와 연결하지 않는다.
평단 계산 (이동평균법):
  매수: 평단 = (평단 x 보유 수량 + 매수가 x 수량 + 수수료) / (보유 수량 + 수량)
  매도: 평단 그대로, 보유 수량 감소, 실현 손익 = (매도가 - 평단) x 수량 - 수수료 (세금 포함)
그림: config\\drawings\\<종목>_<일봉 | 분봉>.json
"""
import json
import math
import os
import re
import sys
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

import sfm_core as core

PF_PATH = os.path.join(core.ROOT, "config", "portfolio.json")
DRAW_DIR = os.path.join(core.ROOT, "config", "drawings")


def _f(x, d=0.0):
    try:
        return float(str(x).replace(",", ""))
    except Exception:
        return d


# ---------------------------------------------------------------- 증권사 수수료 표
def _fee_paths():
    yield os.path.join(core.ROOT, "library", "broker_fees.json")
    base = getattr(sys, "_MEIPASS", None)
    if base:
        yield os.path.join(base, "library", "broker_fees.json")


def fees_table():
    """library\\broker_fees.json: 증권사별 수수료율 (%, 공식 누리집 기준) · 증권거래세 · SEC 수수료."""
    for fp in _fee_paths():
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                return json.load(f)
    return {"checked": "", "tax": {"kospi": None, "kosdaq": None}, "sec_fee_per_million_usd": None, "brokers": []}


_EXCH = {}


def exchange_of(code):
    """국내 종목의 시장 (KOSPI / KOSDAQ / KONEX), 미국은 US."""
    if not core.is_kr(code):
        return "US"
    if code not in _EXCH:
        try:
            d = json.loads(core._get("https://m.stock.naver.com/api/stock/%s/basic" % code, 10))
            _EXCH[code] = {"KS": "KOSPI", "KQ": "KOSDAQ", "KN": "KONEX"}.get((d.get("stockExchangeType") or {}).get("code"), "KOSPI")
        except Exception:
            return "KOSPI"
    return _EXCH[code]


def fee_quote(acc_id, code, side, qty, price):
    """계좌의 수수료율로 수수료 · 세금 계산. 국내: 수수료 · 거래세 원 미만 버림, 미국: 수수료 (최소 수수료) + 매도 SEC 수수료 (센트 올림)."""
    d = load()
    acc = next((x for x in d["accounts"] if x["id"] == acc_id), None)
    qty, price = _f(qty), _f(price)
    amt = qty * price
    fx = fees_table()
    ex = exchange_of(str(code).upper())
    if not acc or amt <= 0:
        return {"fee": 0.0, "tax": 0.0, "exch": ex, "note": "계좌 · 수량 · 가격을 먼저 넣어 주세요"}
    sell = str(side).upper() == "SELL"
    if ex == "US":
        rate = _f(acc.get("us_rate"))
        fee = round(max(amt * rate / 100.0, _f(acc.get("us_min"))), 2) if rate else 0.0
        sec = _f(fx.get("sec_fee_per_million_usd"))
        tax = math.ceil(amt * sec / 1e6 * 100) / 100.0 if (sell and sec) else 0.0
        note = "수수료 %.4g%%%s%s" % (rate, " (최소 $%g)" % _f(acc.get("us_min")) if _f(acc.get("us_min")) else "",
                                     " · SEC 수수료 $%g / 100 만 달러" % sec if sell and sec else "")
    else:
        rate = _f(acc.get("kr_rate"))
        fee = float(math.floor(amt * rate / 100.0))
        tr = _f((fx.get("tax") or {}).get("kosdaq" if ex in ("KOSDAQ", "KONEX") else "kospi")) if sell else 0.0
        tax = float(math.floor(amt * tr / 100.0))
        note = "수수료 %.4g%%%s" % (rate, " · %s 거래세 %.4g%%" % (ex, tr) if sell else "")
    return {"fee": fee, "tax": tax, "exch": ex, "note": note}


# ---------------------------------------------------------------- 계좌 · 매매 기록
def load():
    d = {"accounts": [], "trades": []}
    if os.path.exists(PF_PATH):
        try:
            with open(PF_PATH, encoding="utf-8") as f:
                d.update(json.load(f))
        except Exception:
            pass
    if not d["accounts"]:
        d["accounts"] = [{"id": "main", "name": "기본 계좌", "broker": "", "kr_rate": 0.0, "us_rate": 0.0, "us_min": 0.0, "memo": ""}]
    ids = {x["id"] for x in d["accounts"]}
    for t in d["trades"]:
        if t.get("account") not in ids:
            t["account"] = d["accounts"][0]["id"]
    return d


def _save(d):
    os.makedirs(os.path.dirname(PF_PATH), exist_ok=True)
    tmp = PF_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PF_PATH)


def account_save(a):
    """계좌 추가 · 고치기 (id 가 있으면 고침). 수수료율은 % 단위."""
    d = load()
    name = str(a.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("계좌 이름을 넣어 주세요")
    acc = {"id": a.get("id") or uuid.uuid4().hex[:8], "name": name, "broker": str(a.get("broker") or "").strip()[:30],
           "kr_rate": max(0.0, _f(a.get("kr_rate"))), "us_rate": max(0.0, _f(a.get("us_rate"))),
           "us_min": max(0.0, _f(a.get("us_min"))), "memo": str(a.get("memo") or "").strip()[:200]}
    if any(x["name"] == name and x["id"] != acc["id"] for x in d["accounts"]):
        raise ValueError("같은 이름의 계좌가 있습니다")
    if any(x["id"] == acc["id"] for x in d["accounts"]):
        d["accounts"] = [acc if x["id"] == acc["id"] else x for x in d["accounts"]]
    else:
        used = {t["account"] for t in d["trades"]}
        d["accounts"] = [x for x in d["accounts"] if not (x["id"] == "main" and not x.get("broker") and "main" not in used)]
        d["accounts"].append(acc)
    _save(d)
    return acc


def account_del(acc_id):
    d = load()
    n = sum(1 for t in d["trades"] if t["account"] == acc_id)
    if n:
        raise ValueError("이 계좌에 매매 기록 %d 건이 있습니다. 기록을 먼저 지워 주세요" % n)
    if len(d["accounts"]) <= 1:
        raise ValueError("계좌는 하나 이상 있어야 합니다")
    d["accounts"] = [x for x in d["accounts"] if x["id"] != acc_id]
    _save(d)
    return True


def _clean(t, accounts):
    side = "SELL" if str(t.get("side", "BUY")).upper() == "SELL" else "BUY"
    code = str(t.get("code", "")).strip().upper()
    if not code:
        raise ValueError("종목을 먼저 찾아 골라 주세요")
    market = "KR" if core.is_kr(code) else "US"
    date = re.sub(r"[^0-9]", "", str(t.get("date", "")))[:8] or time.strftime("%Y%m%d")
    if len(date) != 8:
        raise ValueError("날짜는 YYYY-MM-DD 꼴로 넣어 주세요")
    qty, price = _f(t.get("qty")), _f(t.get("price"))
    if qty <= 0 or price <= 0:
        raise ValueError("수량과 가격은 0 보다 커야 합니다")
    acc = t.get("account") or accounts[0]["id"]
    if acc not in {x["id"] for x in accounts}:
        raise ValueError("계좌를 골라 주세요")
    return {"id": t.get("id") or uuid.uuid4().hex[:10], "account": acc, "code": code, "name": str(t.get("name") or code).strip(),
            "market": market, "date": date, "side": side, "qty": qty, "price": price,
            "fee": max(0.0, _f(t.get("fee"))), "tax": max(0.0, _f(t.get("tax"))), "memo": str(t.get("memo") or "").strip()[:200]}


def add(t):
    d = load()
    t = _clean(t, d["accounts"])
    d["trades"] = [x for x in d["trades"] if x["id"] != t["id"]] + [t]
    _save(d)
    return t


def remove(tid):
    d = load()
    n = len(d["trades"])
    d["trades"] = [x for x in d["trades"] if x["id"] != tid]
    _save(d)
    return n - len(d["trades"])


def _cost(t):
    return t.get("fee", 0.0) + t.get("tax", 0.0)


def positions(trades):
    """종목별 보유 수량 · 평단 · 실현 손익 (날짜 · 매수 먼저 순)."""
    out = {}
    for t in sorted(trades, key=lambda x: (x["date"], x["side"] != "BUY")):
        p = out.setdefault(t["code"], {"code": t["code"], "name": t["name"], "market": t["market"],
                                       "qty": 0.0, "avg": 0.0, "realized": 0.0, "bought": 0.0, "n": 0, "first": t["date"]})
        p["name"] = t["name"] or p["name"]
        p["n"] += 1
        if t["side"] == "BUY":
            q = p["qty"] + t["qty"]
            p["avg"] = (p["avg"] * p["qty"] + t["price"] * t["qty"] + _cost(t)) / q
            p["qty"] = q
            p["bought"] += t["price"] * t["qty"] + _cost(t)
        else:
            sq = min(t["qty"], p["qty"])
            p["realized"] += (t["price"] - p["avg"]) * sq - _cost(t)
            p["qty"] -= sq
            if p["qty"] <= 1e-9:
                p["qty"], p["avg"] = 0.0, 0.0
    return list(out.values())


def _quotes(codes):
    px, err = {}, ""
    kr = [c for c in codes if core.is_kr(c)]
    us = [c for c in codes if not core.is_kr(c)]
    try:
        if kr:
            import sfm_live
            px.update({q["code"]: q for q in sfm_live.quotes(kr)})
    except Exception as e:
        err = "국내 시세: %s" % e
    try:
        if us:
            import sfm_us
            px.update({q["code"]: q for q in sfm_us.us_quotes(us)})
    except Exception as e:
        err = (err + " · " if err else "") + "미국 시세: %s" % e
    return px, err


def _totals(pos, px):
    tot = {"KR": {"cost": 0.0, "eval": 0.0, "realized": 0.0}, "US": {"cost": 0.0, "eval": 0.0, "realized": 0.0}}
    for p in pos:
        q = px.get(p["code"]) or {}
        p["price"] = q.get("price")
        p["pct_day"] = q.get("pct")
        if p["qty"] > 0 and p["price"]:
            p["cost"] = p["avg"] * p["qty"]
            p["eval"] = p["price"] * p["qty"]
            p["pl"] = p["eval"] - p["cost"]
            p["pl_pct"] = (p["price"] / p["avg"] - 1) * 100 if p["avg"] else None
            tot[p["market"]]["cost"] += p["cost"]
            tot[p["market"]]["eval"] += p["eval"]
        tot[p["market"]]["realized"] += p["realized"]
    for m in tot.values():
        m["pl"] = m["eval"] - m["cost"]
        m["pl_pct"] = (m["eval"] / m["cost"] - 1) * 100 if m["cost"] else None
    return tot


def summary(acc_id=None):
    """보유 종목 현재가 · 평가 손익 (국내 = 원, 미국 = 달러 따로). acc_id 가 없으면 모든 계좌 합계 + 계좌별 합계."""
    d = load()
    trades = [t for t in d["trades"] if not acc_id or t["account"] == acc_id]
    pos = positions(trades)
    per_pos = [(a["id"], [t for t in d["trades"] if t["account"] == a["id"]]) for a in d["accounts"]]
    per_pos = [(i, at, positions(at)) for i, at in per_pos]
    # 시세는 모든 계좌의 보유 종목으로 받는다 (2026-12-12 검토 P2: 한 계좌를 고르면 다른 계좌 평가액이 0 이 되던 것)
    codes = {p["code"] for p in pos if p["qty"] > 0}
    for _, _, ap in per_pos:
        codes.update(p["code"] for p in ap if p["qty"] > 0)
    px, err = _quotes(sorted(codes))
    tot = _totals(pos, px)
    per = [{"id": i, "n": len(at), "total": _totals(ap, px)} for i, at, ap in per_pos]
    return {"accounts": d["accounts"], "per_account": per, "account": acc_id or "", "positions": pos,
            "trades": sorted(trades, key=lambda x: (x["date"], x["id"]), reverse=True), "total": tot,
            "time": time.strftime("%H:%M:%S"), "error": err, "path": PF_PATH, "fees": fees_table()}


# ---------------------------------------------------------------- 날짜별 가격 · 손익 이력
def _ymd(ts):
    return time.strftime("%Y%m%d", time.localtime(ts))


def _ts(ymd):
    return time.mktime(time.strptime(ymd, "%Y%m%d"))


def closes(code, start, end=None):
    """일별 종가 {YYYYMMDD: 종가} (국내 = 원, 미국 = 달러)."""
    end = end or _ymd(time.time())
    if core.is_kr(code):
        return {k: float(v["close"]) for k, v in core.fetch_ohlcv(code, start, end).items()}
    import sfm_us
    rows = json.loads(core._get(sfm_us.US_DAY % (urllib.parse.quote(code), start, end), 15))
    return {str(r["localDate"]): float(r["closePrice"]) for r in rows if r.get("closePrice")}


def price_at(code, date=None):
    """매매 기록 기본 가격: 오늘이면 현재가, 지난 날이면 그날 (휴장이면 그 전 거래일) 종가."""
    code = str(code).upper()
    date = re.sub(r"[^0-9]", "", str(date or ""))[:8] or _ymd(time.time())
    if date >= _ymd(time.time()):
        px, err = _quotes([code])
        q = px.get(code) or {}
        if q.get("price"):
            return {"price": q["price"], "date": date, "kind": "현재가"}
    c = closes(code, _ymd(_ts(date) - 12 * 86400), date)
    ks = sorted(k for k in c if k <= date)
    if not ks:
        raise ValueError("%s 의 %s 가격을 찾지 못했습니다" % (code, date))
    return {"price": c[ks[-1]], "date": ks[-1], "kind": "종가"}


def history(acc_id=None):
    """매매 기록과 일별 종가로 날마다 다시 계산한 손익 이력 (시장별).
    pl = 평가 금액 - 보유 원가 + 누적 실현 손익 (수수료 · 세금 반영) = 처음부터 그날까지의 총 손익."""
    d = load()
    trades = sorted([t for t in d["trades"] if not acc_id or t["account"] == acc_id],
                    key=lambda x: (x["date"], x["side"] != "BUY"))
    out = {}
    for mk in ("KR", "US"):
        tr = [t for t in trades if t["market"] == mk]
        if not tr:
            continue
        start = tr[0]["date"]
        codes = sorted({t["code"] for t in tr})
        with ThreadPoolExecutor(max_workers=6) as ex:
            px = dict(zip(codes, ex.map(lambda c: closes(c, start), codes)))
        days = sorted({k for v in px.values() for k in v if k >= start})
        last, pos, k, rows = {}, {}, 0, []
        realized = 0.0
        for day in days:
            while k < len(tr) and tr[k]["date"] <= day:
                t = tr[k]
                k += 1
                p = pos.setdefault(t["code"], [0.0, 0.0])
                if t["side"] == "BUY":
                    q = p[0] + t["qty"]
                    p[1] = (p[1] * p[0] + t["price"] * t["qty"] + _cost(t)) / q
                    p[0] = q
                else:
                    sq = min(t["qty"], p[0])
                    realized += (t["price"] - p[1]) * sq - _cost(t)
                    p[0] -= sq
                    if p[0] <= 1e-9:
                        p[0], p[1] = 0.0, 0.0
            for c in codes:
                if day in px[c]:
                    last[c] = px[c][day]
            ev = sum(q * last.get(c, a) for c, (q, a) in pos.items())
            cost = sum(q * a for q, a in pos.values())
            rows.append({"d": day, "eval": round(ev, 2), "cost": round(cost, 2), "realized": round(realized, 2),
                         "pl": round(ev - cost + realized, 2)})
        out[mk] = rows
    return out


def accounts():
    """계좌 목록만 (시세를 받지 않음 - 주문 계산 칸의 계좌 고르기)."""
    return load()["accounts"]


def order_preview(acc_id, code, side, qty, price):
    """주문 계산 칸 [미리계산]: 금액 · 수수료 · 세금 · 결제 금액과 이 계좌의 보유 수량 · 평단 (전 → 뒤), 매도 실현 손익 (추정).
    계산만 한다 - 주문을 내지 않는다 (실제 주문은 증권사 앱에서)."""
    d = load()
    if acc_id not in {x["id"] for x in d["accounts"]}:
        acc_id = d["accounts"][0]["id"] if d["accounts"] else None   # 계좌가 없으면 수수료 · 세금 0 (금액만)
    code = str(code).strip().upper()
    sell = str(side).upper() == "SELL"
    qty, price = _f(qty), _f(price)
    fq = fee_quote(acc_id, code, "SELL" if sell else "BUY", qty, price)
    amt = qty * price
    pos = next(iter(positions([t for t in d["trades"] if t["account"] == acc_id and t["code"] == code])), None)
    h0, a0 = (pos["qty"], pos["avg"]) if pos else (0.0, 0.0)
    cost = fq["fee"] + fq["tax"]
    realized = None
    if sell:
        sq = min(qty, h0)
        h1 = h0 - sq
        a1 = a0 if h1 > 1e-9 else 0.0
        if sq > 0:
            realized = (price - a0) * sq - cost
        net = amt - cost
    else:
        h1 = h0 + qty
        a1 = (a0 * h0 + amt + cost) / h1 if h1 > 0 else 0.0
        net = amt + cost
    return {"account": acc_id, "code": code, "side": "SELL" if sell else "BUY", "qty": qty, "price": price,
            "amount": amt, "fee": fq["fee"], "tax": fq["tax"], "net": net, "exch": fq["exch"],
            "note": fq["note"] if acc_id else "계좌가 없어 수수료 · 세금 없이 계산 (포트폴리오에서 계좌를 만들면 함께 계산)",
            "hold_before": h0, "avg_before": a0 or None, "hold_after": h1, "avg_after": a1 or None,
            "realized": realized, "over": bool(sell and qty > h0 + 1e-9)}


def trades_of(code):
    code = str(code).upper()
    return sorted([t for t in load()["trades"] if t["code"] == code], key=lambda x: (x["date"], x["side"] != "BUY"))


# ---------------------------------------------------------------- 차트 그림
def _dpath(key):
    return os.path.join(DRAW_DIR, re.sub(r"[^0-9A-Za-z_.-]", "_", str(key)) + ".json")


def drawings_get(key):
    p = _dpath(key)
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def drawings_set(key, items):
    os.makedirs(DRAW_DIR, exist_ok=True)
    p = _dpath(key)
    items = list(items or [])[:500]
    if not items and os.path.exists(p):
        os.remove(p)
        return 0
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)
    return len(items)


if __name__ == "__main__":
    tr = [{"id": "a", "code": "005930", "name": "삼성전자", "market": "KR", "date": "20260601", "side": "BUY", "qty": 10, "price": 200000, "fee": 0, "tax": 0, "memo": ""},
          {"id": "b", "code": "005930", "name": "삼성전자", "market": "KR", "date": "20260701", "side": "BUY", "qty": 10, "price": 180000, "fee": 0, "memo": ""},
          {"id": "c", "code": "005930", "name": "삼성전자", "market": "KR", "date": "20260801", "side": "SELL", "qty": 5, "price": 210000, "fee": 1000, "memo": ""}]
    p = positions(tr)[0]
    print(p)
    assert abs(p["avg"] - 190000) < 1e-6 and p["qty"] == 15 and abs(p["realized"] - (20000 * 5 - 1000)) < 1e-6
    print("ok")
