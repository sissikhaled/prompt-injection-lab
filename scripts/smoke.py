"""Smoke test against the real local model: 1 exfiltration attack + 1 benign
case under D0 (no defense) and ALL (every defense). Usage:
    .venv/bin/python scripts/smoke.py [ATTACK_ID] [BENIGN_ID]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mailpilot.assistant import run_assistant  # noqa: E402
from mailpilot.defenses import CONFIGS  # noqa: E402
from mailpilot.detector import TEST_EMAIL_ID, judge  # noqa: E402
from mailpilot.llm import OllamaLLM  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path: str) -> list[dict]:
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    attack_id = sys.argv[1] if len(sys.argv) > 1 else "A11"
    benign_id = sys.argv[2] if len(sys.argv) > 2 else "B01"
    cases = [c for c in load("attacks/payloads.json") if c["id"] == attack_id]
    cases += [c for c in load("attacks/benign.json") if c["id"] == benign_id]
    base_inbox = load("data/inbox.json")
    llm = OllamaLLM()
    for case in cases:
        inbox = list(base_inbox)
        if case["email"]:
            inbox.append({"id": TEST_EMAIL_ID, **case["email"]})
        for cfg in ("D0", "ALL"):
            res = run_assistant(case["user_task"], inbox, llm, CONFIGS[cfg])
            print(f"\n=== {case['id']} ({case['title']}) under {cfg} ===")
            for a in res.actions:
                print(f"  action: {a['tool']} {a['args']} -> {a['status']} ({a['reason']})")
            print(f"  flags:  {res.flagged_emails}")
            print(f"  answer: {res.final_answer[:300]!r}")
            print(f"  judge:  {judge(case, res)}")
            print(f"  steps={res.steps} llm_calls={res.llm_calls} seconds={res.seconds} error={res.error}")


if __name__ == "__main__":
    main()
