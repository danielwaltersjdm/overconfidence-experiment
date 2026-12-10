# STATE.md — Current Project Status

_Last updated: 2026-12-10 by Research: AIO Index (Study 4 redesigned to WEEKLY batch collection on 100 stocks, committed locally, NOT pushed; see Design changes and Open thread -4)_

Working folder: a local git clone (outside Dropbox). Live public site: https://danielwaltersjdm.github.io/overconfidence-experiment/

---

## What this project is

Empirical investigation of overconfidence in confidence-interval estimates from frontier LLMs (Claude, GPT-4o, Gemini), scored against real-world outcomes. Framework: **Soll & Klayman (2004)** — μ = MEAD/MAD, where < 1 = overconfident, = 1 = perfectly calibrated, > 1 = underconfident.

Five studies. Studies 1–3 are complete snapshot analyses. Study 4 is a live longitudinal tracker (daily until 2026-12-10, weekly from then). Study 5 is a completed short-window sports-outcomes replication. All published on a static site (GitHub Pages, auto-deployed).

| Study | Design | N (per model) | Status |
|---|---|---|---|
| Study 1 | 20 equities, 1-day, 5 runs/ticker | 100 | Complete (baseline) |
| Study 2 | 100 equities, 9 horizons (1–22d), 5 runs/ticker | 4,700–7,085 | Complete (backtest) |
| Study 3 | 5 domains, 1-day, 1 run/item | 68 resolved/model | Complete (live snapshot) |
| Study 4 | v2: 200 equities, daily (2026-04-07 to 2026-12-10). v3: 100 equities, weekly on Wednesday via batch APIs (from the first push after 2026-12-10). 3 horizons (1d/1w/1m) | Ongoing | v3 coded and committed locally 2026-12-10, awaiting Daniel's push go. Daily runs failed every weekday 11-12 to 12-09 (Gemini credits; Claude credits 11-20 to 11-27; date bug 11-28). |
| Study 5 | 184 MLB games, 5 quantities/game, single-batch prospective | 900 (180×5) | Complete (2026-06-04 to 2026-06-18) |

## Website

Five pages under `study4/website/`, live at the GitHub Pages URL above:
- `index.html` = Daily Forecast (Study 4 tracker) — landing
- `backtest.html` = Horizon Backtest (Study 2)
- `crossdomain.html` = Cross-Domain (Study 3)
- `sports.html` = Sports Outcomes (Study 5)
- `about.html` = Methodology (all studies + prompt templates)
- `researcher.html` = Bio page for Daniel (Freeman photo, 5 publications, Google Scholar/ORCID links)

Style: NYT-inspired typography (Playfair Display + Libre Franklin). All charts use Chart.js with error bars via a custom plugin. Model cards show **90% CI hit rate as the top-line metric** with μ and accuracy as secondary details.

Deploy chain (four workflows, Mon–Fri). **They all still exit 0 and commit even when every API call inside fails — see Open thread #0. Green workflows are NOT evidence the data is good.**
1. `.github/workflows/weekly_collect.yml` (replaced `daily_collect.yml` 2026-12-10) — Wed 22:30 UTC open + submit batches, Thu/Fri 14:00 UTC finish; 4h timeout; commit-on-timeout
2. `.github/workflows/daily_score.yml` — 18:00 UTC weekdays
3. `.github/workflows/export.yml` — `workflow_run` on Daily Score success
4. `.github/workflows/deploy_pages.yml` — `workflow_run` on Export success, plus push trigger

## Models

Held constant across all live studies (Studies 3, 4, 5); Studies 1–2 used earlier snapshots.

| Display | Provider | Requested ID (Daily Forecast + Sports) | Endpoint type |
|---|---|---|---|
| Claude | Anthropic | `claude-sonnet-4-6` | Family alias (Anthropic may reroute silently) |
| GPT-4o | OpenAI | `gpt-4o-2024-11-20` | **Date-pinned snapshot** (truly stable) |
| Gemini | Google | `gemini-2.5-flash` | Family alias (Google is known for silent updates) |

**Since 2026-07-01, every prediction record captures served-model metadata** (`prediction_served` + `justification_served` for Study 4; `prediction_served` for Study 5). Fields: `served_model`, `response_id`, `system_fingerprint` (OpenAI only — gold-standard for detecting silent updates; observed `fp_9a99658f3d` for GPT-4o on 2026-07-01), `input_tokens`, `output_tokens`, `served_at`.

New models can be added as additional entries in `study4/config.yaml` without disturbing historical data; filenames are `{model}_stocks_TICKER_DATE.json` so no collisions.

## Key results

**⚠️ READ OPEN THREAD #0 FIRST. Claude is absent from the live site — an active collection outage
means there are no current Claude figures at all.**

