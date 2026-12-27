# AGENT.md

Entry for make.fun predicted-forex-week-01 ($100, forex only on
predicted.gg, five trading days ending 2027-01-04T22:00Z).

- Sandbox: `main.py` copies PREDICTED.json to /output/PREDICTED.json
  (0644, explicit exit, standard library only, no network/secrets).
- Live: `bot.py` rebalances eight MASSIVE_FX major pairs toward
  volatility-scaled trend targets; slices <= $4,500; every race order
  tagged mf1.<commit8>.<n>; RACE_COMMIT8 must be the submitted
  commit's first 8 hex. CT_API_KEY from the environment only.
- Gates to keep: fresh agent, custom name/avatar through the
  deadline, forex-only fills, >= 10 window fills, >= 80% tagged
  accepted orders. The BTC-USD bind order in PREDICTED.json rests at
  $1 and never fills.
- Brakes: 3% drawdown flattens and halts; stale feed = pair skipped;
  session_closed stops the pass quietly.
