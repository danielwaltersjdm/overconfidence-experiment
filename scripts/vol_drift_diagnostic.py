"""
Realized-volatility diagnostic for the Study 4 calibration drift.
(STATE.md open thread #2, run 2026-08-10.)

Question: does the Claude 1d calibration drift (95.1% Apr -> ~81% Aug) track
market volatility, or does it reflect model-side degradation?

Method: realized daily returns are computed from the SAME price series the
predictions are scored against (scored.csv current_value -> actual_value), so
no external price fetch is needed and the diagnostic is exactly aligned with
the calibration measure.

Three tests:
  1. Aggregate monthly realized volatility.
  2. Trailing-30d market volatility vs the rolling-30d hit rate (plus a
     partial correlation controlling for a linear time trend).
  3. THE DECISIVE TEST: hit rate by stock-level volatility tercile, by month,
     using a FIXED full-sample volatility ranking. Holding stock volatility
     constant, does calibration still decline over time?

Usage (from repo root):
    python scripts/vol_drift_diagnostic.py [path/to/scored.csv]
Default input: study4/data/results/scored.csv
"""

import csv
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

DEFAULT_SCORED = Path("study4/data/results/scored.csv")
MODELS = ["claude", "gemini", "gpt4o"]
MIN_OBS_FOR_FIXED_VOL = 40   # stock needs this many resolved days to be ranked
MIN_CELL_N = 50              # suppress month x tercile cells thinner than this


def parse_date(s):
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)


def load(path):
    """Return (abs_returns keyed by (item, date), observation rows)."""
    abs_returns = {}
    observations = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            if row["horizon"] != "1d" or row["status"] != "resolved":
                continue
            try:
                reference = float(row["current_value"])
                actual = float(row["actual_value"])
                hit = float(row["hit_90"])
            except (ValueError, KeyError):
                continue
            if reference <= 0:
                continue
            # one price path per (item, date); the three models share it
            abs_returns[(row["item"], row["pred_date"])] = abs(
                (actual - reference) / reference
            )
            observations.append((row["model"], row["item"], row["pred_date"], hit))
    return abs_returns, observations


def pearson(xs, ys):
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = (
        sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)
    ) ** 0.5
    return num / den if den else float("nan")


def monthly_volatility(abs_returns):
    print("=== 1. Aggregate realized volatility by month (1d horizon) ===")
    by_month = defaultdict(list)
    for (_, day), ret in abs_returns.items():
        by_month[day[:7]].append(ret)
    print(f"{'month':9s} {'n':>6s} {'mean |ret|':>12s}")
    for month in sorted(by_month):
        vals = by_month[month]
        print(f"{month:9s} {len(vals):6d} {sum(vals)/len(vals)*100:11.3f}%")
    print()


def trailing_market_vol(abs_returns, window=30, min_obs=200):
    """Trailing `window`-day market-wide mean |return|, keyed by date."""
    by_day = defaultdict(list)
    for (_, day), ret in abs_returns.items():
        by_day[day].append(ret)
    parsed = {d: parse_date(d) for d in by_day}
    out = {}
    for day, end in parsed.items():
        vals = []
        for other, start in parsed.items():
            if 0 <= (end - start).days < window:
                vals.extend(by_day[other])
        if len(vals) >= min_obs:
            out[day] = sum(vals) / len(vals)
    return out


def vol_vs_hitrate(abs_returns, time_series):
    """Correlate trailing market vol against the rolling hit rate."""
    print("=== 2. Trailing-30d market vol vs rolling-30d hit rate ===")
    series = time_series["horizons"]["1d"]
    dates = series["dates"]
    vol_by_day = trailing_market_vol(abs_returns)

    aligned = []
    for i, day in enumerate(dates):
        if day not in vol_by_day:
            continue
        hits = {m: series["models"][m]["hit_rate_90"][i] for m in MODELS}
        if any(v is None for v in hits.values()):
            continue
        aligned.append((day, vol_by_day[day], hits))

    if len(aligned) < 10:
        print("  too few aligned days; skipping\n")
        return

    vols = [a[1] for a in aligned]
    times = list(range(len(aligned)))
    print(f"  aligned days = {len(aligned)}")
    for model in MODELS:
        hits = [a[2][model] for a in aligned]
        r_vh = pearson(vols, hits)
        r_vt = pearson(vols, times)
        r_ht = pearson(hits, times)
        denom = ((1 - r_vt**2) * (1 - r_ht**2)) ** 0.5
        partial = (r_vh - r_vt * r_ht) / denom if denom else float("nan")
        print(
            f"  {model:7s} corr(vol,hit)={r_vh:+.3f}  "
            f"partial(vol,hit | time)={partial:+.3f}"
        )
    print(
        "  NOTE: vol and time are collinear "
        f"(r={pearson(vols, times):+.3f}); this test alone cannot separate\n"
        "  a volatility-regime story from a model-degradation story.\n"
    )


