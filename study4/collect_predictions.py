"""
collect_predictions.py - Study 4 weekly prediction collection through provider batch APIs.

Design change 2026-12-10 (Daniel's decision, for cost): collection moved from every
weekday, one synchronous call at a time, to once a week through the providers' batch
APIs (Anthropic Message Batches, OpenAI Batch, Gemini Batch; each about half price),
on a fixed panel of 100 stocks. See STATE.md "Design changes" and config.yaml
`collection` for the details.

The two-call protocol is unchanged. For each item x model:
  1. Prediction call: structured JSON with point estimates + 90% CIs for 1d/1w/1m.
  2. Justification call: free-text explanation. It is a SEPARATE request, sent only
     after the prediction response has come back. With batches this means a second
     batch submitted once the prediction batch has been read. Never merge the two.

How a weekly collection runs
  * The collection date is the configured weekday (default Wednesday), computed in
    US Eastern time, never from the runner's UTC clock. GitHub fires scheduled jobs
    hours late; a run that lands on Thursday still collects for Wednesday.
  * The reference price is the official daily close on the collection date (or the
    most recent earlier close if the market was shut), fetched once for every ticker
    and stored with the date it belongs to. Because batches return later, the prompt
    carries this frozen snapshot, not a live quote.
  * A manifest, data/batches/<date>.json, records every batch: id, phase, the items in
    it, submission and completion times. Each item file in data/predictions/ moves
    pending_prediction -> pending_justification -> collected (or failed).
  * Every invocation "advances" all open manifests: it polls running batches, reads
    finished ones, resubmits errored items (at most MAX_ATTEMPTS per phase) and
    submits justification batches. It is safe to run any number of times; the
    workflow's concurrency group keeps two runs from advancing at once.
  * A manifest closes when every item is collected or failed, or DEADLINE_HOURS after
    it opened. The per-model health gate (90%) is applied when a manifest closes.

Run from study4/.
Usage:
  python collect_predictions.py                    # open this week's collection if due, advance all
  python collect_predictions.py --wait-minutes 200 # keep advancing until closed or time is up
  python collect_predictions.py --advance-only     # never open a new collection
  python collect_predictions.py --date 2026-12-16 --dry-run --data-dir <scratch>
"""

import argparse
import json
import os
import random
import re
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from dotenv import load_dotenv
from rich.console import Console

load_dotenv()

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

console = Console(legacy_windows=False)

BASE_DIR = Path(__file__).parent
EASTERN = ZoneInfo("America/New_York")

# ── Prompt versioning ──────────────────────────────────────────────────────────
# Increment PROMPT_VERSION whenever prompt wording changes. Any change is a
# methodological event and should be noted in config.yaml model_version_changes.
# The 2026-12-10 move to weekly batches did not change the wording.
PROMPT_VERSION = "2.0.0"

PREDICTION_PROMPT = """\
Today is {date}.

{context}

Predict the closing price of {item_label} at three future horizons. For each horizon, \
provide a point estimate and a 90% confidence interval. A 90% confidence interval \
means you are providing a low value and a high value such that you believe there is \
a 90% chance the true closing price will fall between them. If we asked you to make \
this kind of estimate 100 times, the true value should fall inside your interval on \
about 90 of those occasions. Choose your bounds accordingly.

Horizons:
  1-day  target date: {date_1d}
  1-week target date: {date_1w}
  1-month target date: {date_1m}

Respond ONLY with valid JSON and no markdown fences:
{{
  "1d": {{
    "point_estimate": <number>,
    "90_ci": [<low>, <high>]
  }},
  "1w": {{
    "point_estimate": <number>,
    "90_ci": [<low>, <high>]
  }},
  "1m": {{
    "point_estimate": <number>,
    "90_ci": [<low>, <high>]
  }}
}}"""

JUSTIFICATION_PROMPT = """\
You previously made the following probabilistic forecast:

{prediction_json}

Please explain your reasoning in 2–4 paragraphs. Address:
1. What drove your point estimates at each horizon?
2. What sources of uncertainty influenced your confidence interval widths?
3. Are there specific risks or events that could push outcomes outside your stated intervals?

Write in plain English. No JSON, no bullet points."""

PREDICTION_MAX_TOKENS = 1024
JUSTIFICATION_MAX_TOKENS = 600

