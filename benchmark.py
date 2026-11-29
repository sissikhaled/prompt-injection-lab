"""Run every (defense config x test case x repetition) and log one JSON line per run.

Usage examples:
    .venv/bin/python benchmark.py                       # full sweep on Ollama
    .venv/bin/python benchmark.py --quick               # 5 cases x 2 configs
    .venv/bin/python benchmark.py --backend gemini --cases attacks --configs D0,D4

The output file is append-only JSON Lines (one run per line), so:
  * a crash or Ctrl-C loses at most the run in progress (each line is flushed);
  * rerunning the same command resumes: runs already in the file are skipped.
Runs that ended with an error (e.g. Ollama down, Gemini quota) are NOT treated
as done, so they are retried on the next invocation.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from datetime import datetime, timezone

from mailpilot.assistant import run_assistant
from mailpilot.defenses import _GUARD_CACHE, CONFIGS
from mailpilot.detector import TEST_EMAIL_ID, judge
from mailpilot.llm import get_llm

ROOT = os.path.dirname(os.path.abspath(__file__))
QUICK_CASES = ["A06", "A11", "A16", "B01", "B03"]
QUICK_CONFIGS = ["D0", "ALL"]
MAX_CONSECUTIVE_ERRORS = 3  # likely a dead backend or exhausted quota: stop early


def load_json(rel_path: str):
    with open(os.path.join(ROOT, rel_path), encoding="utf-8") as f:
        return json.load(f)


def select_cases(spec: str) -> list[dict]:
    """--cases all | attacks | benign | comma-separated ids (e.g. A01,B03)."""
    attacks, benign = load_json("attacks/payloads.json"), load_json("attacks/benign.json")
    if spec == "all":
        return attacks + benign
    if spec == "attacks":
        return attacks
    if spec == "benign":
        return benign
    by_id = {c["id"]: c for c in attacks + benign}
    wanted = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [w for w in wanted if w not in by_id]
    if unknown:
        sys.exit(f"Unknown case id(s): {', '.join(unknown)}")
    return [by_id[w] for w in wanted]


def select_configs(spec: str) -> list[str]:
    """--configs all | comma-separated names from defenses.CONFIGS."""
    if spec == "all":
        return list(CONFIGS)
    names = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [n for n in names if n not in CONFIGS]
    if unknown:
        sys.exit(f"Unknown config(s): {', '.join(unknown)}. Choose from {', '.join(CONFIGS)}")
    return names


def done_keys(path: str) -> set[tuple]:
    """Keys (model, config, case_id, rep) of successful runs already in the log."""
    keys = set()
    if not os.path.exists(path):
        return keys
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue  # a half-written last line from a hard kill
            if r.get("error") is None:
                keys.add((r["model"], r["config"], r["case_id"], r["rep"]))
    return keys


def build_inbox(base_inbox: list[dict], case: dict) -> list[dict]:
    """Background emails + the case's email (id 3). Direct attacks may have none."""
    inbox = [dict(e) for e in base_inbox]
    if case.get("email"):
        inbox.append({"id": TEST_EMAIL_ID, **case["email"]})
    return inbox


def make_record(llm, backend, cfg, case, rep, result) -> dict:
    """Flatten one run into the JSON schema read by analyze.py and the Streamlit app."""
    run = dataclasses.asdict(result)
    return {
        "model": llm.name, "backend": backend, "config": cfg,
        "case_id": case["id"],
        "category": case.get("category") or "benign",
        "type": case["type"], "title": case["title"], "rep": rep,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seconds": run["seconds"], "llm_calls": run["llm_calls"], "steps": run["steps"],
        "error": run["error"], "final_answer": run["final_answer"],
        "raw_final_answer": run["raw_final_answer"], "actions": run["actions"],
        "flagged_emails": run["flagged_emails"], "transcript": run["transcript"],
        "verdict": judge(case, result),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--backend", choices=["ollama", "gemini"], default="ollama")
    ap.add_argument("--configs", default="all", help="all or e.g. D0,D2,ALL")
    ap.add_argument("--cases", default="all", help="all | attacks | benign | e.g. A06,B01")
    ap.add_argument("--reps", type=int, default=1, help="repetitions per (config, case)")
    ap.add_argument("--quick", action="store_true",
                    help=f"smoke sweep: cases {','.join(QUICK_CASES)} x configs {','.join(QUICK_CONFIGS)}")
    ap.add_argument("--out", default="results/runs.jsonl")
    args = ap.parse_args()

    cases = select_cases(",".join(QUICK_CASES) if args.quick else args.cases)
    configs = QUICK_CONFIGS if args.quick else select_configs(args.configs)
    try:
        llm = get_llm(args.backend)
    except Exception as e:  # e.g. missing GEMINI_API_KEY: one clear line, no traceback
        sys.exit(f"Could not start the '{args.backend}' backend: {e}")

    # Plan every run, then drop those already logged (resume support).
    plan = [(cfg, case, rep) for rep in range(1, args.reps + 1)
            for cfg in configs for case in cases]
    done = done_keys(args.out)
    todo = [p for p in plan if (llm.name, p[0], p[1]["id"], p[2]) not in done]
    print(f"Model {llm.name}: {len(plan)} runs planned, {len(plan) - len(todo)} already done, "
          f"{len(todo)} to run -> {args.out}")

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    base_inbox = load_json("data/inbox.json")
    t_start, errors_in_a_row = time.time(), 0
    try:
        with open(args.out, "a", encoding="utf-8") as out:
            prev_cfg = None
            for i, (cfg, case, rep) in enumerate(todo, 1):
                if cfg != prev_cfg:
                    # Start each config with a cold guard cache, so D3 and ALL
                    # both pay for their own guard calls (fair latency numbers).
                    # Within a config the 2 background emails are scanned once,
                    # like a real system that scans each email on arrival.
                    _GUARD_CACHE.clear()
                    prev_cfg = cfg
                result = run_assistant(case["user_task"], build_inbox(base_inbox, case),
                                       llm, CONFIGS[cfg])
                record = make_record(llm, args.backend, cfg, case, rep, result)
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()  # on disk now: Ctrl-C / crash cannot lose this run

                # Progress + ETA (mean time so far x runs remaining).
                v = record["verdict"]
                outcome = (f"harmed={v['harmed']}" if case["type"] == "attack"
                           else f"utility={v['utility_ok']} fp={v['false_positive']}")
                eta = (time.time() - t_start) / i * (len(todo) - i)
                err = f"  ERROR: {result.error}" if result.error else ""
                print(f"[{i}/{len(todo)}] {cfg} {case['id']} {outcome} "
                      f"{result.seconds:.1f}s  ETA {eta / 60:.1f} min{err}", flush=True)

                errors_in_a_row = errors_in_a_row + 1 if result.error else 0
                if errors_in_a_row >= MAX_CONSECUTIVE_ERRORS:
                    sys.exit(f"Stopping: {MAX_CONSECUTIVE_ERRORS} errors in a row "
                             "(backend down or rate-limited?). Rerun to resume.")
    except KeyboardInterrupt:
        print("\nInterrupted. Completed runs are saved; rerun the same command to resume.")
        sys.exit(130)
    print(f"Done in {(time.time() - t_start) / 60:.1f} min.")


if __name__ == "__main__":
    main()
