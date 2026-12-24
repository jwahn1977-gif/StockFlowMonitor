# -*- coding: utf-8 -*-
"""알림 · 예약 매매 (조건 주문표) 감시 엔진 — PC 판과 안드로이드 앱이 같이 쓴다.

규칙 (config/alerts.json 의 rules):
  kind  price_ge 가격 이상 · price_le 가격 이하 · chg_ge 등락률 이상 (%) · chg_le 등락률 이하 (%)
        vol_ge 거래량 배율 이상 (당일 누적 ÷ 20 일 평균) · favg_up 외인평단 위로 돌파 · favg_dn 외인평단 아래로 이탈
        sig_buy 새 매수 타점 · sig_sell 새 손절 타점 (0.9.15): strat = favg · ichi · boll · ma, code = ALL 이면 관심 종목 전체.
        하루 자료가 확정된 뒤 (평일 08:00 ~ 22:00, 30 분마다) 확인하고, 종목마다 같은 날 타점은 한 번만 알린다 (seen)
  order 예약 매매일 때 {side: buy|sell, qty, price} — 조건이 맞으면 '주문할 때' 라고 알리기만 한다 (실제 주문은 하지 않음)
  repeat once (한 번 알리고 끔) · daily (하루 한 번)
감시: 장중 (평일 09:00 ~ 15:30, 한국 시각) 30 초마다 네이버 금융 실시간 시세로 확인. 알린 것은 events 에 남는다.
알림 보내기는 NOTIFY(title, body) — PC 판 = Windows 알림, 안드로이드 = 휴대폰 알림 (sfm_app · sfm_android 가 끼움).
"""
import datetime
import json
import os
import threading
import time
import urllib.request
import uuid

import sfm_core as core

RT = "https://polling.finance.naver.com/api/realtime/domestic/stock/%s"
KINDS = {"price_ge": "가격 이상", "price_le": "가격 이하", "chg_ge": "등락률 이상 (%)", "chg_le": "등락률 이하 (%)",
         "vol_ge": "거래량 배율 이상 (20 일 평균 대비)", "favg_up": "외인평단 위로 돌파", "favg_dn": "외인평단 아래로 이탈",
         "sig_buy": "새 ▲ 매수 타점 (하루 자료 확정 뒤)", "sig_sell": "새 ▼ 손절 타점 (하루 자료 확정 뒤)"}
SIG = ("sig_buy", "sig_sell")
SIG_EVERY = 1800                    # 타점 확인 간격 (초)
NOTIFY = None                       # 함수 (title, body) — 바깥에서 끼움
INTERVAL = 30
_lock = threading.RLock()
_thread = None
_sig_at = 0.0
_state = {"last_check": "", "market": "", "error": "", "next": "", "sig_check": ""}
_KST = datetime.timezone(datetime.timedelta(hours=9))


def _path():
    return os.path.join(core.ROOT, "config", "alerts.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("rules", [])
    d.setdefault("events", [])
    d.setdefault("enabled", True)
    return d


def save(d):
    os.makedirs(os.path.dirname(_path()), exist_ok=True)
    d["events"] = d.get("events", [])[-300:]
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path())


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("%", "").strip())
    except Exception:
        return None


