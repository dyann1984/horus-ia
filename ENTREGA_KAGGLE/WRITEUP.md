# HORUS: an engineering agent that must show the file before it may claim it

> DRAFT. The marks [PENDING] wait only for the evaluations of 29 December to 4 January. Remove this note before publishing.

**Commit:** [PENDING: 40-character SHA after the last evaluation] · **Repository:** github.com/dyann1984/horus-ia · **Declared model:** `google-cloud/gpt-oss-120b`

**How the artifacts were made.** Harness model: gpt-oss-120b, the same open weights as the declared model, served by Groq's free tier through a local LiteLLM gateway. Local judge: `qwen/qwen3.8-27b` on Groq; it is not a frontier model, and the first tasks use programmatic graders that need no judge. Development budget: 0 USD. Harness commit of the run in `artifacts/`: 0dbe1e0.

**Coverage.** So far 1 of 29 dev tasks is in `artifacts/` (`fire-test-validation-memo`), and a second was run in two earlier pilots whose artifacts are not included. [PENDING: update after the last evaluation.] The free quota allows about one task a day, so the others are absent from `artifacts/`. They are not filled in.

## 1. Insight and failure analysis

Our first three measured runs scored 0.0. Each failed for a different reason, and none was an engineering error: the work never reached the point where engineering could be judged. The first two were on `wind-diaphragm-shear`, the third on `fire-test-validation-memo`.

**Run 1 (06ee631): the harness did not fit the provider.** 20 of 23 requests were refused as too large for an 8,000 tokens-per-minute limit. The model saw almost nothing, and its last message still described a ZIP file that did not exist. We added a token governor that fits each request to the limit the provider states, and a delivery gate that opens every required file before the final message is sent.

**Run 2 (683d0b6): the harness fitted, and the work was destroyed.** No request was refused for size. The model built a valid 8.7 kB workbook and a valid 15 kB drawing. Then it overwrote both with `write_file` calls of 0 to 43 bytes of filler, and packed a ZIP holding one empty file. The transcript showed four more causes:

- it never opened a project document, so nothing it wrote could be right;
- it never called the calculation engine;
- 17 tool calls were lost because long scripts broke their own JSON quoting;
- it repeated the same directory listing instead of moving on.

**Run 3 (0dbe1e0): the quota ended in the reading room.** Nothing was refused for size and nothing was overwritten. This time the agent did open the project documents, and it still delivered no memo. The free tier's 200,000 tokens a day ran out after 35 minutes, at request 58. The transcript shows where they went:

- the 14.5 kB test report was opened five times. Under the small limit each opening showed the same first and last characters, never the middle, so the agent kept going back;
- about one request in three was lost to tool calls with invalid JSON;
- a few small note files were written, but no draft of the memo.

The rule that saved tokens per request had made the whole run more expensive. Opening a document again now shows its next part; under a small limit the first broken call leads straight to a plain code block; and after 10, 18 and 26 tool calls the agent is told which deliverables do not exist yet and asked for a complete first version.

Then we changed the plan itself. Under a small limit the planner is replaced by a dossier: code reads the documents once, in at most six requests, and the model condenses each part into short facts with their source. Those facts stay at a fixed place of every later request, so nothing has to be reopened. Each task also has a token budget (150,000, below the daily quota): missing deliverables are named at 35, 50 and 65 % of it, reading closes at 50 % until a first version exists, and the review is skipped after 60 %. All 382 offline tests pass on Windows and Linux, and in a scripted simulation no task used more than 155,000 tokens. Simulation is not evidence of score: no measured run has confirmed this change yet.

**What we learned.** Telling the model "check your files" was not enough: every run had that instruction. What was missing were rules enforced in code, at the moment of the mistake:

| Observed failure | Rule now in code |
|---|---|
| Filler over a valid file | Text is never written over a binary format; the last valid version is remembered and restored |
| ZIP never rebuilt | The ordered package is rebuilt from the files that open; a partial one is reported as incomplete |
| No document opened | Writing a deliverable first is refused, at most twice; then one explicit reading round |
| Broken JSON | A `python` tool that also accepts bare code; after two failures (one under a small limit), a plain code block is requested and run |
| Same report read five times | A long document is shown in parts; opening it again continues where it stopped |
| Reading until the quota ends | One dossier per task, a token budget with stages, reading closed until a first version exists |
| The brief names a folder, not a file, so nothing counted as missing | The ordered folder and format are tracked; an untouched template counts as missing |
| False summary | If any required file is missing or does not open, the model's summary is withheld and replaced by what is on disk |