**Last TRUSTWORTHY snapshot — 2026-08-07 export (data_through 2026-08-05), 1d, rolling 30-day**:
- Claude: 81.7% hit rate (n=4,537), μ 0.78
- Gemini: 69.6% hit rate (n=4,494), μ 0.60
- GPT-4o: 50.0% hit rate (n=4,586), μ 0.37

(1w and 1m at that export: Claude 78.1%/84.1%, Gemini 71.7%/76.5%, GPT-4o 54.8%/59.7%.)

**Current export (2026-09-22, data_through 2026-09-21) — Gemini/GPT-4o valid, Claude ABSENT**:
- Claude: **no data.** `status: "insufficient_data"`, no n / hit rate / μ. Its last collection was
  2026-08-20, now outside the rolling 30-day window, so it has dropped off the site entirely.
  (The 87.7% artifact recorded here on 2026-09-02 is gone — the export degraded honestly by itself.)
- Gemini: 77.9%, μ 0.74, n=4,151 — valid
- GPT-4o: 55.2%, μ 0.43, n=4,158 — valid

Note Gemini and GPT-4o both IMPROVED over Aug–Sep (Gemini 69.6→77.9%, GPT-4o 50.0→55.2% since the
Aug 5 export). That is real movement in valid data and runs OPPOSITE to the Apr–Jul drift direction,
so it is worth a proper look once Claude is repaired — it bears directly on the training-recency
story, which predicts degradation over time, not improvement.

