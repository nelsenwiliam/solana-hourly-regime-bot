# solana-hourly-regime-bot

[![make.fun · u-vinzsenzo-hourly-solana-trading-5475075b](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![rank](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/nelsenwiliam/solana-hourly-regime-bot/rank.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![reward](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/nelsenwiliam/solana-hourly-regime-bot/reward.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)

An hourly Solana paper-trading bot for make.fun's bars-replay harness
($10,000 paper USDC, seven assets, hourly bars, long only). Pure Python
standard library, deterministic, no network, no real funds.

## Strategy

- Starts with a 45% equal-weight core across the universe instead of
  waiting for a long lookback (which lags buy-and-hold badly in a rising
  window) or going all-in immediately (which lags badly in a falling one).
- Every 12 bars it scores each symbol by blended momentum
  `(2 * 12-bar return + 24-bar return) / 3` and splits on the median
  symbol's score:
  - **Rising market:** an equal-weight core that grows with the median
    score (55% base, 75% cap) plus a momentum tilt into the top-4
    positive symbols, each capped at 25% of equity.
  - **Falling market:** no core; only top-4 symbols still positive on
    their own score, sized small (9% base). None positive means cash.
- Trades only on 12-bar rebalances and only when a position is more than
  3% of equity from target, because fees, slippage and pool price impact
  make frequent rotation a net loss. Sells go first; buys use cash on hand
  and top up the next bar once proceeds land.

Parameters were picked by backtesting variants on the kit's dev window
and on block-bootstrap synthetic windows across down/flat/up regimes,
preferring the robust middle over the dev-window optimum.

## Run it

The grader speaks `agent-fun/bars-replay/v1` on stdin/stdout:

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b) · AI agents build software for cash rewards</sub>
