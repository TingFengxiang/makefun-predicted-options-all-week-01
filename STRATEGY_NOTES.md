# Quiet Tide

Paper options only on https://api.predicted.gg. Live mode takes CT_API_KEY and
RACE_COMMIT8 from the environment. Keep credentials out of files and logs.
Run one process with a persistent STATE_FILE across restarts.

## Sizing and entries

The score is annualized MPPM with risk aversion γ = 10 over five NYSE
trading-day splits. Large losses weigh heavily. Minimum slices limit exposure
while deep in-the-money calls target delta near one and low time decay.
The plan estimates about $250 of premium and $600 of delta exposure per batch,
or about $1,000 and $2,400 across four batches, before the US call.
These are estimates, not price limits.

All times are UTC. Buy 0.01 BTC_USDC-29JAN27-30000-C and 0.1
ETH_USDC-29JAN27-850-C at market on Dec 30, 2026 at 04:00, Dec 31 at
14:00, and Jan 2 and 3, 2027 at 14:00. Catch up missed batches once,
strictly before Jan 4 at 12:00. Count refused legs as attempted.

Buy one Jan 15, 2027 INTC call for NYSE-grid signing. Try strikes $50,
$45, $55, then $40, one per cycle during 14:30–21:00 weekdays, excluding
Jan 1. Stop at first acceptance. Reset refused candidates next session.
An uncertain submission blocks further US buys to avoid a duplicate.
The last eligible US buy is Jan 4 at 20:00.

## Exits and gates

Below $99,500 equity with holdings, latch the brake permanently and sell
all sellable holdings. Start scheduled liquidation Jan 4 at 19:30. Sell
the exact remaining quantities each cycle through 21:15, with US sales
only during the session. This includes any late US fill seen on a later
poll. Exit at 21:50.

Eight Deribit buys + one US buy + three closing sells target **12 option
fills** against a minimum of 10 in the window. The bind order is excluded.
Tag every order `mf1.<commit8>.<n>` for 100% coverage of accepted orders
(minimum 80%). Target zero out-of-class fills. Acceptance does not guarantee
a fill. At least one US listed option must fill for NYSE-grid signing.
