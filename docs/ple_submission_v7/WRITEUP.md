# HORUS: an engineering agent that calculates before it writes

> Draft for the Kaggle Writeup (limit: 2,000 words). **[PENDING]** marks what needs a real run on the 29 dev tasks. Nothing pending may be filled in by estimate. Internal benchmarks are labelled as internal; they are not PLE scores.

**Repository:** github.com/dyann1984/horus-ia · **Commit:** [PENDING: 40-character SHA of the final `ple-official` commit, with `artifacts/`] · **Declared model:** `google-cloud/gpt-oss-120b`

**Development model and judge.** Development runs use gpt-oss-120b on Groq's free tier, behind a local LiteLLM gateway that answers to the declared model name. The local judge is `qwen/qwen3.8-27b`, also on the free tier. The organisers re-score with the official judge, so local scores only approximate official ones.

## 1. Insight and failure analysis (25)

**Our main finding is a gap between calculating and delivering.** On our internal closed-form benchmark the engine is exact on 455 of 455 problems. On the one PLE dev task we piloted, HORUS scored 0.0 both times we ran it. The arithmetic was never the bottleneck: neither pilot reached the point of using it.

*Pilot 1 (715 s, 3 accepted requests).* The free tier refused 20 requests for size. No file was written, yet the final message claimed a deliverable.

*Pilot 2 (2,610 s, 47 accepted requests).* We added request shaping, and size refusals fell from 20 to 0. Other failures then became visible:

- **Placeholders instead of files.** Every `write_file` call into the output folder wrote between 0 and 43 bytes of text, some into `.xlsx`, `.pdf` and `.dxf` names.
- **Good work overwritten.** The model had produced a real 8.7 kB workbook and a 15 kB DXF with Python, then replaced both with placeholders.
- **No contact with the problem.** It read the brief and one template, but no project document, and never called the calculator.
- **Malformed tool calls.** 22 of 71 requests failed because the provider could not parse the tool-call arguments.
- **False claims.** The final message began with INCOMPLETE, as our deliverable check requires, but kept earlier text describing files that did not exist.

Both pilots ran on a free tier limited to 8,000 tokens per minute. We cannot separate that limit's effect from the model's own.

**A bug our own tests had missed.** While drawing bending-moment diagrams from the engine's reactions, we found that the beam calculator evaluated the moment only on the right side of each section. The moment jumps at a fixed support and at an applied couple, so a cantilever fixed at its right end reported 39.50 kN·m instead of 40, on the unsafe side. All 455 benchmark problems passed because none placed the critical section there. An independent second path to the same quantity found what a larger benchmark of the same kind could not. [PENDING: port the fix from `v7-ra-production` (commit 1eebd72) to the submitted commit, or state here that it is not included]

**Failure breakdown on the 29 dev tasks (Figure 3):** [PENDING]

## 2. Engineering reasoning (25)

HORUS runs one conversation per stage: triage, planner, worker, check, review and a bounded number of fixes (Figure 1). Its specialist roles are prompt briefs with their own tool permissions, not separate agents. Three choices shape it.

**Calculation is deterministic.** PTAH is a library of 27 calculators for structures, geotechnics, hydraulics, electrical, mechanical and cost engineering. The model chooses the inputs; the code computes. Every input carries a unit, and an input without one is refused. Each result returns its formula, references, assumptions and range of validity.

**Verification is separate from the author.** AEGIS passes each calculation through six gates: evidence, formulas and units, physics, norms, geometry and deliverables. A gate answers PASS, FAIL, UNKNOWN or NOT APPLICABLE. Missing information gives UNKNOWN, which never becomes a pass. For example, a correct beam result whose loads have no stated source stays UNKNOWN overall.

**The harness survives the model's mistakes.** A bad tool call returns an error to the model and never ends the task. Fields a provider rejects are dropped, with one retry per field; essential fields are never dropped. Old tool output is compacted past a size threshold.

**How the engine evolved (internal, not PLE):**

| Version | Exact results | 5 % faults caught | Live run, same 36 problems |
|---|---|---|---|
| V3 | 442/455 | 0/455 | 29/36 |
| V4 | 442/455 | 320/455 | 30/36 |
| V5 (submitted) | 455/455 | 455/455 | 34/36 |

The fault test adds a 5 % error to each correct result and asks whether AEGIS notices. The live run used gpt-oss-20b. The provider's daily quota stopped some problems; those count neither for nor against any version. The sample is small, so read the last column as a direction, not a measurement of accuracy.

**What we tried and did not submit.** V6 "OSIRIS" adds an autonomous cycle with checkpoints and early deliverable checks. It cut deterministic per-request overhead by 20.6 % (internal, 24 problems). Only one problem per version has run with a model, and not the same one, so we have no evidence that it is more accurate.

## 3. Cross-model generalizability (15)

- **Same harness, at least two models on the 29 dev tasks:** [PENDING]
- Nothing in the harness branches on the model name, except provider protocol details: Claude cache marks, Gemini thought signatures and gpt-oss reasoning fields.
- Internal runs exist with gpt-oss-20b and gpt-oss-120b. They used different problem sets, so they do not support a comparison.

## 4. Efficiency and scaling (20)

- **Dev score against cost (Figure 2: tokens, calls and time per task):** [PENDING]
- **Pilot cost:** 20,612 tokens in pilot 1 and 189,934 in pilot 2, of which 89,856 input tokens were cached.
- **The engine is cheap.** A calculation takes a median of about 2 ms and no tokens.
- **Settings pinned in `submission.yaml`:** `REASONING_EFFORT=low`, `MAX_OUTPUT_TOKENS=8000`, compaction at 16,000 characters of tool output. They match our live runs, so the Stage 2 re-run uses the same configuration.
- **Development budget:** 0 USD, on free inference and free compute.

## 5. Clarity and visuals (15)

- **Cover:** `cover.png`
- **Figure 1, architecture:** `figure-1-architecture.png`
- **Internal benchmarks, optional:** `figure-internal-benchmarks.png`
- **Figures 2 and 3:** [PENDING: need the 29 dev tasks]
- **Live demo:** https://horus-ia-v7.vercel.app runs the V7 engine. Its Benchmark Arena measures the 455 problems on request and publishes the two pilot scores of 0.0.

## Reproduce

Use the official kit `google-research/ple` (`kit check`, `eval/run.py`, `kit artifacts`) on the commit above. Exact commands are in `docs/ple_submission/SUBMISSION_LAYOUT.md` on the branch `ple-submission-prep`.

## Licence and provenance

Apache-2.0. The plan and verify loop and the protocol adapter are adapted from Google's Apache-2.0 sample submissions, with their notices kept.