def rule_save(r):
    """새 규칙 (id 없음) 또는 고침. 반환: 저장된 규칙"""
    code = "".join(ch for ch in str(r.get("code", "")).upper() if ch.isalnum())[:6]
    kind = r.get("kind")
    if not core.is_kr(code) and not (code == "ALL" and kind in SIG):
        raise ValueError("국내 6 자리 종목 코드만 감시할 수 있습니다 (예: 005930).")
    if kind not in KINDS:
        raise ValueError("알림 조건을 골라 주세요.")
    val = _num(r.get("value"))
    if kind in ("favg_up", "favg_dn") + SIG:
        val = None                                  # 외인평단 돌파 · 이탈은 값이 필요 없음
    elif val is None:
        raise ValueError("조건 값을 숫자로 넣어 주세요.")
    order = None
    strat = None
    if kind in SIG:
        import sfm_screen
        strat = r.get("strat") if r.get("strat") in dict(sfm_screen.STRATS) else "favg"
    if r.get("order") and kind not in SIG:
        o = r["order"]
        side = o.get("side") if o.get("side") in ("buy", "sell") else None
        qty = _num(o.get("qty"))
        if not side or not qty or qty <= 0:
            raise ValueError("예약 매매는 매수 / 매도와 수량을 넣어 주세요.")
        order = {"side": side, "qty": int(qty), "price": _num(o.get("price")) or None}
    with _lock:
        d = load()
        old = next((x for x in d["rules"] if x["id"] == r.get("id")), None)
        new = {"id": r.get("id") or uuid.uuid4().hex[:10], "code": code, "name": str(r.get("name") or code)[:40],
               "kind": kind, "value": val, "order": order, "repeat": "daily" if r.get("repeat") == "daily" else "once",
               "enabled": bool(r.get("enabled", True)), "memo": str(r.get("memo") or "")[:100],
               "created": (old or {}).get("created") or time.strftime("%Y-%m-%d %H:%M"),
               "fired": (old or {}).get("fired") if old and old.get("kind") == kind and old.get("value") == val else None,
               "side": (old or {}).get("side") if old and old.get("kind") == kind else None,   # 같은 종류면 평단 위 · 아래 기억 유지 (2026-12-13 검토 P11)
               "strat": strat, "seen": (old or {}).get("seen") or {} if old and old.get("kind") == kind and old.get("strat") == strat else {}}
        if old:
            d["rules"][d["rules"].index(old)] = new
        else:
            d["rules"].append(new)
        save(d)
    return new


def rule_del(rid):
    with _lock:
        d = load()
        d["rules"] = [x for x in d["rules"] if x["id"] != rid]
        save(d)
    return True


def rule_toggle(rid, on):
    with _lock:
        d = load()
        for x in d["rules"]:
            if x["id"] == rid:
                x["enabled"] = bool(on)
                if on:
                    x["fired"] = None
        save(d)
    return True


def set_enabled(on):
    with _lock:
        d = load()
        d["enabled"] = bool(on)
        save(d)
    return True


def quotes(codes):
    """실시간 시세 {code: {price, ratio, vol, market}} (한 번에 여러 종목)"""
    out = {}
    codes = sorted(set(codes))
    for i in range(0, len(codes), 40):
        req = urllib.request.Request(RT % ",".join(codes[i:i + 40]), headers=core.UA)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        for x in data.get("datas") or []:
            out[x.get("itemCode")] = {"price": _num(x.get("closePrice")), "ratio": _num(x.get("fluctuationsRatio")),
                                      "vol": _num(x.get("accumulatedTradingVolume")), "market": x.get("marketStatus", ""),
                                      "name": x.get("stockName", "")}
    return out


def _daily(code):
    """외인평단 · 20 일 평균 거래량 (일봉 분석 결과, 10 분 캐시)"""
    try:
        S = core.run(code, cache_sec=600)["series"]
        fa = [v for v in S.get("f_avg") or [] if v is not None]
        vm = [v for v in S.get("vma") or [] if v is not None]
        return (fa[-1] if fa else None), (vm[-1] if vm else None)
    except Exception:
        return None, None


def market_open(now=None):
    n = now or datetime.datetime.now(_KST)
    return n.weekday() < 5 and (9, 0) <= (n.hour, n.minute) <= (15, 30)


def _text(r, q):
    nm = r.get("name") or r["code"]
    px = "{:,.0f}".format(q["price"]) if q.get("price") is not None else "-"
    cond = KINDS[r["kind"]] + ("" if r["value"] is None else " %s" % ("{:,.2f}".format(r["value"]).rstrip("0").rstrip(".")))
    if r.get("order"):
        o = r["order"]
        title = "예약 %s 조건 도달: %s" % ("매수" if o["side"] == "buy" else "매도", nm)
        body = "현재가 %s · 조건 %s → %d주 %s%s. 증권사 앱에서 직접 주문하세요." % (
            px, cond, o["qty"], "매수" if o["side"] == "buy" else "매도",
            (" (희망가 {:,.0f})".format(o["price"]) if o.get("price") else ""))
    else:
        title = "알림: %s" % nm
        body = "현재가 %s (%+.2f%%) · %s" % (px, q.get("ratio") or 0, cond)
    if r.get("memo"):
        body += " · " + r["memo"]
    return title, body


