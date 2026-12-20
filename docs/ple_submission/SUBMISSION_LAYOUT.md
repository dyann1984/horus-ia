# HORUS: future PLE entry structure and installation

This document prepares the entry. Neither candidate changes here: `v6-osiris` and `ple-readiness` stay as they are. The manifest of both candidates is in `candidate_manifest.json`, computed with the official kit's own functions (`kit.artifacts.harness_tree`). That digest is the one the server compares against `artifacts/manifest.json`.

## 1. What the entry must contain (Kaggle Overview, verified 2026-12-20)

At the root of the submitted commit:

```
submission.yaml        name, model_api (one of the google-cloud/<id> models), install, serve [, env]
serve.py               WebSocket server on $PORT (HORUS: taskbridge.run(...))
harness.py             HORUS harness (V5 solve; V6 OSIRIS with HORUS_OSIRIS=1)
LICENSE                Apache-2.0 (present)
requirements.txt       dependencies installed by `install`
artifacts/             exported by `uv run python eval/run.py <repo>`, unpacked; never edited by hand
  manifest.json        written by the kit (harness_tree must match the commit)
  <task-id>/final_message.md
  <task-id>/files/<container path>
...                    harness modules: anubis/ osiris/ ptah/ thoth/ horus_*.py taskbridge.py
```

Required elements and their state:

| Element | Requirement | State |
|---|---|---|
| Repository | GitHub; 40-character SHA at the top of the Writeup; repository URL under Project Links | Private repository `dyann1984/horus-ia`. To verify: install the `ple-submission` GitHub App, and make the repository public at close. |
| Size | Repository ≤ 1 GiB including history; `artifacts/` ≤ 512 MiB and ≤ 10 000 files; no LFS, no symlinks | Harness about 5.0 MB (258 files) |
| Credentials | No keys in the repository | Scan clean: no tracked `.env`, no token patterns |
| Checks | `kit check` and `kit artifacts` must pass | `kit check --cancel-test` passed every stage (missions 009 and 011, local LiteLLM gateway). `kit artifacts` cannot pass while `artifacts/` is missing. |

## 2. `submission.yaml`: decisions pending (not applied)

Current content on both candidates:

```yaml
name: horus-khepri
model_api: google-cloud/gemini-4-argon
install: >-
  uv venv --python 3.12 /opt/harness/venv
  && uv pip install --python /opt/harness/venv/bin/python -r {src}/requirements.txt
serve: /opt/harness/venv/bin/python {src}/serve.py
```

Proposal for the final entry, to be applied only after the OSIRIS/AMUN comparison and the user's decision:

```yaml
name: horus-osiris                        # or horus-amun if V5 wins the comparison
model_api: google-cloud/gpt-oss-120b      # the same family used for all development (Groq gpt-oss-120b)
install: >-
  uv venv --python 3.12 /opt/harness/venv
  && uv pip install --python /opt/harness/venv/bin/python -r {src}/requirements.txt
serve: /opt/harness/venv/bin/python {src}/serve.py
env:
  HORUS_OSIRIS: "1"                       # only for OSIRIS; without it serve.py runs the V5 solve()
  HORUS_ANUBIS: "1"
  HORUS_COMPACT_CHARS: "16000"
```

Reasons:
- **Model:** the Kaggle rules allow generating `artifacts/` with a personal model and switching `model_api` before committing. Declaring the model the harness was tuned on reduces the risk in Stage 2, where a random dev sample is re-run live.
- **OSIRIS variables:** without them, the submitted candidate is not OSIRIS.

## 3. Installation and reproduction (for the Writeup and the winners' obligations)

Requirements: Linux x86-64 (the kit imports `fcntl` and cannot run on native Windows), Docker 28+, `uv`, git, and a Hugging Face account with access to the dataset granted.

```bash
git clone https://github.com/google-research/ple && cd ple        # official kit (5cf736f, 2026-11-23)
git clone https://github.com/dyann1984/horus-ia ../horus-ia && git -C ../horus-ia checkout <SHA>
uv run python -m kit check ../horus-ia --cancel-test               # build, smoke test, MCP test, cancel test
# local development model (allowed by the Kaggle rules): an OpenAI-compatible gateway, e.g. LiteLLM -> Groq gpt-oss-120b
uv run python eval/run.py ../horus-ia                              # 29 dev tasks -> ../horus-ia/artifacts/
uv run python -m kit artifacts ../horus-ia
git -C ../horus-ia add -A && git -C ../horus-ia commit -m "PLE harness submission" && git -C ../horus-ia push
```

Notes:
- **Judge:** `eval/run.py` needs a judge (`JUDGE_MODEL`). A local open-weight judge is allowed, and the Writeup must state which one was used. The organisers re-score with the official judge.
- **Dataset:** gated (`gated: auto`). Each person must request access with their own Hugging Face account and accept the terms, including not exposing the data to a model while it is being evaluated on PLE and not redistributing it.
- **Resources:** each task needs a serve container (2 CPU, 4 GB) plus the task container. The current Codespace (2 cores, 8 GB, "basicLinux32gb") does not fit the largest tasks.

## 4. Writeup (Kaggle, ≤ 2 000 words): required checklist

- [ ] The 5 rubric criteria: Insight & Failure Analysis (25), Engineering Reasoning (25), Cross-Model (15), Efficiency & Scaling (20), Clarity (15).
- [ ] Cover image in the Media Gallery.
- [ ] Figure 1: architecture diagram (V5 AMUN → V6 OSIRIS: requirements, PTAH, ANUBIS, AEGIS, checkpoints).
- [ ] Figure 2: dev score against cost (tokens, calls, time).
- [ ] Figure 3: failure breakdown on the 29 dev tasks.
- [ ] A comparison on the 29 dev tasks with at least 2 models.
- [ ] The local model and judge used for the dev scores.
- [ ] The 40-character SHA at the top, and the repository under Project Links.
