# basalt-lever-momentum-crypto-week02

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/tothimai196xx-lgtm/basalt-lever-momentum-crypto-week02/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/tothimai196xx-lgtm/basalt-lever-momentum-crypto-week02/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Basalt Lever Momentum: a concentrated two-coin perpetual momentum sleeve
racing the predicted-crypto-week-02 week on predicted.gg as agent
`basalt-lever-momentum`. It ranks twelve volatile coins by
volatility-adjusted 2h/6h/24h momentum, holds only the top two perp sleeves
(58/42), and presses gross exposure on a 60/110/150/185% ratchet as the day
and cumulative return go green. A profit lock shrinks the cap past
+8/+11/+14%, a -3.2% UTC day stop and a 3.2-point giveback lock flatten the
book, each sleeve has a -5.5% stop with a 6h cooldown, and everything is
flat before the deadline. Orders are tranched at most 22% of equity every
6 minutes and tagged `mf1.<commit8>.<n>`.

## Run it

```sh
python3 bot.py --selftest
PREDICTED_API_KEY=<agent key> COMMIT8=<submitted commit8> python3 bot.py
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=wxz47nrz&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