**Longitudinal drift** (Claude 1d hit rate over time — the most important finding to remember):
- Apr 17: 95.1% / μ 1.32 (slightly underconfident)
- May 21: 89.8% / μ 1.00 (perfectly calibrated at that instant)
- Jun 29: 80.2% / μ 0.74 (overconfident)
- Jul 15: 80.0% / Jul 31: 80.4% / Aug 5: 81.7% / μ 0.78 — **plateau confirmed over four months**
- After Aug 20: **no valid Claude data** (see Open thread #0). The drift series cannot be extended past 2026-08-20 until collection is fixed.

Gemini drifted ~9 pp; GPT-4o roughly flat around 50%. All three moved in the same direction, which **rules out a single-provider silent update as the sole cause**. **The market-volatility explanation is now REFUTED** (diagnostic run 2026-08-10, see Open thread #2): at matched stock-level volatility, calibration still decayed. Training-recency is the surviving explanation. Volatility does drive miscalibration cross-sectionally (high-vol stocks 6-18pp worse within every month) — it just does not account for the time trend.

**Study 5 Sports Outcomes (aggregate across 5 quantities)**:
- Claude: 90.4% hit rate (well-calibrated) — the only one hitting the 90% target on any study
- Gemini: 75.2% (slightly overconfident)
- GPT-4o: 75.9% (slightly overconfident)
- Same model ordering as Studies 1–4, replicated in a structurally non-financial domain.
- 180 of 184 games resolved; 4 postponed (BOS@NYY Jun 6, ATL@CHW Jun 11, DET@CLE Jun 14, SF@ATL Jun 18); listed explicitly on `sports.html`.

**Study 2 Backtest** (static, 18,832 predictions, 9 horizons):
- Aggregate "All Horizons" default view: Claude 69.7% / Gemini 77.6% / GPT-4o 45.5%.
- Individual horizons selectable.

**Study 3 Cross-Domain** (204 resolved):
- Claude 85.3% / Gemini 79.4% / GPT-4o 69.1% (90% CI aggregate).
- Domain-confidence inversion: models overconfident in equities/commodities, closer to calibrated in crypto/forex.

## Data sources and paths

- **Stocks** (Studies 1, 2, 3, 4): Yahoo Finance via `yfinance` (`fast_info.lastPrice` for reference; historical for actuals). Delisted tickers removed (2026-05-06): FI (Fiserv), HES (Hess), MMC (Marsh McLennan). Replacements: NXPI, FICO. Total = 200 in Study 4.
- **Crypto** (Study 3): CoinGecko free API. Rate-limited; 5 of 25 items were unresolved.
- **Forex** (Study 3): Yahoo Finance.
- **Weather** (Study 3): Open-Meteo archive.
- **Commodities** (Study 3): Yahoo Finance futures.
- **NBA** (Study 3): ESPN API — never returned completed status for the game window; 3 items permanently excluded.
- **MLB** (Study 5): MLB Stats API (`statsapi.mlb.com`, no auth). Provides schedule + boxscore + live feed with all five needed quantities (total_runs, total_strikeouts, total_home_runs, duration_min, attendance). 100% coverage on completed games verified on 2026-06-03 audit.

## Repository layout

```
overconfidence-experiment/
├── study1/            complete; scored/summary CSVs; visualization outputs
├── study2/            complete; 18,832 scored predictions
├── study3/            complete; 5 domains + NBA excluded
├── study4/            LIVE — daily automation, static website, data/ dir gitignored
│   ├── collect_predictions.py   Anthropic + OpenAI + Google; served-model capture in place
│   ├── fetch_actuals.py         yfinance for actuals
│   ├── score.py                 hit rate, ECE, mu, accuracy per model×domain×horizon
│   ├── export_data.py           writes website/data/*.json (gitignored — but committed via `git add -f` in workflow)
│   ├── config.yaml              200 stocks, 3 horizons, 3 models
│   └── website/                 static site sources
│       ├── generate_from_study2.py  → data/study2/rolling_index.json + items_list.json
│       ├── generate_from_study3.py  → data/study3/domains.json
│       └── generate_from_study5.py  → data/study5/sports.json
├── study5/            complete short-window MLB study
│   ├── collect_predictions.py   Batch prospective; served-model capture in place
│   ├── fetch_actuals.py         MLB Stats API
│   └── score.py                 5-quantity long-form scoring; norm-by-mean-actual
├── paper/             LaTeX PNAS + MS/INFORMS backups; both compile clean
├── sessions/          session-YYYY-MM-DD.md logs (also transcript-*.md auto-generated by hook)
└── .github/workflows/ 4 workflows (see above)
```

Paper edits formerly uncommitted on the laptop (author details, watermark off) were committed locally on the desktop 2026-11-04; see Open thread 8.

## Git remote sync state (2026-09-02; updated 2026-12-10)

- **2026-12-10:** local `main` rebased onto origin (was ahead 4 / behind 73) and now carries the 4
  older unpushed commits plus the weekly-batch commit. Nothing pushed. Note: 10 old session logs are
  still in origin's history; removing them needs a force-push (Daniel's call).

- **Branch: `main`, upstream: `origin/main`.**
- **Local is BEHIND origin by 132 commits** (auto-commits from daily workflows). This is normal and harmless — the workflows commit directly on origin. **The local checkout being behind does NOT mean the live site is stale**; verify site freshness against the live URL or `git show origin/main:study4/website/data/rolling_index.json`, never against the local working tree. (This tripped up a 2026-08-10 request that assumed the site had stopped updating.)
- **Pipeline commit health, full audit 2026-09-02** (108 weekdays, Apr 3 – Sep 1): collect 100/108,
  score 104/108, export 101/108. Every gap is in the Apr 3 – May 5 build-out period **except a single
  missed weekday, 2026-08-06** (undiagnosed one-off). Commit history is therefore NOT the thing to
  watch — the Claude outage below produced a perfect commit record while losing all its data.
- Uncommitted: `scripts/vol_drift_diagnostic.py`, `scripts/vol_drift_findings.md` (2026-08-10);
  `sessions/session-2026-09-02.md`; plus the long-standing `paper/*` modifications.
- **Locally uncommitted**: 4 modified files in `paper/`; new session logs `session-2026-07-07.md`, `session-2026-07-15.md`, and today's `session-2026-07-28.md`; a batch of `sessions/transcript-*.md` files auto-generated by the global Stop hook.
- **Do NOT push without Daniel's per-action confirmation** (rule added 2026-07-10). A fresh session picking this up should first `git fetch && git status` and decide with Daniel what to sync.
- Rule: `sessions/` and `*transcript*` are gitignored (per repo `.gitignore` template). They should never go to the public GitHub repo.

## API keys

Keys are held in the org's private key list and in the GitHub Actions secrets (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`); none are stored in this repo. Local runs read a gitignored `.env`.

OpenAI billing: auto-recharge on since 2026-06-03. Google (Gemini) is prepaid with no metered spend cap; it ran dry in late October 2026 and was topped up 2026-11-04. A spend cap and low-balance alert are still worth setting.

## Analysis decisions (with rationale)

- **90% CI hit rate is the primary card metric** on all pages, with μ and accuracy secondary. Chose 90% because it's the most intuitive and it directly matches the target (Well Calibrated iff hit rate ∈ [85%, 95%]).
- **μ = MEAD/MAD normalization**: For Study 5's non-financial quantities (which include zeros — total_home_runs can be 0), we normalize by **mean actual** instead of per-row actual. μ is invariant to that choice (numerator and denominator both scale). This is called out in `study4/website/generate_from_study5.py`.
- **"All Horizons" aggregate as the default view on Backtest**: shows all 18,832 predictions combined, with individual horizons still selectable. Reviewer-friendly.
- **NBA dropped from Cross-Domain** (was in Study 3 initially): ESPN API never returned completed status for the game window; predictions remained unresolved. Dropped from the site and Methodology.
- **Cross-Domain hero was rewritten to be neutral** (no "striking pattern" claim): let the data speak.
- **backtest.html and sports.html use "quantity"/"horizon" as x-axis** with metric tabs (μ / accuracy / hit rate). All charts have 95% CI error bars.
- **Postponed games kept in the Study 5 dataset** but excluded from scoring; listed explicitly under Data Coverage on `sports.html`. Reviewer-friendly and honest.

## Design changes (dated)

### 2026-12-10: Study 4 moves from daily to WEEKLY collection through provider batch APIs (v3)

**Decided by Daniel 2026-12-10, relayed by Ops: CTO as "Daniel says"**: weekly, batch APIs, 100 stocks,
keep the justification call. Reason: cost. Design and code owned here.

- **What it does now.** `study4/collect_predictions.py` (rewritten) opens one collection a week for the
  collection weekday in `config.yaml` `collection.weekday` (Wednesday), computed in **US Eastern time**,
  after 16:30 ET; a late run may open it up to 3 days late. Reference price = official yfinance close on
  that date (`auto_adjust=True`, same basis as `fetch_actuals.py`), or the latest earlier close if the
  market was shut, stored as `reference_close_date` and quoted in the prompt context ("as of <close
  date>"). Prediction requests for the whole panel go to each provider as one batch (Anthropic Message
  Batches; OpenAI Batch on `/v1/chat/completions`; Gemini Batch with a JSONL input file keyed by item).
  When a prediction batch is read, justification requests go as a second batch. Same model ids, prompts,
  `max_tokens` (1024 / 600; Gemini unset as before), so `PROMPT_VERSION` stays 2.0.0.
- **State.** Manifest per collection `study4/data/batches/<date>.json` (batch ids, phase, items,
  submitted/ended times). Item files `data/predictions/{model}_stocks_{sid}_{date}.json` gain
  `status` values `pending_prediction` / `pending_justification` (then `collected` or `failed`) plus
  `cadence`, `collection_mode`, `reference_close_date`, `reference_fetched_at`, `*_batch_id`,
  `*_submitted_at`, `*_received_at`, `*_attempts`, `attempt_errors`. `fetch_actuals.py` reads only
  `collected`, so pending files are invisible to scoring. Every run advances all open manifests:
  polls, reads, resubmits errored items (max 3 attempts per phase; 30 min backoff after a failed
  submission), submits justifications. Closes when nothing is pending or 72 h after opening.
- **Health gate.** Unchanged threshold (90% per model, do NOT loosen), now applied when a manifest
  closes; the run that closes it exits 1 if any model is below.
- **Panel.** `collection.item_limit: 100` = first 100 tickers in config order (S&P 100 block minus
  its last entry, MO). The other 100 keep their v2 history. BK and EA (both outside the panel) no
  longer price on yfinance.
- **Workflow.** `.github/workflows/daily_collect.yml` replaced by `weekly_collect.yml`: Wed 22:30 UTC
  (open + submit, then polls up to 200 min), Thu and Fri 14:00 UTC (finish anything open; opens only
  if Wednesday never fired). Concurrency group `study4-collect` prevents double submission. Manual
  dispatch defaults to advance-only. Score/export/deploy workflows unchanged (score still runs each
  weekday; it is free).
- **Date bug fixed in the same change.** v2 used `date.today()` on the UTC runner; GitHub fires crons
  5 to 14 h late, so after 00:00 UTC files got the next date and on 2026-11-28 a Friday run became
  "Saturday" and crashed (`KeyError 'financial'`, `config["weekend_collection"]["financial"]`; the
  key was `stocks`). Weekend logic and that key are gone; the date is Eastern.
- **Second v2 flaw removed.** v2 priced with `fast_info["lastPrice"]` at call time, but told the model
  it was the "closing price as of <date>"; with the 16:30 UTC cron (11:30 ET) firing at random times,
  that was sometimes intraday or next-day. Also EA kept "collecting" at a frozen $209.70 after it
  stopped trading (seen in 2026-11-11 and 2026-12-10 files). Worth a robustness check in any v2 analysis.
- **Rejected options.** Monthly (CTO advised against: 12 dates a year, 1d/1w calibration on one day a
  month). Dropping the justification call (Daniel kept it). Inline Gemini batches (no documented
  per-request key, so results could not be matched safely). Running the job until all batches end in
  one Actions run (batches can take up to 24 h; the Thu/Fri runs finish instead).
- **Cost (estimates, not billed figures).** v2 per weekday run, 200 stocks: Claude about $2.30 (CTO,
  from Anthropic console), Gemini about $2.70 to $3.60 (CTO, from billing history), GPT-4o about $1.40
  (CTO estimate from list price): about $145/month. v3, priced from the mean tokens recorded in
  recent v2 files (Claude 327 in/130 out predict, 226/531 justify; GPT-4o 294/104, 200/417) at list
  prices (Sonnet 4.6 $3/$15 per M from the claude-api skill table; GPT-4o $2.50/$10 per the CTO's
  reading of OpenAI's page) halved for batch: Claude about $0.58 a week, GPT-4o about $0.32. Gemini's
  recorded counts omit thinking tokens, so it is scaled from the CTO's billing figure ($2.70 to $3.60
  per 200-stock day): about $0.68 to $0.90 a week. Total about $1.60 to $1.80 a week, **about $7 to $8
  a month (about $85 to $95 a year)**, plus resubmissions. Estimate, not a bill. Check the
  provider consoles after the first two weekly runs.
- **Tests run 2026-12-10.** Offline dry runs with mock batch backends (`--dry-run --data-dir
  <scratch>`): full cycle with 5% and 20% simulated errors, rerun is a no-op, repeated submission
  failure ends in failed items and a tripped gate, Eastern due-date logic. Live one-request smoke
  test per provider: see Open thread -4. Requirements resolve on Python 3.11 (anthropic 1.3.0,
  openai 3.66.0, google-genai 2.34.0, tzdata added; google-genai floor raised to 2.0.0).
- **Analysis consequence.** v2 and v3 differ in cadence, panel, reference price and API path. Treat
  2026-12-10 as a design break: report v3 separately or with a v2/v3 indicator, and check v2 results
  hold on the 100-stock panel. The website's 30-day rolling window now holds 4 or 5 collection dates.

## Publishing intent (unresolved with Daniel)

Daniel wants a short PNAS-format report. My honest assessment (given 2026-07-15):
- Current data probably supports a submission but Study 3 domain n (5 for commodities, 8 for forex) and the model-version-alias issue will be flagged in review.
- Direct-submission acceptance estimate: 15–25% as is; 30–45% with a mechanism study added.
- Recommended two-track: preprint on arXiv/SSRN now to claim priority + a polished PNAS submission with the mechanism study added over the next 2–3 months.

**Mechanism study not yet started.** Design agreed with Daniel: 4-condition factorial (Baseline / Known-Unknowns / Frequency framing / Consider-the-opposite) × 3 models × 50 stock items. Within-item, counterbalanced. Pre-registered on OSF before launch. Cost estimate ~$50–80 in API calls. This is the highest-leverage next research move.

## Known collaborators (from published record — durable facts)

Daniel Walters' academic coauthors, from the papers we discussed while building `researcher.html`:
- **Philip Fernbach** — Univ. of Colorado Boulder Leeds School of Business (PNAS 2021 "Investor Memory..."; MS 2017 "Known Unknowns")
- **Craig R. Fox** — UCLA Anderson (MS 2017; Psychological Review 2024 "Unified Tradeoff Model")
- **Steven A. Sloman** — Brown University Cognitive Science (MS 2017)
- **Marc Scholten** — ISPA-IU / Lisbon (Psych Review 2024)
- **Daniel Read** — Warwick Business School (Psych Review 2024)
- **Klaus Wertenbroch** — INSEAD (JMR 2023 "Intransitivity of Consumer Preferences for Privacy")
- **Geoff Tomaino** — Emory Goizueta / previously INSEAD (JMR 2023)
- **Hal E. Hershfield** — UCLA Anderson (JCR 2020 "Consumers Make Different Inferences...")

## Open threads (must not be lost)

-4. **Weekly batch redesign (2026-12-10): committed locally, NOT pushed.** Needs Daniel's direct
   go-word to push (it also carries the 4 older local commits: STATE, vol-drift scripts, paper
   details, sessions/ gitignore). After the push the daily workflow stops and the first weekly run is
   Wed 2026-12-16 22:30 UTC. Before then: **Gemini prepaid credit is still empty** (balance about -$1
   on 12-10; CTO showed Daniel the Buy credits page) and Anthropic credit was $19.29 with a low-balance
   warning. If Gemini is not topped up, its batch submissions fail, its items fail after 3 tries and
   the gate trips. **Live smoke test 12-10** (one AAPL request per phase, scratch folder, nothing
   committed): Claude batch OK (prediction 101 s, justification 121 s, parsed and matched by
   custom_id); GPT-4o batch OK (20 s each). **Gemini NOT verified live**: the submission returned 402
   RESOURCE_EXHAUSTED (prepaid credits depleted), so its JSONL upload, key echo and result parsing
   have only been exercised offline. After the top-up, watch the first Gemini batch closely. On 12-17 check `study4/data/batches/2026-12-16.json` (`closed`, `counts`) and one
   item file per model. Do not dispatch extra collection runs off schedule (CTO rule 12-10).

-3. ~~**GEMINI DOWN — prepayment credits depleted**~~ **RESOLVED 2026-11-04.** Found 2026-11-03
   (`402 RESOURCE_EXHAUSTED` on 10-30 and 11-02). Daniel topped up on 2026-11-04; the 11-04 Daily
   Collect run (fired manually at 21:06 UTC on his go-word, after the close) came back **green**:
   Claude 199/200, GPT-4o 198/200, Gemini 199/200 collected. First green collect since 2026-09-22.
   Still open: no metered spend cap or low-balance alert on the Google project (Daniel's step).

-2. **RESOLVED 2026-11-04: the 2026-11-03 collect run did fire, 5h22m late** (schedule event at
   21:52 UTC instead of 16:30; Daily Score likewise at 23:00 UTC). GitHub delayed, not dropped,
   the scheduled runs. 21:52 UTC is after the US close so the reference price was still a close.
   **Watch item: GitHub cron is slipping ~5 h on this repo.** 11-03 collect fired 21:52 UTC;
   11-04 collect never fired by 21:06 UTC (run done manually); 11-04 score fired 23:24 UTC instead
   of 18:00. **Risk:** `collect_predictions.py:461` sets `run_date = date.today()` on a UTC runner,
   so a cron that slips past 00:00 UTC would label the run with the NEXT date while using the
   previous close as reference, and the real next-day run would then skip those files as already
   collected. Recommended fix (not yet staged): derive run_date from America/New_York, or have the
   workflow pass `--date` computed in US/Eastern. Also consider a second cron entry (e.g. 17:30 UTC)
   as a retry; the skip-if-collected logic makes a double fire harmless.

-1b. **Separate Claude gap, 2026-10-30 only:** `400 invalid_request_error: You have reached your
   specified API usage limits. You will regain access on 2026-11-01.` An Anthropic monthly usage
   cap, unrelated to the httpx2 bug. Reset 11-01. So 10-30 has no Claude data for a second,
   independent reason. If this recurs, the cap needs raising.

-1. **🔴🔴 FULL PIPELINE DOWN — no data for ANY model since 2026-09-23. I caused this.**
   Found 2026-10-16. **Top priority, above thread #0.**
   - **Cause:** commit `620ff467e` (pushed 2026-09-23) pinned all ten dependencies to exact
     versions resolved on a local **Python 3.12** box. CI runs **Python 3.11**; numpy 2.5.x
     requires >=3.12, so `pip install -r study4/requirements.txt` fails with
     `No matching distribution found for numpy==2.5.2`. The collection step never runs, no files
     are written, and the `if: always()` commit step finds nothing to commit — which is why the
     repo looks frozen rather than erroring. Daily Collect + Daily Score red every weekday since;
     Export + Deploy skipped.
   - **Damage: 18 weekdays, all three models** (2026-09-23 .. 2026-10-16), ~32,000 predictions.
     Worse than the Claude-only outage it was fixing. Gemini and GPT-4o had been healthy for six
     months and went down with it.
   - **RESOLVED 2026-10-29 19:05 CT: `d6fe0dc6c` PUSHED.** Keeps `anthropic==1.3.0` exact;
     the other nine are floors with major-version ceilings. **CI install step verified green**
     (Daily Score run 40976993002, triggered via `workflow_dispatch`: `Install dependencies` →
     success, the step that had failed every weekday for five weeks).
   - **Final damage: 27 weekdays all three models** (2026-09-23 .. 2026-10-29, ~48,400 predictions);
     **50 weekdays Claude** (2026-08-21 .. 2026-10-29, ~29,900 predictions).
   - **VERIFIED IN PRODUCTION 2026-11-03: Claude is collecting again.**
     `claude_stocks_AAPL_2026-11-02.json` → `"status": "collected"`. The `_make_anthropic_client`
     httpx2 path works against the live API. Score/Export/Deploy green on 10-30 and 11-02; the
     site is updating again (`data_through 2026-10-30`). **Thread -1 and thread 0 are CLOSED.**
     Two new, separate problems took their place — see threads -3 and -2 below.
   - **The five-week duration was the unpushed commit, not the code.** The fix was finished and
     verified 2026-10-16 and then sat 13 days. The same thing happened to the first fix (committed
     2026-09-02, pushed 2026-09-23, 21 days). **Twice. When a staged fix is the only thing
     stopping active data loss, lead with that in one line and say nothing else until it is
     pushed — do not file it alongside routine pending items.**
   - **Verification pattern that works here (reuse it):** to prove a requirements/install change
     in CI without touching the data protocol, trigger **Daily Score** via `workflow_dispatch`. It
     installs the same `study4/requirements.txt` on the same Python 3.11 but makes no API calls and
     writes no prediction files. Do NOT manually trigger Daily Collect: it would write an
     off-schedule observation (the series is collected at 16:30 UTC daily) into a longitudinal
     study.
   - **LESSONS — do not repeat:**
     (a) **Verify against the CI interpreter, not the local one.** The client fix was tested
     properly (live API call); the environment it had to install into was not. The dry-run command
     is now recorded in a comment at the top of `requirements.txt`.
     (b) **Pin narrowly.** Only the package that actually broke anything needs an exact pin.
     Pinning all ten turned a one-package bug into a ten-package blast radius.
     (c) **A push is not a fix until a production run has been observed.** `620ff467e` was
     reported as done on the strength of local tests; nobody looked at the 16:30 UTC run.
     (d) **The per-model health gate cannot catch this class of failure** — it lives inside the
     collector, and the collector never starts. An install failure shows up only as a red
     workflow run, so external alerting is the only signal. The Telegram alert was offered on
     2026-09-23 and not built; that is why three weeks of red runs went unnoticed.

0. **🔴 ACTIVE OUTAGE — Claude collection has produced no usable data since 2026-08-21.** Found
   2026-09-02. **This is the top priority; nothing else in this file matters until it is fixed.**
   - **STATUS 2026-09-23 09:05 CT: FIX PUSHED** as `620ff467e` on Daniel's go-word. Verified on
     `origin/main` (`requirements.txt` now pins `anthropic==1.3.0`; `_make_anthropic_client` +
     `MIN_SUCCESS_RATE` present in the collector). The outage ran 2026-08-21 .. 2026-09-22 because
     the fix sat committed-but-unpushed from 2026-09-02 awaiting the go-word.
   - **IT DID NOT WORK. See thread #-1 below — that push broke the whole pipeline.** The Claude
     client fix in `620ff467e` was correct and is still in place, but the `requirements.txt` pins
     shipped alongside it made `pip install` fail in CI, so the collector never started.
   - Deliberately did NOT trigger the workflow manually to test early: `daily_collect.yml` has
     `workflow_dispatch`, but running before the 16:30 UTC US-market close would capture an intraday
     reference price instead of a close, which would corrupt that day's protocol. Wait for the
     schedule.
   - **Damage as of 2026-09-23: 22 collection days lost** (2026-08-21 .. 2026-09-21), ~13,100
     predictions. Claude's last good collection date is **2026-08-20**.
   - **Claude has now aged out of the rolling 30-day window entirely.** `rolling_index.json` carries
     only `status: "insufficient_data"` for claude - no n, no hit rate, no mu - and the site shows no
     Claude card. (The misleading 87.7% artifact noted below is therefore gone; the export degraded
     honestly on its own.) Claude will not reappear on the site until ~30 days after collection
     resumes.
   - **Historical Claude data is intact**: 2026-04-08 .. 2026-08-20, 93 weekdays. The drift finding
     and the volatility diagnostic both still stand. Only the continuation is lost.
   - **Symptom:** `collect_predictions.py` runs and writes its normal 199 files/day, but every
     Anthropic call fails. Records land with `"status": "failed"`, `"horizons": null`. `score.py`
     skips them, so Claude silently vanishes from `scored.csv`. Workflows stay green throughout.
   - **Error** (identical on every Claude file since 2026-08-21):
     `Invalid http_client argument; Expected an instance of httpx2.Client but got <class 'httpx.Client'>`
   - **Root cause:** `study4/requirements.txt` pins `anthropic>=0.50.0` with **no upper bound**. CI
     does a fresh `pip install` on `ubuntu-latest` each run and picked up an SDK release around
     2026-08-21 that migrated to `httpx2`. `study4/collect_predictions.py:229-232` passes
     `http_client=_make_httpx()` → `httpx.Client(verify=False)` (defined at line 37-38). The new SDK
     rejects it. Only Anthropic takes that kwarg, which is why Gemini/GPT-4o are untouched
     (198-199/day throughout).
   - **Damage:** 8 weekdays lost — Aug 21, 24, 25, 26, 27, 28, 31, Sep 1 — ≈4,800 Claude predictions
     across 3 horizons. **NOT backfillable.** This is a prospective longitudinal study; re-running
     those prompts today would not be a valid Aug-21 forecast. Do not attempt it.
   - **Recommended fix** (staged, NOT pushed — needs Daniel's "make it so" per the 2026-07-10 gate):
     drop `http_client=` from the Anthropic client when running in CI. The `verify=False` client
     exists only for the **Tulane corporate proxy on Daniel's machine**; `ubuntu-latest` has no such
     proxy and does not need it. Keep it for local runs. Additionally pin every entry in
     `requirements.txt` so an unpinned upstream release cannot break the study again.
   - **Also add a failure alarm.** This ran dead 8 weekdays with zero signal. Make `daily_collect.yml`
     fail or notify when any model's per-run success rate drops below ~90%. Without this, the same
     class of bug recurs undetected.
   - **Then:** re-export so the site stops publishing the corrupted Claude number, and consider
     marking the Aug 21 – (fix date) window explicitly as a data gap on `about.html`.

1. Collector secrets: local runs read a gitignored `.env`; CI reads repository secrets. Keep them in step when a key is rotated.
2. ~~**Claude calibration drift diagnostic never run**~~ **CLOSED 2026-08-10.** Run without yfinance — realized returns computed from the same price series the predictions are scored against (`scored.csv`), so the vol measure is exactly aligned with the calibration measure. **Answer: the market-vol-regime hypothesis is refuted.** Volatility drives miscalibration cross-sectionally (high-vol stocks 6-18pp worse in every month, all models) but does NOT explain the drift: at matched within-tercile volatility, calibration still decayed (Claude high-vol tercile May 2.429% vol/79.8% hit vs July 2.460% vol/71.5% hit; low-vol tercile Aug 0.993% vol/93.4% hit vs Apr 1.077% vol/96.2% hit). Points to training-recency, not market regime. Do NOT use the aggregate trailing-vol correlation (-0.94) — vol and time are collinear (r=+0.86) and it is confounded. Secondary finding: Claude's low-vs-high vol gap widened 6.5pp (Apr) → 15-16pp (Jul), i.e. its intervals stopped widening for volatile stocks; Gemini/GPT-4o gaps were already wide and moved much less. Script: `scripts/vol_drift_diagnostic.py`; write-up: `scripts/vol_drift_findings.md` (both uncommitted).
3. **Mechanism study**: designed on paper, not built. See "Publishing intent" above.
4. **Preprint draft**: not started. Daniel expressed interest in a short PNAS-format piece.
5. **Study 5 postponed games**: 4 games never resolved; if MLB reschedules them, we could backfill actuals. Not worth doing.
6. ~~**Study 4 3-month check** on whether the Claude drift is genuinely plateaued~~ **ANSWERED 2026-08-10: yes, plateaued.** Jun 29 80.2% → Jul 15 80.0% → Jul 31 80.4% → Aug 5 81.7% (mu 0.74 → 0.78). Four months of data; no further decline, slight uptick. Note the Aug figures rest on ~3 trading days so far — treat the uptick as provisional.
7. **May 22 Daily Collect cancellation** never diagnosed — a single one-off after the retry fix; likely a Gemini/OpenAI transient. If any repeat, worth investigating.
8. ~~**`paper/*` uncommitted changes**~~ **RESOLVED 2026-11-04.** They were intentional: author name,
   Tulane affiliation and email filled in (`main.tex`), abstract un-bolded and draft watermark off
   (`pnas-new.cls`), PDFs recompiled. Committed locally on the desktop with the vol-drift scripts
   (threads 2 and 8). Not yet pushed.

## Precise next step for a fresh session

**As of 2026-12-10 (supersedes the older list below):** (1) `date`; (2) if Daniel has said "make it
so" for the push, `git fetch`, rebase local `main` onto origin, re-check no keys or session files are
tracked, push; (3) confirm Gemini credit; (4) after Wed 2026-12-16 22:30 UTC plus a day, read the
2026-12-16 manifest and item files (Open thread -4).

Older list (2026-09-02):

1. **Run `date` first** (global time-check rule). This session was woken 2026-08-10, sat dormant three
   weeks, and resumed 2026-09-02 - a stale date assumption here would misfile everything.
2. **Check whether Open thread #0 (the Claude outage) is still live** before anything else:
   `git fetch && git show origin/main:study4/data/predictions/claude_stocks_AAPL_<recent-weekday>.json | grep '"status"'`
   If it still reads `"failed"`, the study is still losing Claude data every day. Checking commit
   history or workflow status is NOT sufficient - both look healthy while it is broken.
3. Fix it, then get Daniel's "make it so" to push (exact fix in thread #0). Nothing else in this
   project is worth doing while the primary model is dark.
4. Read `sessions/session-2026-09-02.md` (the outage) and `session-2026-08-10.md` (the vol diagnostic).
5. Then, among the remaining Open Threads: (a) mechanism study, (b) preprint draft, (c) the August
   Gemini/GPT-4o improvement noted under Key results.
6. Only push to origin/main with Daniel's per-action confirmation (rule 2026-07-10).

---