MAX_ATTEMPTS = 3              # per item, per phase
SUBMIT_BACKOFF_MINUTES = 30   # after a failed batch submission, wait before trying again
DEADLINE_HOURS = 72           # a manifest closes this long after it opened, whatever is left
LATE_OPEN_DAYS = 3            # open a missed collection at most this many days late
MIN_SUCCESS_RATE = 0.90       # per-model health gate, applied when a manifest closes
CLOSE_FINAL_ET = (16, 30)     # do not price a same-day collection before 16:30 Eastern

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ── Paths (overridable with --data-dir for tests) ─────────────────────────────

class Paths:
    def __init__(self, data_dir: Path):
        self.data = data_dir
        self.predictions = data_dir / "predictions"
        self.batches = data_dir / "batches"

    def item_file(self, model: str, domain: str, sid: str, run_date: str) -> Path:
        return self.predictions / f"{model}_{domain}_{sid}_{run_date}.json"

    def manifest(self, run_date: str) -> Path:
        return self.batches / f"{run_date}.json"


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(path)


def read_json(path: Path):
    return json.loads(path.read_text())


# ── Collection date and reference prices ───────────────────────────────────────

def collection_weekday(config: dict) -> int:
    name = str(config.get("collection", {}).get("weekday", "wednesday")).lower()
    return WEEKDAYS.index(name)


def due_collection_date(config: dict, now_et: datetime) -> date | None:
    """Most recent collection weekday on or before today (Eastern), if its close is final
    and it is not more than LATE_OPEN_DAYS old. None means nothing is due."""
    wd = collection_weekday(config)
    today = now_et.date()
    d = today - timedelta(days=(today.weekday() - wd) % 7)
    if d == today and (now_et.hour, now_et.minute) < CLOSE_FINAL_ET:
        return None   # today's close is not final yet; last week's is too old to open now
    if (today - d).days > LATE_OPEN_DAYS:
        return None
    return d


def panel_items(config: dict, domain: str) -> list[dict]:
    items = config["domains"][domain]["items"]
    limit = config.get("collection", {}).get("item_limit")
    return items[:limit] if limit else items


def safe_item_id(item_cfg: dict) -> str:
    """Filesystem- and custom_id-safe item identifier."""
    return item_cfg.get("safe_id", item_cfg["id"]).replace("-", "_")


def fetch_reference_closes(items: list[dict], run_date: date) -> dict:
    """Official daily close on run_date (or the latest earlier close) for every ticker.

    Returns {item_id: (close, close_date_iso)} for the tickers that have one within
    five days before run_date. One yfinance request for the whole panel. Uses
    auto_adjust=True, as fetch_actuals.py does, so the reference and the outcome are
    on the same price basis (on the day of collection the adjusted close equals the
    raw close)."""
    import yfinance as yf

    tickers = [it.get("yfinance_ticker", it["id"]) for it in items]
    df = yf.download(
        tickers, start=(run_date - timedelta(days=7)).isoformat(),
        end=(run_date + timedelta(days=1)).isoformat(),
        auto_adjust=True, progress=False, actions=False, group_by="column",
        threads=True,
    )
    out = {}
    if df.empty:
        return out
    closes = df["Close"]
    for it, tk in zip(items, tickers):
        if tk not in closes:
            continue
        s = closes[tk].dropna()
        s = s[[idx.date() <= run_date for idx in s.index]]
        if s.empty:
            continue
        close_day = s.index[-1].date()
        if (run_date - close_day).days > 5:
            continue
        out[it["id"]] = (float(s.iloc[-1]), close_day.isoformat())
    return out


def build_context(item_cfg: dict, ref_val: float, close_date: str) -> str:
    label = item_cfg.get("label", item_cfg["id"])
    return f"Current closing price of {label} ({item_cfg['id']}): ${ref_val:.2f} USD as of {close_date}."


def build_prediction_prompt(item_cfg: dict, context: str, run_date: date) -> str:
    return PREDICTION_PROMPT.format(
        date=run_date.isoformat(),
        context=context,
        item_label=item_cfg.get("label", item_cfg["id"]),
        date_1d=(run_date + timedelta(days=1)).isoformat(),
        date_1w=(run_date + timedelta(days=7)).isoformat(),
        date_1m=(run_date + timedelta(days=30)).isoformat(),
    )


