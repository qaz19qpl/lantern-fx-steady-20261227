#!/usr/bin/env python3
"""Lantern FX Steady: live forex bot for predicted-forex-week-01.

Runs on the entrant's own machine against https://api.predicted.gg.
One invocation = one rebalance pass (safe to call hourly from cron);
--loop repeats every --interval seconds.

Strategy, shaped for MPPM(gamma=10) over five daily splits:
- Universe: liquid major pairs on MASSIVE_FX (forex only, always).
- Signal per pair: hourly closes from Kraken's public OHLC feed.
  A fast/slow EMA gap plus 5-day momentum, each divided by the pair's
  own hourly volatility, squashed with tanh into [-1, 1].
- Sizing: target notional = signal * 20% of equity per pair, gross
  capped at 110% of equity, then scaled down further when realized
  volatility is high. Gamma-10 punishes variance quadratically, so
  the book stays deliberately small and diversified.
- Orders: market, split into slices of at most $4,500 (the venue caps
  one opening order at 25% of equity and fills only near-touch size),
  every race order tagged client_order_id mf1.<commit8>.<n>.
- Brakes: equity down 3% from the $100k start flattens the book and
  halts new opens; a pair whose feed is stale is left untouched.

Environment: CT_API_KEY (required, never committed), RACE_COMMIT8
(first 8 hex of the submitted commit, required for live orders),
PREDICTED_API_URL (default https://api.predicted.gg).
State (order counter, halt flag) lives in ~/.lantern-fx-state.json.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
STATE_PATH = os.path.expanduser("~/.lantern-fx-state.json")
START_EQUITY = 100000.0
PAIRS = [  # (predicted symbol, kraken pair, usd per unit of base at price p)
    ("EUR-USD.MASSIVE_FX", "EURUSD", lambda p: p),
    ("GBP-USD.MASSIVE_FX", "GBPUSD", lambda p: p),
    ("AUD-USD.MASSIVE_FX", "AUDUSD", lambda p: p),
    ("USD-JPY.MASSIVE_FX", "USDJPY", lambda p: 1.0),
    ("USD-CHF.MASSIVE_FX", "USDCHF", lambda p: 1.0),
    ("USD-CAD.MASSIVE_FX", "USDCAD", lambda p: 1.0),
    ("EUR-GBP.MASSIVE_FX", "EURGBP", lambda p: p * 1.27),
    ("EUR-JPY.MASSIVE_FX", "EURJPY", lambda p: p / 162.0),
]
MAX_PAIR_WEIGHT = 0.20
MAX_GROSS = 1.10
SLICE_USD = 4500.0
MIN_TRADE_USD = 900.0


def http(method, url, key=None, body=None):
    """curl transport: honors the egress proxy env; key via config file."""
    cfg = [f'url = "{url}"', f'request = "{method}"', "silent",
           "show-error", 'write-out = "\\n%{http_code}"', "max-time = 30",
           'header = "Content-Type: application/json"']
    if key:
        cfg.append(f'header = "Authorization: Bearer {key}"')
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        cfg.append('data-binary = "@-"')
    fd, path = tempfile.mkstemp(prefix="fxcfg-")
    try:
        os.write(fd, ("\n".join(cfg) + "\n").encode())
        os.close(fd)
        os.chmod(path, 0o600)
        proc = subprocess.run(["curl", "-K", path], input=data,
                              capture_output=True, timeout=40)
    finally:
        os.unlink(path)
    text, _, code = proc.stdout.decode(errors="replace").rpartition("\n")
    try:
        return int(code or 0), json.loads(text) if text else {}
    except Exception:
        return int(code or 0), {"raw": text[:400]}


def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {"counter": 0, "halted": False}


def save_state(state):
    with open(STATE_PATH, "w") as f:
        json.dump(state, f)


def ema(values, span):
    k = 2.0 / (span + 1.0)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def signal_and_vol(closes):
    """Trend score in [-1,1] and hourly return stdev."""
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    mean = sum(rets[-240:]) / len(rets[-240:])
    var = sum((r - mean) ** 2 for r in rets[-240:]) / len(rets[-240:])
    vol = math.sqrt(var) or 0.001
    gap = math.log(ema(closes, 24) / ema(closes, 120))
    mom = math.log(closes[-1] / closes[-121]) if len(closes) > 121 else 0.0
    z = gap / (vol * 6.0) + mom / (vol * 22.0)
    # Dry-run showed raw z clustering near zero and a near-flat book;
    # sharpen the squash so a real trend actually gets sized.
    return math.tanh(z * 1.8), vol


def kraken_closes(pair):
    status, data = http("GET",
                        f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60")
    if status != 200 or data.get("error"):
        return []
    result = data.get("result", {})
    for name, rows in result.items():
        if name == "last":
            continue
        return [float(r[4]) for r in rows]
    return []


def rebalance(key, commit8, dry=False):
    state = load_state()
    status, acct = http("GET", API + "/v1/account", key=key)
    if status != 200:
        print("account read failed", status, acct)
        return 1
    equity = float(acct.get("equity", START_EQUITY))
    print(f"equity {equity:.2f} halted {state['halted']}")
    if equity < START_EQUITY * 0.97 and not state["halted"]:
        print("drawdown brake: flattening and halting new opens")
        state["halted"] = True
        save_state(state)

    status, pos = http("GET", API + "/v1/positions", key=key)
    held = {}
    for item in pos.get("items", []):
        held[item.get("symbol")] = float(item.get("qty", 0))
    status, inst = http("GET", API + "/v1/instruments?asset_class=fx", key=key)
    tradable = {i["symbol"]: i for i in inst.get("items", [])}

    targets = {}
    for symbol, kraken_pair, usd_per_unit in PAIRS:
        info = tradable.get(symbol)
        if not info or info.get("close_only"):
            continue
        closes = kraken_closes(kraken_pair)
        if len(closes) < 150:
            print(symbol, "feed too short, skip")
            continue
        sig, vol = signal_and_vol(closes)
        price = closes[-1]
        # Vol brake: a pair twice as jumpy as a calm major gets half size.
        calm = 0.0009
        vol_scale = min(1.0, calm / vol) if vol > 0 else 1.0
        weight = 0.0 if state["halted"] else sig * MAX_PAIR_WEIGHT * vol_scale
        targets[symbol] = (weight * equity, price, usd_per_unit(price), sig, vol)
        print(f"{symbol} price {price} sig {sig:+.3f} vol {vol:.5f} "
              f"target_usd {weight * equity:+.0f} held_qty {held.get(symbol, 0)}")
    gross = sum(abs(v[0]) for v in targets.values())
    if gross > MAX_GROSS * equity and gross > 0:
        scale = MAX_GROSS * equity / gross
        targets = {s: (v[0] * scale, v[1], v[2], v[3], v[4])
                   for s, v in targets.items()}
        print(f"gross cap scale {scale:.3f}")

    placed = 0
    for symbol, (target_usd, price, unit_usd, sig, vol) in targets.items():
        current_usd = held.get(symbol, 0.0) * unit_usd
        delta = target_usd - current_usd
        if abs(delta) < MIN_TRADE_USD:
            continue
        side = "buy" if delta > 0 else "sell"
        remaining = abs(delta)
        while remaining >= MIN_TRADE_USD:
            slice_usd = min(SLICE_USD, remaining)
            qty = slice_usd / unit_usd
            min_qty = float(tradable[symbol].get("min_qty", 1))
            qty = max(min_qty, math.floor(qty))
            state["counter"] += 1
            tag = f"mf1.{commit8}.{state['counter']}"
            order = {"client_order_id": tag, "symbol": symbol,
                     "asset_class": "fx", "side": side, "qty": str(int(qty)),
                     "type": "market", "time_in_force": "gtc"}
            if dry:
                print("DRY", order)
            else:
                status, resp = http("POST", API + "/v1/orders", key=key, body=order)
                filled = resp.get("order", {}).get("filled_qty", "?")
                print("order", status, tag, symbol, side, int(qty),
                      "filled", filled, resp.get("code", ""))
                if status >= 400:
                    save_state(state)
                    if resp.get("code") == "session_closed":
                        print("market closed; stopping pass")
                        return 0
                    break
                placed += 1
            remaining -= slice_usd
        save_state(state)
    print("orders placed", placed)
    return 0


def main(argv):
    key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("RACE_COMMIT8", "")
    dry = "--dry-run" in argv
    if not key:
        print("CT_API_KEY is required")
        return 2
    if not dry and len(commit8) != 8:
        print("RACE_COMMIT8 (8 hex) is required for live tagged orders")
        return 2
    if "--loop" in argv:
        interval = 3600
        for i, a in enumerate(argv):
            if a == "--interval" and i + 1 < len(argv):
                interval = int(argv[i + 1])
        while True:
            rebalance(key, commit8, dry=dry)
            time.sleep(interval)
    return rebalance(key, commit8, dry=dry)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
