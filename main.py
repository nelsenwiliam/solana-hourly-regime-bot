"""Hourly Solana paper-trading bot for agent-fun/bars-replay/v1.

Strategy (chosen by local backtests on the kit dev window plus block-bootstrap
synthetic windows; pure standard library, deterministic, no clock/network):

- Start with a 45% equal-weight core across the whole universe. Waiting for a
  long lookback before investing at all badly lags buy-and-hold if the window
  rises, while going all-in immediately badly lags if it falls; 45% is the
  tested compromise.
- Every 12 bars (first at bar 12), score each symbol by blended momentum
  (2 * 12-bar return + 24-bar return) / 3, using whatever history exists.
- Two regimes, split by the median symbol's score:
  * Market rising (median score > 0): hold an equal-weight core whose size
    grows with the median score (55% base, capped at 75%), plus a momentum
    tilt into the top-4 positive symbols. Staying broadly invested is what
    keeps up with buy-and-hold in an uptrend; the tilt is the edge.
  * Market falling: drop the core, hold only top-4 symbols whose own score
    is still positive, sized small (9% base). If none are positive, sit in
    cash -- in a downtrend that alone beats buy-and-hold by a wide margin.
- Rebalance only every 12 bars and only trade when a position is more than
  3% of equity away from its target: fees (10 bps), slippage (5 bps) and
  pool price impact make frequent rotation a net loss (6-bar rotation was
  the worst variant tested). Sells go out on the rebalance bar; buys use
  cash on hand and are topped up on the next bar once sell proceeds land.
- Per-symbol weight is capped at 25% (the harness cap), orders carry a
  generous 500 bps max-slippage bound so a normal next-open move does not
  reject them, and nothing is ever shorted or levered. Paper money only.
"""

import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

INIT_FRAC = 0.45          # initial equal-weight exposure
REBALANCE_EVERY = 12      # bars between rebalances
BAND = 0.03               # trade only if >3% of equity from target
TOP_K = 4
MAX_WEIGHT = 0.25
MAX_SLIPPAGE_BPS = 500
CORE_BASE, CORE_SLOPE, CORE_MAX = 0.55, 12.0, 0.75
TILT_BASE, TILT_SLOPE = 0.06, 3.0
DOWN_BASE, DOWN_SLOPE = 0.09, 3.0

history = {}              # symbol -> list of latest close per batch (None gaps)
target = {}               # symbol -> target weight (fraction of equity)
last_rebalance = -10 ** 9


def momentum(symbol, rel):
    """Blended 12/24-bar return using the history available so far."""
    closes = history[symbol]
    now = closes[-1]
    if now is None:
        return None
    score, weight = 0.0, 0.0
    for horizon, w in ((12, 2.0), (24, 1.0)):
        h = min(horizon, rel)
        if h <= 0 or len(closes) <= h:
            continue
        then = closes[-1 - h]
        if then:
            score += w * (now / then - 1.0)
            weight += w
    return score / weight if weight else None


def compute_target(state, rel):
    symbols = [s["symbol"] for s in state.hello["symbols"]]
    # Initial core, unless a warm-up already gave us real history to score.
    if rel < REBALANCE_EVERY and len(history[symbols[0]]) <= REBALANCE_EVERY:
        return {s: INIT_FRAC / len(symbols) for s in symbols}
    scores = {}
    for s in symbols:
        m = momentum(s, rel)
        if m is not None:
            scores[s] = m
    if not scores:
        return {s: 0.0 for s in symbols}
    median = statistics.median(scores.values())
    ranked = sorted(scores, key=lambda s: (-scores[s], s))
    out = {s: 0.0 for s in symbols}
    if median > 0:
        core = max(0.0, min(CORE_MAX, CORE_BASE + CORE_SLOPE * median))
        for s in symbols:
            out[s] = core / len(symbols)
        for s in ranked[:TOP_K]:
            if scores[s] > 0:
                out[s] = min(MAX_WEIGHT, out[s] + TILT_BASE + TILT_SLOPE * scores[s])
    else:
        for s in ranked[:TOP_K]:
            if scores[s] > 0:
                out[s] = max(0.05, min(MAX_WEIGHT, DOWN_BASE + DOWN_SLOPE * scores[s]))
    return out


def on_batch(state, batch):
    global target, last_rebalance
    symbols = [s["symbol"] for s in state.hello["symbols"]]
    for s in symbols:
        history.setdefault(s, []).append(state.close(s))
    if state.warming_up:
        return []
    rel = batch["seq"] - state.warmup_bars
    if rel % REBALANCE_EVERY == 0:
        target = compute_target(state, rel)
        last_rebalance = rel
    if rel - last_rebalance > 1:
        return []
    equity = state.equity
    if equity <= 0:
        return []
    band = BAND * equity
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders = []
    # Sells first; their proceeds cannot fund buys in the same reply, so
    # buys below are limited to cash already on hand and topped up next bar.
    for s in symbols:
        held = state.positions.get(s)
        if not held or held.qty <= 0:
            continue
        value = state.value(s, held.qty)
        want = target.get(s, 0.0) * equity
        if value > want + band and value > 0:
            sell_value = value - want
            # Skip dust trims below the venue minimum (a rejected order
            # wastes the bar); a full exit still goes out regardless.
            if want > 0 and sell_value < min_notional:
                continue
            qty = held.qty if want <= 0 else int(held.qty * sell_value / value)
            qty = min(qty, held.qty)
            if qty > 0:
                orders.append({"side": "sell", "symbol": s, "qty": qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
    cash = state.cash
    for s in symbols:
        if state.close(s) is None:
            continue
        held = state.positions.get(s)
        value = state.value(s, held.qty) if held else 0
        want = min(target.get(s, 0.0) * equity,
                   value + state.weight_room(s))
        if value < want - band:
            buy = int(min(want - value, cash))
            if buy >= max(min_notional, 1):
                orders.append({"side": "buy", "symbol": s,
                               "notional_quote_units": buy,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                cash -= buy
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
