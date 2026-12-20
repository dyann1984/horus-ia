# HORUS: an engineering agent that calculates before it writes. DRAFT

> Draft for the Kaggle Writeup (2,000 words or fewer). Every **[PENDING]** stays pending until a real run exists. No score, cost or failure count may be filled in by estimate. Numbers already here are marked with their source. Internal benchmarks are not PLE results and are labelled as such.

**Repository:** github.com/dyann1984/horus-ia · **Commit:** [PENDING: 40-character SHA of the final `ple-official` commit with `artifacts/`] · **Declared model:** `google-cloud/gpt-oss-120b`

**Local development model and judge (rules: Kaggle Overview):** the dev artifacts were produced with gpt-oss-120b served by Groq's free tier, through a local LiteLLM gateway that answers to the declared model name. The local judge was `qwen/qwen3.8-27b` on Groq's free tier, a separate model with its own quota. The manifest records `google-cloud/gpt-oss-120b` because that is the model the entry declares and the one Stage 2 will run; the weights that produced the dev artifacts are the same open-weight gpt-oss-120b, served by Groq. The organisers re-score with the official judge, so our local scores only approximate the official ones.

## 1. Insight & Failure Analysis (25)

- **What the dev set taught us:** [PENDING: per-task outcome on the 29 dev tasks, Figure 3]
- **Failure classes we already see in our own 24-problem benchmark (internal, not PLE):**
  - *Malformed tool calls:* the model emits arguments the provider cannot parse (HTTP 400 `tool_use_failed`). In one run, 5 of them came from the review stage.
  - *Context and size limits on a free tier:* 413 request-too-large and per-minute token caps.
  - *Deliverables that open but say the wrong thing.*
- **Planned breakdown on the 29 dev tasks:** wrong number, missing deliverable, unreadable file, timeout, tool-call failure, judge disagreement. [PENDING]

## 2. Engineering Reasoning (25)

HORUS is one conversation per stage (triage → planner → worker → check → review → bounded fixes). The specialist roles are prompt briefs with their own tool permissions, not separate agents. The design rests on three choices:

1. **Calculation is deterministic.** PTAH is a library of 26 unit-checked calculators. The model chooses the inputs; the code computes. Units are carried through every step, and results are cached per task. Many PLE tasks fail on arithmetic, not on reasoning, so we take arithmetic away from the model.
2. **Verification is independent of the author.** AEGIS checks results against six gates: PASS, FAIL, UNKNOWN or NOT APPLICABLE. The final message never claims a review that did not happen.
3. **The harness survives the model's mistakes.**
   - A bad tool call returns an error to the model; it never ends the task.
   - Fields a provider rejects are dropped and the call is retried once per field. Essential fields are never dropped.
   - Older tool output is compacted past a size threshold.

What we tried and did not submit: an autonomous cycle with checkpoints and early deliverable checks (V6 "OSIRIS"). It cut deterministic per-request overhead by 20.6 % (internal measurement, 24 problems). It was not submitted because it had not yet shown a real accuracy gain over the submitted V5 on common problems. [PENDING: update if the OSIRIS vs AMUN campaign decides otherwise]

## 3. Cross-Model Generalizability (15)

- **Same harness, two models on the 29 dev tasks:** [PENDING: second model and its results]
- Nothing in the harness branches on the model name except provider protocol details: Claude cache marks, Gemini thought signatures, and gpt-oss reasoning fields.

## 4. Efficiency & Scaling (20)

- **Score against cost on the dev set:** [PENDING: Figure 2, tokens, calls and time per task]
- **Settings pinned in `submission.yaml`:**
  - `REASONING_EFFORT=low`;
  - `MAX_OUTPUT_TOKENS=8000`;
  - compaction at 16,000 characters of tool output.

  They are the settings of our verified live runs, so the Stage 2 re-run matches the artifacts.
- **Development budget:** USD 0 (free inference tier and free compute). [PENDING: total tokens spent on the dev set]

## 5. Clarity & Visuals (15)

- Cover image: [PENDING]
- Figure 1: architecture (stages, roles, PTAH, AEGIS, tool permissions). [PENDING: drawing]
- Figure 2: dev score against cost. [PENDING: data]
- Figure 3: failure breakdown on the 29 dev tasks. [PENDING: data]

## Reproduce

See `docs/ple_submission/SUBMISSION_LAYOUT.md`: the official kit `google-research/ple` (`kit check`, `eval/run.py`, `kit artifacts`) on the commit above.

## Licence and provenance

Apache-2.0. The plan/verify loop and the protocol adapter are adapted from Google's Apache-2.0 sample submissions; original notices are kept.