def _sig_check(r):
    """타점 규칙 하나 확인 → 이번에 울릴 알림 목록 (r["seen"] 을 고침)"""
    import sfm_screen
    if r["code"] == "ALL":
        todo = [(x["code"], x["name"]) for x in core.load_settings()["stocks"] if core.is_kr(x["code"])]
    else:
        todo = [(r["code"], r.get("name") or r["code"])]
    want, out, seen = "BUY" if r["kind"] == "sig_buy" else "SELL", [], dict(r.get("seen") or {})
    for code, name in todo:
        try:
            s = sfm_screen.last_signal(code, r.get("strat") or "favg")
        except Exception:
            continue                                     # 못 받은 종목은 다음 번에 다시
        if not s or s["type"] != want or seen.get(code) == s["date"]:
            continue
        seen[code] = s["date"]
        body = "%s/%s 종가 %s · %s" % (s["date"][4:6], s["date"][6:], "{:,.0f}".format(s["close"]), s["why"])
        if s.get("score"):
            body += " · 확인 조건 %d 개" % s["score"]
        if r.get("memo"):
            body += " · " + r["memo"]
        out.append({"time": core.kst("%Y-%m-%d %H:%M:%S"), "id": r["id"], "code": code, "order": False, "body": body,
                    "title": "%s 타점: %s (%s)" % ("▲ 매수" if want == "BUY" else "▼ 손절", name, dict(sfm_screen.STRATS)[r.get("strat") or "favg"])})
    r["seen"] = seen
    if out:
        r["fired"] = out[-1]["time"]
    return out


def sig_due(n):
    """타점을 확인할 때인가 (평일 08:00 ~ 22:00, 30 분마다)"""
    return n.weekday() < 5 and 8 <= n.hour < 22 and time.time() - _sig_at >= SIG_EVERY


def check(force=False, part="all"):
    """한 번 확인. part = px (시세 조건) · sig (타점) · all. 반환: 이번에 울린 알림 목록"""
    with _lock:
        d = load()
        rules = [r for r in d["rules"] if r.get("enabled") and part in ("all", "sig" if r["kind"] in SIG else "px")]
    if not rules or (not d.get("enabled") and not force):
        return []
    px = [r["code"] for r in rules if r["kind"] not in SIG]
    q = quotes(px) if px else {}
    today = core.kst("%Y-%m-%d")
    fired = []
    daily = {}
    for r in rules:
        if r["kind"] in SIG:
            if not (r.get("fired") and r["repeat"] == "once"):
                fired += _sig_check(r)
            continue
        x = q.get(r["code"])
        if not x or x.get("price") is None:
            continue
        if not force and x.get("market") not in ("", "OPEN"):   # 휴장일 · 장 밖 시세는 울리지 않음 (2026-12-13 검토 R13 과 같음)
            continue
        if r.get("fired") and (r["repeat"] == "once" or r["fired"][:10] == today):
            continue
        k, v, hit = r["kind"], r.get("value"), False
        if k == "price_ge":
            hit = x["price"] >= v
        elif k == "price_le":
            hit = x["price"] <= v
        elif k in ("chg_ge", "chg_le"):                  # 등락률 값이 없으면 건너뜀 (0 으로 보지 않음, 2026-12-13 검토 P10)
            if x.get("ratio") is None:
                continue
            hit = x["ratio"] >= v if k == "chg_ge" else x["ratio"] <= v
        else:
            if r["code"] not in daily:
                daily[r["code"]] = _daily(r["code"])
            fa, vma = daily[r["code"]]
            if k == "vol_ge":
                hit = bool(vma) and (x["vol"] or 0) / vma >= v
            elif fa:
                side = "up" if x["price"] >= fa else "dn"
                prev = r.get("side")
                r["side"] = side
                hit = prev is not None and prev != side and side == ("up" if k == "favg_up" else "dn")
        if hit:
            title, body = _text(r, x)
            ev = {"time": core.kst("%Y-%m-%d %H:%M:%S"), "id": r["id"], "code": r["code"], "title": title, "body": body,
                  "order": bool(r.get("order"))}
            fired.append(ev)
            r["fired"] = ev["time"]
    with _lock:                                          # 상태 (fired · side) 만 되써 넣기 (그 사이 고친 규칙은 살림)
        d = load()
        cur = {r["id"]: r for r in rules}
        for r in d["rules"]:
            if r["id"] in cur:
                r["fired"], r["side"] = cur[r["id"]].get("fired"), cur[r["id"]].get("side")
                if r["kind"] in SIG:
                    r["seen"] = cur[r["id"]].get("seen") or {}
                if r["fired"] and r["repeat"] == "once" and any(e["id"] == r["id"] for e in fired):
                    r["enabled"] = False
        d["events"].extend(fired)
        save(d)
    for ev in fired:
        if NOTIFY:
            try:
                NOTIFY(ev["title"], ev["body"])
            except Exception:
                pass
    return fired


