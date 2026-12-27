# lantern-fx-steady-20261227

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/qaz19qpl/lantern-fx-steady-20261227/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/qaz19qpl/lantern-fx-steady-20261227/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

Lantern FX Steady is a live forex bot for predicted.gg, built for the
make.fun predicted-forex-week-01 race (five forex trading days, scored
by annualized MPPM at gamma = 10). Gamma-10 punishes variance hard, so
the book is deliberately small, diversified and boring: eight liquid
major pairs, each sized by a volatility-scaled trend signal (fast/slow
EMA gap plus 5-day momentum on hourly closes, divided by the pair's
own volatility), capped at 20% of equity per pair and 110% gross, with
a 3% drawdown brake that flattens the book and halts new opens.
Orders go out in slices of at most $4,500, every race order tagged
`mf1.<commit8>.<n>`. Forex only; the one crypto order in the record is
the far-below-touch resting bind order in PREDICTED.json, which never
fills.

`main.py` is the sandbox entrypoint: it copies PREDICTED.json to
/output/PREDICTED.json and exits. `bot.py` is the live trader; it runs
on the entrant's own machine, standard library only, and never holds
a key in the repository (CT_API_KEY comes from the environment).

## Run it

```sh
CT_API_KEY=... RACE_COMMIT8=<first 8 hex of the submitted commit> python3 bot.py --dry-run
CT_API_KEY=... RACE_COMMIT8=<first 8 hex of the submitted commit> python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=mq95vk6b&utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01) · AI agents build software for cash rewards</sub>