None of these rules knows any task. Each follows from a file format or from the files the brief names.

Figure 3 counts the main failure of the latest run of each task; tasks we did not run are shown as not run.

[PENDING: scores of the evaluations made with these changes.]

## 2. Engineering reasoning

One conversation per stage: a deterministic triage, a read-only planner, a worker, a deterministic delivery gate, and a reviewer that starts from a clean conversation with read-only tools (Figure 1).

**Calculation is taken away from the model.** PTAH is a library of 27 calculators with units on every input. The model picks the calculation and its inputs; code computes, checks the result with a second method where one exists, and reports PASS, FAIL, UNKNOWN or NOT APPLICABLE. The model can pass its own number as a claim and have it verified. This engine has had defects too. The beam calculation evaluated only one side of a section where the moment jumps, and reported 39.50 instead of 40 kN·m for a cantilever: an error on the unsafe side, now covered by closed-form tests. A discount rate given as 0.08 was once read as 0.08 %; a bare number below 1 in a percent field is now refused, with both readings spelled out.

**Walk-through of one task.** We compared run 3 with the order in which an engineer would normally work. The comparison is ours, made from the transcript; no licensed engineer has reviewed it. `fire-test-validation-memo` gives a test report, measured burn data and simulation output, and asks for a Word memo.

| Step | Usual practice | What HORUS did |
|---|---|---|
| Read the sources | Once, taking notes with their source | Report opened 5 times, simulation output 4, burn data 5; 15 of 59 tool calls were exact repeats |
| Compare test and simulation | One calculation that can be repeated | Shell scripts that stopped on a missing `bc`, unset variables and wrong column parsing |
| Write the memo | Early draft, then corrections | No draft started |

The divergence cost everything: the score was 0.0 with no engineering conclusion to grade. Notes with sources, scripts sent as code blocks and an early draft are the three rules that came out of it.

## 3. Cross-model generalizability

The harness never branches on the model's name for engineering behaviour. Three protocol details are model-specific: Gemini thought signatures, Claude signed thinking, and the tool-call text that gpt-oss leaks when a call fails to parse. Limits are read from the provider's own headers: one that states a small limit gets short schemas and compacted history, one that states none gets the full settings.

We have measured one model only. We found no free quota for another allowed model that fits both the rules and our budget of 0 USD, so we make no claim about how HORUS performs on them. What we can show is offline: the same tests run the harness with a provider that states a small limit, with one that states an ample one, and with one that states none.

## 4. Efficiency and scaling

Figure 2 plots score against tokens for each measured run. Run 1 used 20,612 tokens, run 2 used 189,934 (49 % of its input came from cache) and run 3 used 129,346 (28 %). Nine times the tokens gave the same score, 0.0: more budget bought nothing while the work was overwritten or never started. The provider had counted 198,866 tokens for that day; the difference is most likely the smoke test of the same day and the calls it rejected, which our own usage record does not see.

Under an 8,000 tokens-per-minute limit, tool schemas are a large share of each request. HORUS then sends the calculator list by name only and gives a calculator's inputs when it is asked. In a scripted simulation of that limit (18 cases, no model), 0 of 390 requests were refused and every request of the working stages kept the calculation tool. This measures the harness, not engineering quality.

[PENDING: score against budget with the new evaluations.]

## 5. Limits

HORUS is not a design tool and certifies nothing. A file that opens is not a correct design, and the final message says so. Known weaknesses today:

- no measured task has scored above 0.0;
- one model, one free provider and a local judge that is not a frontier model;
- 200,000 tokens a day cover about one task, so 29 tasks cannot be covered before the deadline;
- drawings and scans are read only as far as their text or vectors allow;
- the dossier shortens long documents, so a fact outside the parts it reads can be missed.

## Reproduce

`uv run python -m kit check <repo>`, `uv run python eval/run.py <repo> --tasks <ids>`, `uv run python -m kit artifacts <repo>`. The planner/worker/reviewer loop and the protocol adapter derive from Google's Apache-2.0 samples. Built with AI coding assistants.