def watch_plan(now, px, sig):
    """휴대폰 감시 서비스 시간표 → (지금부터 CPU 를 깨워 둘 초, 다음에 깨울 때까지 초, 0 = 깨울 일 없음). Rust 판 alert::watch_plan 과 같음.
    시세 조건 (px): 장중 (08:55 ~ 15:31) 내내 깨워 둠. 타점 (sig): 평일 08 ~ 22 시 30 분마다 4 분.
    잠든 휴대폰은 알람을 늦게 (많게는 75 %, 1 시간) 울리므로 다음 시작 시각까지 남은 시간의 4/7 씩 나눠 다가간다."""
    day, wd, t = 86400, now.weekday(), now.hour * 3600 + now.minute * 60 + now.second
    op, close, s0, s1 = 8 * 3600 + 55 * 60, 15 * 3600 + 31 * 60, 8 * 3600, 22 * 3600
    hold, nxt = 0, []

    def near(at):                                        # 다음 평일의 그 시각까지 (오늘 아직 안 지났으면 오늘)
        d = next(k * day + at - t for k in range(8) if (wd + k) % 7 < 5 and k * day + at > t)
        return d if d <= 600 else max(d * 4 // 7, d - 3600)
    if px:
        if wd < 5 and op <= t < close:
            hold = close - t
        nxt.append(near(op))
    if sig:
        if wd < 5 and s0 <= t < s1:
            hold = max(hold, 240)
            nxt.append(SIG_EVERY)
        else:
            nxt.append(near(s0))
    return hold, max(min(nxt), 60) if nxt else 0


def watch_plan_now():
    with _lock:
        d = load()
    on = [r["kind"] in SIG for r in d["rules"] if r.get("enabled")] if d.get("enabled") else []
    return watch_plan(datetime.datetime.now(_KST), False in on, True in on)


def status():
    d = load()
    return {"rules": d["rules"], "events": d["events"][-100:][::-1], "enabled": d.get("enabled", True), "kinds": KINDS,
            "state": dict(_state), "open": market_open(), "interval": INTERVAL}


def _loop():
    global _sig_at
    while True:
        n = datetime.datetime.now(_KST)
        try:
            if sig_due(n):
                _sig_at = time.time()
                check(part="sig")
                _state["sig_check"] = n.strftime("%m-%d %H:%M")
            if market_open(n):
                check(part="px")
                _state.update(last_check=n.strftime("%H:%M:%S"), market="open", error="")
            else:
                _state.update(market="closed")
        except Exception as e:
            _state["error"] = "%s: %s" % (type(e).__name__, e)
        time.sleep(INTERVAL)


def start():
    """감시 스레드 시작 (한 번만)"""
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=_loop, name="sfm_alert", daemon=True)
        _thread.start()
    return True