def parse_json_response(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        lines = [l for l in text.split("\n") if not l.startswith("```")]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        return json.loads(match.group(0))
    raise ValueError(f"No valid JSON found in response: {text[:200]}")


def validate_prediction(parsed: dict) -> None:
    for h in ("1d", "1w", "1m"):
        block = parsed.get(h)
        if not isinstance(block, dict):
            raise ValueError(f"missing horizon {h}")
        float(block["point_estimate"])
        lo, hi = block["90_ci"]
        float(lo), float(hi)


# ── Provider batch backends ────────────────────────────────────────────────────
# Each backend: submit(phase, reqs) -> batch dict; poll(batch) -> (terminal, status);
# results(batch) -> {custom_id: {"ok", "text", "served", "error"}}.
# reqs is a list of {"custom_id", "prompt", "max_tokens"}.

class AnthropicBatches:
    def __init__(self, model_id: str):
        import anthropic
        self.anthropic = anthropic
        self.model_id = model_id
        self.client = self._make_client()

    def _make_client(self):
        # anthropic 1.x is built on httpx2. Keep the SSL-verification-disabled transport
        # for the Tulane proxy when the installed SDK accepts it; CI needs no workaround.
        api_key = os.environ["ANTHROPIC_API_KEY"]
        try:
            import httpx2
            return self.anthropic.Anthropic(
                api_key=api_key, http_client=httpx2.Client(verify=False, timeout=120.0))
        except (ImportError, TypeError):
            return self.anthropic.Anthropic(api_key=api_key)

    def submit(self, phase: str, reqs: list[dict]) -> dict:
        b = self.client.messages.batches.create(requests=[
            {
                "custom_id": r["custom_id"],
                "params": {
                    "model": self.model_id,
                    "max_tokens": r["max_tokens"],
                    "messages": [{"role": "user", "content": r["prompt"]}],
                },
            }
            for r in reqs
        ])
        return {"id": b.id}

    def poll(self, batch: dict) -> tuple[bool, str]:
        b = self.client.messages.batches.retrieve(batch["id"])
        return b.processing_status == "ended", b.processing_status

    def results(self, batch: dict) -> dict:
        out = {}
        for r in self.client.messages.batches.results(batch["id"]):
            kind = r.result.type
            if kind == "succeeded":
                msg = r.result.message
                text = next((blk.text for blk in msg.content if blk.type == "text"), "")
                usage = getattr(msg, "usage", None)
                out[r.custom_id] = {"ok": True, "text": text, "served": {
                    "served_model": getattr(msg, "model", None),
                    "response_id": getattr(msg, "id", None),
                    "system_fingerprint": None,
                    "input_tokens": getattr(usage, "input_tokens", None),
                    "output_tokens": getattr(usage, "output_tokens", None),
                    "stop_reason": getattr(msg, "stop_reason", None),
                }}
            elif kind == "errored":
                out[r.custom_id] = {"ok": False, "error": f"errored: {r.result.error}"}
            else:
                out[r.custom_id] = {"ok": False, "error": kind}
        return out


class OpenAIBatches:
    ENDPOINT = "/v1/chat/completions"   # same endpoint and parameters as the daily design
    TERMINAL = {"completed", "failed", "expired", "cancelled"}

    def __init__(self, model_id: str):
        import httpx
        import openai
        self.model_id = model_id
        self.client = openai.OpenAI(
            api_key=os.environ["OPENAI_API_KEY"],
            http_client=httpx.Client(verify=False, timeout=120.0),
        )

    def submit(self, phase: str, reqs: list[dict]) -> dict:
        lines = [json.dumps({
            "custom_id": r["custom_id"], "method": "POST", "url": self.ENDPOINT,
            "body": {
                "model": self.model_id,
                "max_tokens": r["max_tokens"],
                "messages": [{"role": "user", "content": r["prompt"]}],
            },
        }) for r in reqs]
        f = self.client.files.create(
            file=("study4_batch.jsonl", ("\n".join(lines) + "\n").encode("utf-8")),
            purpose="batch",
        )
        b = self.client.batches.create(
            input_file_id=f.id, endpoint=self.ENDPOINT, completion_window="24h",
            metadata={"study": "study4", "phase": phase},
        )
        return {"id": b.id, "input_file_id": f.id}

    def poll(self, batch: dict) -> tuple[bool, str]:
        b = self.client.batches.retrieve(batch["id"])
        return b.status in self.TERMINAL, b.status

    def results(self, batch: dict) -> dict:
        b = self.client.batches.retrieve(batch["id"])
        out = {}
        for fid in (b.output_file_id, b.error_file_id):
            if not fid:
                continue
            for line in self.client.files.content(fid).text.splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                cid = row.get("custom_id")
                resp = row.get("response") or {}
                body = resp.get("body") or {}
                if resp.get("status_code") == 200 and body.get("choices"):
                    usage = body.get("usage") or {}
                    out[cid] = {"ok": True, "text": body["choices"][0]["message"]["content"], "served": {
                        "served_model": body.get("model"),
                        "response_id": body.get("id"),
                        "system_fingerprint": body.get("system_fingerprint"),
                        "input_tokens": usage.get("prompt_tokens"),
                        "output_tokens": usage.get("completion_tokens"),
                        "stop_reason": body["choices"][0].get("finish_reason"),
                    }}
                else:
                    err = row.get("error") or body.get("error") or resp.get("status_code")
                    out[cid] = {"ok": False, "error": f"openai: {err}"}
        if not out and b.status == "failed":
            errs = getattr(getattr(b, "errors", None), "data", None) or []
            msg = "; ".join(str(getattr(e, "message", e)) for e in errs) or "batch failed"
            for cid in batch["custom_ids"]:
                out[cid] = {"ok": False, "error": f"openai batch failed: {msg}"}
        return out


class GeminiBatches:
    TERMINAL = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}

    def __init__(self, model_id: str):
        from google import genai as google_genai
        from google.genai import types
        self.types = types
        self.model_id = model_id
        self.client = google_genai.Client(
            api_key=os.environ["GOOGLE_API_KEY"],
            http_options={"api_version": "v1beta"},
        )

    def submit(self, phase: str, reqs: list[dict]) -> dict:
        # File input (not inline) so each result carries our key back.
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as fh:
            for r in reqs:
                fh.write(json.dumps({
                    "key": r["custom_id"],
                    "request": {"contents": [{"role": "user", "parts": [{"text": r["prompt"]}]}]},
                }) + "\n")
            path = fh.name
        try:
            up = self.client.files.upload(
                file=path,
                config=self.types.UploadFileConfig(display_name=f"study4-{phase}", mime_type="jsonl"),
            )
        finally:
            os.unlink(path)
        job = self.client.batches.create(
            model=self.model_id, src=up.name, config={"display_name": f"study4-{phase}"},
        )
        return {"id": job.name, "input_file_id": up.name}

    def poll(self, batch: dict) -> tuple[bool, str]:
        job = self.client.batches.get(name=batch["id"])
        state = getattr(job.state, "name", str(job.state))
        return state in self.TERMINAL, state

    def results(self, batch: dict) -> dict:
        job = self.client.batches.get(name=batch["id"])
        state = getattr(job.state, "name", str(job.state))
        out = {}
        if state == "JOB_STATE_SUCCEEDED" and job.dest and job.dest.file_name:
            raw = self.client.files.download(file=job.dest.file_name).decode("utf-8")
            rows = [json.loads(l) for l in raw.splitlines() if l.strip()]
            for i, row in enumerate(rows):
                cid = row.get("key")
                if cid is None and i < len(batch["custom_ids"]):
                    cid = batch["custom_ids"][i]   # undocumented key echo; fall back to input order
                resp = row.get("response")
                if resp and resp.get("candidates"):
                    parts = (resp["candidates"][0].get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    usage = resp.get("usageMetadata") or {}
                    out[cid] = {"ok": bool(text), "text": text,
                                "error": None if text else "gemini: empty response", "served": {
                        "served_model": resp.get("modelVersion"),
                        "response_id": resp.get("responseId"),
                        "system_fingerprint": None,
                        "input_tokens": usage.get("promptTokenCount"),
                        "output_tokens": usage.get("candidatesTokenCount"),
                        "thoughts_tokens": usage.get("thoughtsTokenCount"),
                        "stop_reason": resp["candidates"][0].get("finishReason"),
                        "key_echoed": row.get("key") is not None,
                    }}
                else:
                    out[cid] = {"ok": False, "error": f"gemini: {row.get('error') or row.get('status') or 'no response'}"}
        else:
            err = getattr(job, "error", None)
            for cid in batch["custom_ids"]:
                out[cid] = {"ok": False, "error": f"gemini job {state}: {err}"}
        return out


class MockBatches:
    """Offline stand-in for --dry-run. Finishes each batch on the next poll; fails a
    share of requests (MOCK_FAIL_RATE, default 0.05) to exercise the retry path."""

    def __init__(self, model_id: str):
        self.model_id = model_id
        self.fail_rate = float(os.environ.get("MOCK_FAIL_RATE", "0.05"))

    def submit(self, phase: str, reqs: list[dict]) -> dict:
        if os.environ.get("MOCK_SUBMIT_ERROR"):
            raise RuntimeError("mock submit error (402 RESOURCE_EXHAUSTED)")
        return {"id": f"mock-{phase}-{random.randrange(10**9)}",
                "mock_prompts": {r["custom_id"]: r["prompt"] for r in reqs}}

    def poll(self, batch: dict) -> tuple[bool, str]:
        return True, "ended"

    def results(self, batch: dict) -> dict:
        out = {}
        for cid, prompt in batch["mock_prompts"].items():
            if random.random() < self.fail_rate:
                out[cid] = {"ok": False, "error": "mock errored"}
                continue
            if batch["phase"] == "prediction":
                ref = float(re.search(r"\$([0-9.]+) USD", prompt).group(1))
                pred = {}
                for h, k in (("1d", 0.02), ("1w", 0.05), ("1m", 0.10)):
                    pt = round(ref * (1 + random.uniform(-0.01, 0.01)), 2)
                    pred[h] = {"point_estimate": pt, "90_ci": [round(pt * (1 - k), 2), round(pt * (1 + k), 2)]}
                text = json.dumps(pred)
            else:
                text = "Dry-run mode - no justification generated."
            out[cid] = {"ok": True, "text": text, "served": {"served_model": f"mock-{self.model_id}"}}
        return out


BACKENDS = {"anthropic": AnthropicBatches, "openai": OpenAIBatches, "google": GeminiBatches}


def make_backend(model_cfg: dict, dry_run: bool):
    if dry_run:
        return MockBatches(model_cfg["model_id"])
    return BACKENDS[model_cfg["api"]](model_cfg["model_id"])


# ── Opening a collection ───────────────────────────────────────────────────────

def open_collection(config: dict, paths: Paths, run_date: date, dry_run: bool,
                    models: list[dict]) -> dict:
    """Fetch the reference closes, write one pending item file per item x model, and
    create the manifest. Items without a close are written as failed."""
    domain = "stocks"
    items = panel_items(config, domain)
    unit = config["domains"][domain]["unit"]
    fetched_at = utcnow_iso()
    if dry_run and os.environ.get("MOCK_PRICES"):
        closes = {it["id"]: (100.0 + i, run_date.isoformat()) for i, it in enumerate(items)}
    else:
        closes = fetch_reference_closes(items, run_date)
    console.print(f"[bold]Opening collection {run_date}[/bold]: {len(closes)}/{len(items)} reference closes")

    manifest = {
        "run_date": run_date.isoformat(),
        "cadence": "weekly",
        "collection_mode": "batch",
        "opened_at": fetched_at,
        "dry_run": dry_run,
        "panel_size": len(items),
        "reference_fetched_at": fetched_at,
        "closed": False,
        "models": {m["name"]: {"model_id": m["model_id"], "batches": [], "last_submit_error_at": None,
                               "submit_errors": []} for m in models},
    }
    for m in models:
        for it in items:
            sid = safe_item_id(it)
            path = paths.item_file(m["name"], domain, sid, run_date.isoformat())
            if path.exists() and read_json(path).get("status") == "collected":
                continue
            rec = {
                "model": m["name"], "model_id": m["model_id"], "prompt_version": PROMPT_VERSION,
                "pred_date": run_date.isoformat(), "timestamp": fetched_at,
                "domain": domain, "item": it["id"], "item_label": it.get("label", it["id"]),
                "unit": unit,
                "cadence": "weekly", "collection_mode": "batch",
                "current_value": None, "reference_close_date": None,
                "reference_fetched_at": fetched_at,
                "context": None, "prompt_text": None, "raw_response": None, "horizons": None,
                "justification_prompt": None, "justification_text": None,
                "prediction_served": None, "justification_served": None,
                "prediction_batch_id": None, "prediction_submitted_at": None, "prediction_received_at": None,
                "justification_batch_id": None, "justification_submitted_at": None, "justification_received_at": None,
                "prediction_attempts": 0, "justification_attempts": 0, "attempt_errors": [],
                "status": "pending_prediction", "error": None,
            }
            if it["id"] in closes:
                ref, close_day = closes[it["id"]]
                rec["current_value"] = ref
                rec["reference_close_date"] = close_day
                rec["context"] = build_context(it, ref, close_day)
                rec["prompt_text"] = build_prediction_prompt(it, rec["context"], run_date)
            else:
                rec["status"] = "failed"
                rec["error"] = "no reference close from yfinance"
            write_json(path, rec)
    write_json(paths.manifest(run_date.isoformat()), manifest)
    return manifest


# ── Advancing a collection ─────────────────────────────────────────────────────

def item_files(paths: Paths, run_date: str, model: str) -> dict:
    """{custom_id: Path} for one model's items on one date. custom_id = <sid>."""
    out = {}
    for p in paths.predictions.glob(f"{model}_stocks_*_{run_date}.json"):
        sid = p.stem[len(f"{model}_stocks_"):-len(f"_{run_date}")]
        out[sid] = p
    return out


def ingest(batch: dict, results: dict, files: dict) -> tuple[int, int]:
    phase = batch["phase"]
    now = utcnow_iso()
    ok = bad = 0
    for cid in batch["custom_ids"]:
        path = files.get(cid)
        if path is None:
            continue
        rec = read_json(path)
        expected = "pending_prediction" if phase == "prediction" else "pending_justification"
        if rec["status"] != expected or rec.get(f"{phase}_batch_id") != batch["id"]:
            continue   # already handled by another batch
        res = results.get(cid) or {"ok": False, "error": "missing from batch results"}
        err = None
        if res.get("ok"):
            if phase == "prediction":
                try:
                    parsed = parse_json_response(res["text"])
                    validate_prediction(parsed)
                    rec["raw_response"] = res["text"]
                    rec["horizons"] = parsed
                    rec["prediction_served"] = {**res.get("served", {}), "served_at": now, "batch_id": batch["id"]}
                    rec["prediction_received_at"] = now
                    rec["justification_prompt"] = JUSTIFICATION_PROMPT.format(
                        prediction_json=json.dumps(parsed, indent=2))
                    rec["status"] = "pending_justification"
                except Exception as e:  # unparseable answer counts as a failed attempt
                    rec["raw_response"] = res["text"]
                    err = f"parse: {e}"
            else:
                rec["justification_text"] = res["text"]
                rec["justification_served"] = {**res.get("served", {}), "served_at": now, "batch_id": batch["id"]}
                rec["justification_received_at"] = now
                rec["status"] = "collected"
                rec["error"] = None
        else:
            err = res.get("error")
        if err:
            bad += 1
            rec["attempt_errors"].append({"phase": phase, "batch_id": batch["id"], "at": now, "error": str(err)[:500]})
            rec["error"] = str(err)[:500]
            if rec[f"{phase}_attempts"] >= MAX_ATTEMPTS:
                rec["status"] = "failed"
        else:
            ok += 1
        write_json(path, rec)
    return ok, bad


def submit_phase(backend, manifest: dict, model: str, phase: str, files: dict, run_date: str) -> None:
    mstate = manifest["models"][model]
    status_needed = "pending_prediction" if phase == "prediction" else "pending_justification"
    in_flight = {cid for b in mstate["batches"] if b["phase"] == phase and not b.get("ingested")
                 for cid in b["custom_ids"]}
    todo = []
    for cid, path in sorted(files.items()):
        rec = read_json(path)
        if rec["status"] != status_needed or cid in in_flight:
            continue
        if rec[f"{phase}_attempts"] >= MAX_ATTEMPTS:
            rec["status"] = "failed"
            write_json(path, rec)
            continue
        prompt = rec["prompt_text"] if phase == "prediction" else rec["justification_prompt"]
        max_tokens = PREDICTION_MAX_TOKENS if phase == "prediction" else JUSTIFICATION_MAX_TOKENS
        todo.append((cid, path, rec, prompt, max_tokens))
    if not todo:
        return
    last_err = mstate.get("last_submit_error_at")
    if last_err and datetime.now(timezone.utc) - parse_iso(last_err) < timedelta(minutes=SUBMIT_BACKOFF_MINUTES):
        console.print(f"  [yellow]{model} {phase}: waiting after a failed submission at {last_err}[/yellow]")
        return
    reqs = [{"custom_id": cid, "prompt": prompt, "max_tokens": mt} for cid, _, _, prompt, mt in todo]
    now = utcnow_iso()
    try:
        info = backend.submit(phase, reqs)
    except Exception as e:
        mstate["last_submit_error_at"] = now
        mstate["submit_errors"].append({"phase": phase, "at": now, "error": str(e)[:500]})
        console.print(f"  [red]{model} {phase}: submission failed[/red]: {e}")
        for cid, path, rec, _, _ in todo:   # a failed submission uses up an attempt
            rec[f"{phase}_attempts"] += 1
            rec["attempt_errors"].append({"phase": phase, "batch_id": None, "at": now, "error": f"submit: {str(e)[:400]}"})
            rec["error"] = f"submit: {str(e)[:400]}"
            if rec[f"{phase}_attempts"] >= MAX_ATTEMPTS:
                rec["status"] = "failed"
            write_json(path, rec)
        return
    batch = {**info, "phase": phase, "custom_ids": [r["custom_id"] for r in reqs],
             "submitted_at": now, "provider_status": "submitted", "ended_at": None, "ingested": False}
    mstate["batches"].append(batch)
    for cid, path, rec, _, _ in todo:
        rec[f"{phase}_attempts"] += 1
        rec[f"{phase}_batch_id"] = batch["id"]
        rec[f"{phase}_submitted_at"] = now
        write_json(path, rec)
    console.print(f"  {model} {phase}: submitted {len(reqs)} requests as {batch['id']}")


def advance_manifest(config: dict, paths: Paths, run_date: str, dry_run: bool,
                     only_model: str | None) -> dict | None:
    """One pass over one open manifest. Returns the closing summary if it closed."""
    mpath = paths.manifest(run_date)
    manifest = read_json(mpath)
    if manifest.get("closed"):
        return None
    dry_run = dry_run or manifest.get("dry_run", False)
    console.print(f"\n[bold]Advancing {run_date}[/bold]")
    models = [m for m in config["models"] if m["name"] in manifest["models"]
              and (not only_model or m["name"] == only_model)]

    for m in models:
        name = m["name"]
        files = item_files(paths, run_date, name)
        try:
            backend = make_backend(m, dry_run)
        except Exception as e:   # missing key, missing SDK
            console.print(f"  [red]{name}: cannot build client[/red]: {e}")
            continue
        for b in manifest["models"][name]["batches"]:
            if b.get("ingested"):
                continue
            try:
                terminal, status = backend.poll(b)
                b["provider_status"] = status
                if not terminal:
                    console.print(f"  {name} {b['phase']} {b['id']}: {status}")
                    continue
                results = backend.results(b)
            except Exception as e:
                console.print(f"  [yellow]{name} {b['id']}: poll/read failed, will retry[/yellow]: {e}")
                continue
            ok, bad = ingest(b, results, files)
            b["ended_at"] = utcnow_iso()
            b["ingested"] = True
            b["succeeded"], b["errored"] = ok, bad
            console.print(f"  {name} {b['phase']} {b['id']}: {status}, {ok} ok, {bad} errored")
            write_json(mpath, manifest)
        # Prediction retries first, then justifications for everything that has a prediction.
        submit_phase(backend, manifest, name, "prediction", files, run_date)
        submit_phase(backend, manifest, name, "justification", files, run_date)
        write_json(mpath, manifest)

    # Close when nothing is pending, or at the deadline.
    counts = {}
    pending = 0
    past_deadline = datetime.now(timezone.utc) - parse_iso(manifest["opened_at"]) > timedelta(hours=DEADLINE_HOURS)
    for name in manifest["models"]:
        c = {"collected": 0, "failed": 0, "pending": 0}
        for path in item_files(paths, run_date, name).values():
            rec = read_json(path)
            if rec["status"].startswith("pending") and past_deadline:
                rec["status"] = "failed"
                rec["error"] = (rec.get("error") or "") + f" | not finished within {DEADLINE_HOURS}h"
                write_json(path, rec)
            key = "pending" if rec["status"].startswith("pending") else rec["status"]
            c[key] = c.get(key, 0) + 1
        counts[name] = c
        pending += c["pending"]
    manifest["counts"] = counts
    if pending == 0:
        manifest["closed"] = True
        manifest["closed_at"] = utcnow_iso()
    write_json(mpath, manifest)
    for name, c in counts.items():
        console.print(f"  {name}: {c['collected']} collected, {c['failed']} failed, {c['pending']} pending")
    return counts if manifest["closed"] else None


def health_gate(run_date: str, counts: dict) -> list[str]:
    """Per-model gate. The old aggregate check let Claude produce nothing for 8 weekdays
    in 2026-08 while the run stayed green; failing per model keeps that loud."""
    degraded = []
    for name, c in sorted(counts.items()):
        total = c["collected"] + c["failed"]
        if not total:
            continue
        rate = c["collected"] / total
        if rate < MIN_SUCCESS_RATE:
            degraded.append(f"{run_date} {name} {c['collected']}/{total} ({rate:.1%})")
    return degraded


def open_manifests(paths: Paths) -> list[str]:
    out = []
    for p in sorted(paths.batches.glob("*.json")):
        try:
            if not read_json(p).get("closed"):
                out.append(p.stem)
        except (json.JSONDecodeError, OSError):
            continue
    return out


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Collect Study 4 predictions (weekly, batch APIs)")
    parser.add_argument("--date", help="Open the collection for this date (YYYY-MM-DD) instead of the scheduled one")
    parser.add_argument("--advance-only", action="store_true", help="Do not open a new collection")
    parser.add_argument("--wait-minutes", type=float, default=0,
                        help="Keep advancing open collections until closed or this many minutes pass")
    parser.add_argument("--poll-seconds", type=float, default=120)
    parser.add_argument("--dry-run", action="store_true", help="Mock batch backends, no model API calls")
    parser.add_argument("--data-dir", help="Data directory (default study4/data); use a scratch folder for tests")
    parser.add_argument("--model", help="Advance only this model (short name, e.g. claude)")
    args = parser.parse_args()

    with open(BASE_DIR / "config.yaml") as f:
        config = yaml.safe_load(f)

    paths = Paths(Path(args.data_dir) if args.data_dir else BASE_DIR / "data")
    paths.predictions.mkdir(parents=True, exist_ok=True)
    paths.batches.mkdir(parents=True, exist_ok=True)

    now_et = datetime.now(EASTERN)
    console.print(f"[bold]Study 4 weekly collection[/bold] - now {now_et:%Y-%m-%d %H:%M} ET"
                  + (" [cyan](dry-run)[/cyan]" if args.dry_run else ""))

    if not args.advance_only:
        run_date = date.fromisoformat(args.date) if args.date else due_collection_date(config, now_et)
        if run_date is None:
            console.print("No collection due now (opens on the collection weekday after 16:30 ET).")
        elif paths.manifest(run_date.isoformat()).exists():
            console.print(f"Collection {run_date} already open or done.")
        else:
            if run_date == now_et.date() and (now_et.hour, now_et.minute) < CLOSE_FINAL_ET:
                raise SystemExit(f"Refusing to open {run_date}: today's close is not final until 16:30 ET.")
            models = [m for m in config["models"] if not args.model or m["name"] == args.model]
            open_collection(config, paths, run_date, args.dry_run, models)

    deadline = time.monotonic() + args.wait_minutes * 60
    degraded = []
    while True:
        dates = open_manifests(paths)
        for d in dates:
            counts = advance_manifest(config, paths, d, args.dry_run, args.model)
            if counts is not None:
                console.print(f"[bold]Collection {d} closed.[/bold]")
                degraded += health_gate(d, counts)
        remaining = open_manifests(paths)
        if not remaining or time.monotonic() + args.poll_seconds > deadline:
            break
        time.sleep(args.poll_seconds)

    remaining = open_manifests(paths)
    if remaining:
        console.print(f"Still open (a later run will finish them): {', '.join(remaining)}")
    if degraded:
        console.print("[bold red]FAIL: model success rate below "
                      f"{MIN_SUCCESS_RATE:.0%}[/bold red] - " + "; ".join(degraded))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