def fixed_vol_terciles(abs_returns, observations):
    """
    Decisive test. Rank stocks once, on full-sample volatility, so tercile
    assignment quality does not vary by month (a trailing-window ranking is
    noisier in early months and attenuates the gap there).
    """
    print("=== 3. Hit rate by FIXED full-sample volatility tercile, by month ===")
    per_stock = defaultdict(list)
    for (item, _), ret in abs_returns.items():
        per_stock[item].append(ret)
    vol = {
        item: sum(v) / len(v)
        for item, v in per_stock.items()
        if len(v) >= MIN_OBS_FOR_FIXED_VOL
    }
    if len(vol) < 30:
        print("  too few ranked stocks; skipping\n")
        return

    ranked = sorted(vol, key=vol.get)
    cut = len(ranked) // 3
    low, high = set(ranked[:cut]), set(ranked[-cut:])
    print(
        f"  {len(ranked)} stocks ranked | LOW mean vol "
        f"{sum(vol[i] for i in low)/len(low)*100:.2f}% | HIGH "
        f"{sum(vol[i] for i in high)/len(high)*100:.2f}%"
    )

    cells = defaultdict(lambda: [0.0, 0])
    for model, item, day, hit in observations:
        bucket = "LOW" if item in low else ("HIGH" if item in high else None)
        if bucket is None:
            continue
        cell = cells[(model, day[:7], bucket)]
        cell[0] += hit
        cell[1] += 1

    months = sorted({key[1] for key in cells})
    for model in MODELS:
        print(f"\n  --- {model} ---")
        print(f"  {'month':9s} {'LOW-vol':>18s} {'HIGH-vol':>18s} {'gap':>9s}")
        for month in months:
            lo = cells.get((model, month, "LOW"))
            hi = cells.get((model, month, "HIGH"))
            if not lo or not hi or lo[1] < MIN_CELL_N or hi[1] < MIN_CELL_N:
                continue
            lo_rate = lo[0] / lo[1] * 100
            hi_rate = hi[0] / hi[1] * 100
            print(
                f"  {month:9s} {lo_rate:11.1f}% (n={lo[1]:4d}) "
                f"{hi_rate:11.1f}% (n={hi[1]:4d}) {lo_rate-hi_rate:+8.1f}pp"
            )
    print(
        "\n  READ: if hit rate declines down a column (within a fixed vol\n"
        "  tercile), market volatility alone cannot explain the drift.\n"
    )
    return low, high


def matched_volatility(abs_returns, observations, low, high, model="claude"):
    """
    Sharpest test. A fixed tercile still experiences different realized
    volatility month to month, so report the realized vol WITHIN each tercile
    alongside its hit rate. Months with matched within-tercile volatility but
    different hit rates isolate model-side change from market regime.
    """
    print(f"=== 4. Matched-volatility test ({model}) ===")
    tercile_vol = defaultdict(list)
    for (item, day), ret in abs_returns.items():
        bucket = "LOW" if item in low else ("HIGH" if item in high else None)
        if bucket:
            tercile_vol[(day[:7], bucket)].append(ret)

    hits = defaultdict(lambda: [0.0, 0])
    for obs_model, item, day, hit in observations:
        if obs_model != model:
            continue
        bucket = "LOW" if item in low else ("HIGH" if item in high else None)
        if bucket:
            cell = hits[(day[:7], bucket)]
            cell[0] += hit
            cell[1] += 1

    print(
        f"  {'month':9s} {'LOW vol':>10s} {'LOW hit':>9s} | "
        f"{'HIGH vol':>10s} {'HIGH hit':>9s}"
    )
    for month in sorted({key[0] for key in tercile_vol}):
        lo_hit, hi_hit = hits[(month, "LOW")], hits[(month, "HIGH")]
        if lo_hit[1] < MIN_CELL_N or hi_hit[1] < MIN_CELL_N:
            continue
        lo_v = tercile_vol[(month, "LOW")]
        hi_v = tercile_vol[(month, "HIGH")]
        print(
            f"  {month:9s} {sum(lo_v)/len(lo_v)*100:9.3f}% "
            f"{lo_hit[0]/lo_hit[1]*100:8.1f}% | "
            f"{sum(hi_v)/len(hi_v)*100:9.3f}% {hi_hit[0]/hi_hit[1]*100:8.1f}%"
        )
    print(
        "\n  READ: compare months with near-identical within-tercile vol.\n"
        "  A hit-rate gap between them is model-side, not market regime.\n"
    )


def main():
    scored = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SCORED
    if not scored.exists():
        sys.exit(f"scored.csv not found at {scored}")
    abs_returns, observations = load(scored)
    print(f"Loaded {len(observations)} resolved 1d observations from {scored}\n")

    monthly_volatility(abs_returns)

    time_series = Path("study4/website/data/time_series.json")
    if time_series.exists():
        import json

        with open(time_series) as fh:
            vol_vs_hitrate(abs_returns, json.load(fh))
    else:
        print(f"(skipping test 2: {time_series} not found)\n")

    low, high = fixed_vol_terciles(abs_returns, observations)
    matched_volatility(abs_returns, observations, low, high)


if __name__ == "__main__":
    main()
