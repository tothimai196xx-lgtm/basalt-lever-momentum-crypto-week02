#!/usr/bin/env python3
"""Basalt Lever Momentum — concentrated two-coin perp momentum for one week.

Tournament shape, not a diversified basket: rank a volatile coin universe by
volatility-adjusted momentum (2h/6h/24h), hold only the top two perpetual
sleeves (long the strongest, short only a clearly collapsing name), and size
gross exposure on a ratchet ladder. Winning days press gross from a 60%
probe to 110/150/185% of equity; a cumulative profit lock then shrinks the
cap (110% past +8%, 60% past +11%, flat past +14% until it gives back to
+11.5%), a -3.2% UTC day stop flattens for the rest of the day, and a
3.2-point giveback from a +4.5% peak locks the day. Every order is tagged
mf1.<commit8>.<n>. Flat before the 2027-01-04T21:54Z deadline.

Prices: Kraken public OHLC (no key). Venue: predicted.gg paper perps
(<BASE>-PERP.HYPERLIQUID, asset_class crypto). Stdlib only.
"""
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_URL = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
API_KEY = os.environ.get("PREDICTED_API_KEY", "")
COMMIT8 = os.environ.get("COMMIT8", "00000000")
STATE_PATH = os.environ.get("STATE_PATH", "crypto-week02-state.json")
POLL_SEC = int(os.environ.get("POLL_SEC", "360"))
START_EQUITY = 100000.0
RACE_END = datetime(2027, 1, 4, 21, 54, tzinfo=timezone.utc)
FLAT_BY = datetime(2027, 1, 4, 21, 25, tzinfo=timezone.utc)
NO_NEW_AFTER = datetime(2027, 1, 4, 20, 30, tzinfo=timezone.utc)
# Only these bases have a tradable Hyperliquid perp on predicted.gg
# (verified against GET /v1/instruments/<BASE>-PERP.HYPERLIQUID).
UNIVERSE = ["BTC", "ETH", "SOL", "DOGE", "XRP", "NEAR", "HYPE", "AAVE"]
TOP_WEIGHTS = (0.58, 0.42)
MAX_TRANCHE_FRAC = 0.22      # largest single order, fraction of equity
REBALANCE_FRAC = 0.035       # ignore target deltas below this
DAY_STOP = -0.032
GIVEBACK_PP = 0.032
SLEEVE_STOP = -0.055         # exit a sleeve down this much on its notional
COOLDOWN_SEC = 6 * 3600


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)


def http_json(url, payload=None, key=None, timeout=25):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data,
                                 method="POST" if data else "GET")
    req.add_header("User-Agent", "basalt-lever-momentum/1.0")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def api(path, payload=None):
    return http_json(BASE_URL + path, payload=payload, key=API_KEY)


def load_state():
    try:
        with open(STATE_PATH) as fh:
            return json.load(fh)
    except Exception:
        return {"seq": 1000, "peak_cum": 0.0, "day": "", "day_start": None,
                "day_locked": False, "profit_locked": False,
                "cooldown": {}, "orders": 0, "fills_seen": 0}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE_PATH)


def kraken_closes(base):
    """Hourly closes for BASE/USD from Kraken public OHLC, oldest first."""
    pair = base + "USD"
    doc = http_json("https://api.kraken.com/0/public/OHLC"
                    f"?pair={pair}&interval=60")
    if doc.get("error"):
        raise RuntimeError(f"Kraken {pair}: {doc['error']}")
    series = next(v for k, v in doc["result"].items() if k != "last")
    return [float(c[4]) for c in series]


def momentum_score(closes):
    """Vol-adjusted blend of 2h/6h/24h returns; None when history is thin."""
    if len(closes) < 26 or closes[-1] <= 0:
        return None
    def ret(hours):
        return closes[-1] / closes[-1 - hours] - 1.0
    hourly = [closes[i] / closes[i - 1] - 1.0
              for i in range(len(closes) - 24, len(closes))]
    vol = statistics.pstdev(hourly) if len(hourly) > 2 else 0.01
    raw = 0.20 * ret(2) + 0.45 * ret(6) + 0.35 * ret(24)
    return raw / (1.0 + 10.0 * vol), closes[-1]


