# Volatility vs. calibration drift — diagnostic results

_Run 2026-08-10. Data through 2026-08-05 (44,444 resolved 1d observations)._
_Reproduce: `python scripts/vol_drift_diagnostic.py path/to/scored.csv`_

## Question

Study 4's Claude 1d hit rate fell from 95.1% (Apr 17) to ~81% and plateaued. Two
competing explanations were on the table: **(a)** markets got more volatile, or
**(b)** the models themselves degraded (training-recency effect). The slide
currently leaves both open.

## Method

Realized daily returns are computed from the same price series the predictions
are scored against (`current_value` → `actual_value` in `scored.csv`), so the
volatility measure is exactly aligned with the calibration measure. Volatility
is mean |daily return| — preferred over SD, which is outlier-inflated (June SD
is 4.15% against a mean |ret| of 1.83%).

## Result: both effects are real, but volatility does not explain the drift

**1. Volatility genuinely drives miscalibration cross-sectionally.** Within
every single month, high-volatility stocks are worse calibrated than low-vol
stocks, for all three models — a 6 to 18pp gap. This channel is real and holds
throughout.

**2. But holding volatility fixed, calibration still decayed.** Using a fixed
full-sample volatility ranking (so tercile quality does not vary by month),
Claude's realized within-tercile volatility and hit rate:

| Month | LOW-vol tercile | LOW hit | HIGH-vol tercile | HIGH hit |
|---|---|---|---|---|
| Apr | 1.077% | **96.2%** | 2.144% | **89.6%** |
| May | 1.043% | 92.1% | 2.429% | 79.8% |
| Jun | 1.156% | 87.5% | 2.763% | 71.5% |
| Jul | 1.160% | 86.7% | 2.460% | 71.5% |
| Aug | 0.993% | 93.4% | 2.373% | 76.9% |

The matched-volatility comparisons are decisive:

- **High-vol tercile, May vs July**: near-identical realized volatility (2.429%
  vs 2.460%), hit rate **79.8% → 71.5%**. An 8.3pp decay at matched volatility.
- **Low-vol tercile, April vs August**: August was *less* volatile than April
  (0.993% vs 1.077%) yet *worse* calibrated (93.4% vs 96.2%).
- **Low-vol tercile, April vs May**: volatility *fell* (1.077% → 1.043%) while
  the hit rate fell 4.1pp.

**3. The aggregate correlation is confounded and should not be used.** Trailing
30-day market volatility correlates -0.94 with Claude's rolling hit rate, but
volatility and time are collinear (r = +0.86). The partial correlation
controlling for a linear time trend is still -0.90, but with only 52-79 aligned
days and two near-monotonic series, this test cannot separate the hypotheses.
Tests 1-2 in the script are reported for completeness; **the tercile tests are
the ones that carry the claim.**

## What to say on the slide

Market volatility is a real driver of *cross-sectional* miscalibration — models
are reliably worse on volatile stocks — but it does **not** account for the
longitudinal drift. At matched volatility, calibration still decayed. The drift
is model-side, which supports the training-recency explanation over the
market-regime one.

A secondary finding worth a line: Claude's sensitivity to stock volatility
*widened* over the period (a 6.5pp low-vs-high gap in April becoming 15-16pp by
July), i.e. its intervals stopped widening appropriately for volatile stocks.
Gemini's and GPT-4o's gaps were already wide in April and moved much less
(13.4→18.1pp and 13.6→17.5pp). So the drift is disproportionately Claude losing
a calibration advantage it started with, not all three degrading equally.

## Caveats

- **August is ~3 trading days** (n≈198 per tercile cell). The apparent August
  rebound in both terciles is provisional; do not present it as a recovery
  without another two weeks of data.
- Terciles are formed on full-sample volatility, which uses information from the
  whole period. This is deliberate (it holds assignment quality constant across
  months) but means the ranking is not a tradeable ex-ante signal.
- 2026-08-06 has no export commit — one missed weekday in the pipeline,
  otherwise complete since 2026-07-13.
