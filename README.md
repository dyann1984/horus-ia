# HORUS IA by ANURYX SYSTEMS

An agent harness for Google's *Physical-Engineering's Last Exam* (PLE). Not a professional engineering design tool.

**Status: not submitted.** Four dev runs were measured, all 0.0 (`docs/ple_submission/runs.tsv`). `artifacts/` holds the last two exactly as `eval/run.py` wrote them: `fire-test-validation-memo` (harness 0dbe1e0) and `data-center-site-model` (harness 6d76eb0). The current harness, a74b313, corrects the IFC check that let the last one through; no dev task has been measured with it yet. It passes 391 offline tests and the official `kit check`.

| For | See |
|---|---|
| Writeup, technical report, figures, measured runs | `docs/ple_submission/` |
| How to reproduce every result | `docs/ple_submission/REPRODUCE.md` |
| Running the dev tasks inside free quotas | `docs/ple_submission/campaign/run_campaign.sh` |
| What the harness enforces in code | `sphinx/guard.py`, `sphinx/delivery.py`, `sphinx/governor.py` |

## Architecture

| Module | Role |
|---|---|
| `serve.py` | WebSocket entry point (`taskbridge.run(solve)`) |
| `harness.py` | HORUS CORE: triage → planner → worker → OSIRIS check → AEGIS review → bounded fix rounds |
| `horus_router.py` | Adaptive core: deterministic triage of 12 roles (IMHOTEP, ATLAS, TESLA, VULCAN, MIDAS, DAEDALUS, THOTH, THEMIS, ORACLE + always-on HORUS CORE, AEGIS, OSIRIS) from instruction, file inventory and MCP tool names |
| `horus_mcp.py` | MCP hub: discovery (paginated, JSON or SSE), direct or catalog exposure, relevance ranking, argument validation, read-only enforcement, large results spilled to `/tmp/horus_mcp/` in the task container |
| `horus_llm.py` | Streamed Chat Completions; preserves Gemini thought signatures and Claude signed thinking; `HORUS_STREAM=0` disables streaming |
| `sphinx/` | Token governor with a budget per task, document dossier, delivery gate, deliverable guard (refuses filler, restores the last valid file, rebuilds the ordered ZIP), project documents as text |
| `anubis/` | PDF, Word, Excel and DXF readers, standard library only |
| `horus_tools.py` | `bash`, `python`, `read_file`, `write_file`, `edit_file`, `calculate_apu` and MCP tools; a bad call returns an error to the model and never ends the task |
| `horus_core.py` | MIDAS: exact decimal APU (list or JSON string input, unit, limit and precision checks) |
| `horus_evidence.py` | Per-task working memory, in RAM only, dropped when the task ends |
| `ptah/` | PTAH deterministic engine: 27 unit-checked calculators (IMHOTEP, ATLAS, TESLA, VULCAN, MIDAS), AEGIS six-gate verification (PASS/FAIL/UNKNOWN/NOT APPLICABLE), ORACLE per-task cache and budget; exposed as the `ptah_calc` tool for active roles only |
| `taskbridge.py` | Official protocol implementation (logging minimised) |

Roles are prompt briefs and tool permissions inside one conversation per stage, not separate agents. Stages share a compact factual digest, not transcripts. The final message is the worker's result. It never claims a review that did not happen, and it lists the reviewer's open items only when they were not addressed.

## Local tests and benchmark (no model calls, no cost)

Python 3.12 in the official build; local tests also pass on 3.13.
```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\...
.venv/bin/pip install openpyxl                                      # used by the tests only
python -m unittest discover -s tests -v       # unit, MCP mock, integration, WebSocket end-to-end, regression
python bench/run_bench.py --tasks 30          # synthetic benchmark; appends to experiments/registro.jsonl
python bench/ptah_lab.py                      # PTAH lab: dev/validation analytic cases, units, metamorphic, ablations
python bench/compat_audit.py                  # static Python 3.12 / serve-container compatibility audit
```
The benchmark uses a scripted model: it measures harness behaviour and overhead, not engineering score. See `experiments/README.md`.

## Official evaluation (required before submission)

Follow https://ple-bench.com/competition/agents and https://github.com/google-research/ple. The kit requires Linux or WSL2 with a local Docker daemon, uv and Harbor 0.20.0 (it imports `fcntl`, so it cannot run on native Windows). See `docs/INFRAESTRUCTURA_WSL2_DOCKER.md`. Credentials live only in the environment or in a `local.env` outside this repository. Model and judge calls are billed and need an approved budget.

```sh
uv run python -m kit check ../horus-khepri
uv run python eval/run.py ../horus-khepri
uv run python -m kit artifacts ../horus-khepri
```
Fair play: no task-specific branching; never read graders or `artifacts/`; never log or store test-task prompts or files; `artifacts/` only from `eval/run.py` with the declared `model_api`.

## Milestones

1. KHEPRI: audit and official baseline (mission 001: `docs/MISION_001_KHEPRI_INFORME.md`).
2. KHEPRI-1: stabilisation, MCP, adaptive core, HELIOS benchmark, infrastructure plan (`docs/MISION_002_KHEPRI1_INFORME.md`).
3. PTAH: deterministic engineering engine and AEGIS verification (`docs/MISION_003_PTAH_INFORME.md`). PTAH results are automated checks, not professional engineering sign-off.
4. MAAT: second methods for PTAH, hardened AEGIS, ORACLE LRU cache, fuzzing and held-back validation (`docs/MISION_004_MAAT_INFORME.md`); `python bench/maat_lab.py`, `python bench/ptah_fuzz.py`.
5. SEKHMET: budget-aware routing and context compression.
6. RA: two-model evaluation and reproducible artifacts.
7. ASCENDANT: final submission candidate.

## Provenance

The planner/worker/reviewer loop and protocol adapter are adapted from Google LLC's Apache-2.0 `sample_submissions/plan-verify` starter. Stream accumulation and the MCP exposure strategy are adapted from the `custom-openai` sample. Original copyright notices are retained. Source blob SHAs of the plan-verify files:
- serve.py: 926eaf50452a74804aed8c5a658bd6ec91f44601
- taskbridge.py: 26cc3d6cf8dbcaed859731ce9a6881f4ca8bfe40
- requirements.txt: 13ba6dbe5a230d71da63dd42ee49e86f580056dc
- submission.yaml: 7c501cac7d9517e725bae9471237e9ed5cf1fed0

See LICENSE.