def gross_cap(cum_ret, day_ret, profit_locked):
    """Ratchet ladder pressed by green days, shrunk by the profit lock."""
    if profit_locked:
        return 0.0
    cap = 0.60
    if day_ret > 0.008 or cum_ret > 0.02:
        cap = 1.10
    if day_ret > 0.018 or cum_ret > 0.04:
        cap = 1.50
    if day_ret > 0.030 or cum_ret > 0.065:
        cap = 1.85
    if cum_ret >= 0.08:
        cap = min(cap, 1.10)
    if cum_ret >= 0.11:
        cap = min(cap, 0.60)
    return cap


def pick_sleeves(scores, cooldown, now_ts):
    """Top two names: long strength, short only a clear collapse."""
    ranked = sorted(scores.items(), key=lambda kv: kv[1][0], reverse=True)
    picks = []
    for base, (score, _price) in ranked:
        if len(picks) >= 2:
            break
        if cooldown.get(base, 0) > now_ts:
            continue
        if score > 0.0015:
            picks.append((base, 1, score))
    if not picks and ranked:
        base, (score, _price) = ranked[-1]
        if score < -0.008 and cooldown.get(base, 0) <= now_ts:
            picks.append((base, -1, score))
    return picks


def place_order(state, symbol, side, notional=None, qty=None):
    state["seq"] += 1
    cid = f"mf1.{COMMIT8}.{state['seq']}"
    order = {"client_order_id": cid, "symbol": symbol,
             "asset_class": "crypto", "side": side, "type": "market",
             "time_in_force": "gtc"}
    if notional is not None:
        order["notional"] = f"{notional:.2f}"
    if qty is not None:
        order["qty"] = qty
    try:
        doc = api("/v1/orders", payload=order)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        log(f"order refused {side} {symbol} {cid}: {exc.code} {body}")
        save_state(state)
        return False
    except Exception as exc:
        log(f"order error {side} {symbol} {cid}: {exc}")
        save_state(state)
        return False
    state["orders"] += 1
    placed = doc.get("order", {})
    log(f"order {side} {symbol} notional={notional} qty={qty} id={cid} "
        f"status={placed.get('status')} filled={placed.get('filled_qty')}")
    save_state(state)
    return True


def fmt_qty(value):
    text = f"{value:.8f}".rstrip("0").rstrip(".")
    return text or "0"


