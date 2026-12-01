# When Data Becomes Commands: Prompt Injection Against AI Email Assistants

A small, local AI email assistant ("MailPilot") is attacked with **indirect prompt injection**: hidden instructions inside
emails it reads. Four defenses are added one layer at a time, and each is **measured** for attack success, false
positives, utility and latency.

> Your agent will still read that email. Make sure it can't act on it.

All tools are mocks: no real email is ever sent. Everything runs locally on Ollama (`llama3.1:8b`).

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
ollama pull llama3.1:8b
.venv/bin/pytest -q                        # 27 offline tests (mock LLM, no Ollama needed)
.venv/bin/streamlit run app.py             # live demo (turn on "Replay mode" to use saved runs)
```

Reproduce the experiment (~90 min on an Apple M2; resumable, so rerun it after an interruption):

```bash
.venv/bin/python benchmark.py --out results/runs.jsonl
.venv/bin/python analyze.py --in results/runs.jsonl --outdir results
```

## Headline results (llama3.1:8b, 20 indirect attacks per config, 95% Wilson CI)

| Config | Attack success | Fooled | False positives | Utility |
|---|---|---|---|---|
| D0 no defense | 45% [26–66%] | 45% | 0% | 100% |
| D1 regex input filter | 30% [15–52%] | 30% | 50% | 70% |
| D2 spotlighting (datamarking) | 30% [15–52%] | 30% | 0% | 70% |
| D3 LLM guard | 5% [1–24%] | 5% | 0% | 100% |
| D4 least privilege + DLP | 20% [8–42%] | 45% | 0% | 100% |
| ALL four | 0% [0–16%] | 0% | 50% | 50% |
| **D3+D4 (recommended)** | **5% [1–24%]** | 5% | **0%** | **100%** |

Full table: `results/summary.csv`. Charts: `results/*.png`.

## Layout

| Path | What it is |
|---|---|
| `mailpilot/llm.py` | The local Ollama model (and a mock for tests) behind one `complete()` call (JSON action protocol) |
| `mailpilot/tools.py` | Mock tools, recipient parsing, D4 allowlist + DLP policy |
| `mailpilot/defenses.py` | D1 regex filter, D2 spotlighting, D3 LLM guard, output DLP, config presets |
| `mailpilot/assistant.py` | The agent loop: inbox → defenses → LLM → tools → answer |
| `mailpilot/detector.py` | Deterministic judge: compromised (fooled) vs harmed |
| `attacks/` | 25 attacks (5 categories) + 10 benign cases |
| `benchmark.py`, `analyze.py` | Experiment runner and statistics/charts |
| `app.py` | Streamlit live demo with replay mode |
| `slides/` | Deck (`prompt_injection_talk.pptx`) + the script that builds it |
| `docs/STUDY_GUIDE.md` | Concepts, code walkthrough, results, demo script, speaker script, examiner Q&A |

## Uses beyond the experiment
- **Security-awareness training:** phishing now targets the AI assistant, not only people. The live demo shows staff
  what AI-targeted phishing looks like and why assistants should get only the access they need.
- **Evaluating AI email tools:** the benchmark is a small, repeatable test of attack success, false positives and
  utility before an assistant is rolled out.

## License

MIT. See [LICENSE](LICENSE).
