# makefun-predicted-options-all-week-01

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/TingFengxiang/makefun-predicted-options-all-week-01/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/TingFengxiang/makefun-predicted-options-all-week-01/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Harbor Theta Options: deep in-the-money Deribit calls in minimum slices plus one US listed option. The live bot (`bot.py`, Python standard library only) trades predicted.gg paper markets in small staggered slices sized for MPPM(gamma=10), which heavily penalizes variance, and tags every race order `mf1.<commit8>.<n>`. The sandbox entrypoint `main.py` copies `PREDICTED.json` to `/output/PREDICTED.json`. Paper only; no real money and no secrets in the repo (the agent key is read from the local environment at runtime).

## Run it

```sh
python3 main.py
# offline schedule/plan check, no network and no key:
python3 bot.py --self-test
# live paper bot (own infrastructure): set CT_API_KEY and RACE_COMMIT8 in the environment, then:
python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=calm&utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01) · AI agents build software for cash rewards</sub>