def run_cycle(state):
    now = datetime.now(timezone.utc)
    account = api("/v1/account")
    equity = float(account["equity"])
    positions = {}
    for item in api("/v1/positions").get("items", []):
        positions[item["symbol"]] = item
    cum_ret = equity / START_EQUITY - 1.0
    state["peak_cum"] = max(state["peak_cum"], cum_ret)
    day = now.strftime("%Y-%m-%d")
    if state["day"] != day:
        state.update(day=day, day_start=equity, day_locked=False)
        log(f"new UTC day {day} start_equity={equity:.2f}")
    day_ret = equity / state["day_start"] - 1.0 if state["day_start"] else 0.0

    if cum_ret >= 0.14:
        state["profit_locked"] = True
    elif cum_ret < 0.115:
        state["profit_locked"] = False
    if day_ret <= DAY_STOP:
        state["day_locked"] = True
    if (state["peak_cum"] >= 0.045
            and state["peak_cum"] - cum_ret >= GIVEBACK_PP):
        if not state["day_locked"]:
            log(f"giveback lock peak={state['peak_cum']:.4f} cum={cum_ret:.4f}")
        state["day_locked"] = True

    flatten = (now >= FLAT_BY or state["day_locked"]
               or state["profit_locked"])
    targets = {}
    scores = {}
    if not flatten and now < NO_NEW_AFTER:
        for base in UNIVERSE:
            try:
                scored = momentum_score(kraken_closes(base))
            except Exception as exc:
                log(f"price {base} failed: {exc}")
                continue
            if scored:
                scores[base] = scored
        cap = gross_cap(cum_ret, day_ret, state["profit_locked"])
        picks = pick_sleeves(scores, state["cooldown"], time.time())
        weights = TOP_WEIGHTS[:len(picks)]
        total_w = sum(weights) or 1.0
        for (base, direction, score), weight in zip(picks, weights):
            targets[base + "-PERP.HYPERLIQUID"] = (
                direction * cap * equity * weight / total_w)
        log(f"equity={equity:.2f} cum={cum_ret:.4f} day={day_ret:.4f} "
            f"cap={cap:.2f} picks={[(p[0], p[1], round(p[2], 4)) for p in picks]}")
    else:
        log(f"equity={equity:.2f} cum={cum_ret:.4f} day={day_ret:.4f} "
            f"flatten={flatten} day_locked={state['day_locked']} "
            f"profit_locked={state['profit_locked']}")

    # Sleeve stop: exit and cool down a position bleeding on its notional.
    for symbol, pos in list(positions.items()):
        qty = float(pos.get("qty") or 0)
        avg = float(pos.get("avg_cost") or 0)
        mark = float(pos.get("mark_price") or 0)
        if qty and avg and mark:
            pnl_frac = (mark / avg - 1.0) * (1 if qty > 0 else -1)
            base = symbol.split("-")[0]
            if pnl_frac <= SLEEVE_STOP and symbol in targets:
                log(f"sleeve stop {symbol} pnl_frac={pnl_frac:.4f}")
                state["cooldown"][base] = time.time() + COOLDOWN_SEC
                targets.pop(symbol, None)

    held = {s: round(float(p.get("qty") or 0) * float(
        p.get("mark_price") or p.get("avg_cost") or 0))
        for s, p in positions.items()}
    log(f"held_notional={held} targets="
        f"{ {s: round(v) for s, v in targets.items()} } orders={state['orders']}")
    symbols = set(targets) | set(positions)
    for symbol in sorted(symbols):
        pos = positions.get(symbol, {})
        qty = float(pos.get("qty") or 0)
        mark = float(pos.get("mark_price") or pos.get("avg_cost") or 0)
        current = qty * mark
        target = targets.get(symbol, 0.0)
        delta = target - current
        if abs(delta) < REBALANCE_FRAC * equity and target != 0.0:
            continue
        if target == 0.0 and abs(current) < 25.0:
            continue
        step = max(-MAX_TRANCHE_FRAC * equity,
                   min(MAX_TRANCHE_FRAC * equity, delta))
        if abs(step) < 25.0:
            continue
        if current == 0.0 or (step > 0) == (current > 0) and abs(target) > abs(current):
            # Opening or adding in the position's direction: notional order.
            place_order(state, symbol, "buy" if step > 0 else "sell",
                        notional=abs(step))
        else:
            # Reducing or closing: qty order, full qty when flattening.
            if target == 0.0 and abs(step) >= abs(current) * 0.98:
                close_qty = abs(qty)
            elif mark > 0:
                close_qty = min(abs(qty), abs(step) / mark)
            else:
                continue
            if close_qty <= 0:
                continue
            place_order(state, symbol, "sell" if qty > 0 else "buy",
                        qty=fmt_qty(close_qty))
    save_state(state)


def selftest():
    closes = [100.0 * (1.002 ** i) for i in range(40)]
    score, _ = momentum_score(closes)
    assert score > 0, score
    assert gross_cap(0.0, 0.0, False) == 0.60
    assert gross_cap(0.05, 0.02, False) == 1.50
    assert gross_cap(0.09, 0.04, False) == 1.10
    assert gross_cap(0.12, 0.04, False) == 0.60
    assert gross_cap(0.15, 0.04, True) == 0.0
    picks = pick_sleeves({"SOL": (0.02, 60.0), "DOGE": (0.01, 0.2),
                          "BTC": (-0.02, 90000.0)}, {}, 0)
    assert [p[0] for p in picks] == ["SOL", "DOGE"], picks
    print("selftest ok", round(score, 5), picks)


def main():
    if "--selftest" in sys.argv:
        selftest()
        return 0
    if not API_KEY:
        log("PREDICTED_API_KEY missing")
        return 2
    state = load_state()
    log(f"start commit8={COMMIT8} poll={POLL_SEC}s seq={state['seq']}")
    while datetime.now(timezone.utc) < RACE_END:
        try:
            run_cycle(state)
        except Exception as exc:
            log(f"cycle error: {exc}")
        time.sleep(POLL_SEC)
    log("race window ended")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
