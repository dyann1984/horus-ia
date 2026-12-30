# Reproducing HORUS

Everything below uses the branch `ple-final-anuryx` of `github.com/dyann1984/horus-ia` and the official kit, `github.com/google-research/ple`. No key is stored in the repository.

## 1. What each check proves

| Check | Needs | Proves | Does not prove |
|---|---|---|---|
| Offline tests | Python 3.12 | The rules of the harness work as written | Engineering quality |
| Scripted simulation | Python 3.12 | Requests stay inside an 8,000 tokens-per-minute limit and a token budget | Any score |
| `kit check` | Linux, Docker, model key | The entry builds, starts, answers, uses MCP and can be cancelled | Any score |
| `eval/run.py` | The above, dataset access, judge key | The dev score of a task, and its artifacts | Results on the held-out tasks |

## 2. Offline tests and simulation (no key, no cost)

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt openpyxl
.venv/bin/python -m unittest discover -s tests
.venv/bin/python bench/sphinx/simulate.py --root . --out simulation.json
```

On Windows use `.venv\Scripts\python`. Results of 28 December 2026 on commit `6d76eb0`: 382 tests, 382 passed, on Windows 11 and on Linux. Simulation: 18 cases, 390 requests, 0 refused, at most 154,947 tokens in one case, 0 false claims about files. The package was delivered in the 12 cases whose scripted model builds it; in the other 6 the scripted model never builds it, and the final message says so. On 30 December, commit `a74b313`: 391 of 391 tests on Linux; simulation with 390 requests, 0 refused, at most 156,123 tokens in one case.

## 3. Official evaluation

Requirements: Linux or WSL2 with Docker, 4 CPU, 16 GB of memory, `uv`, Harbor 0.20.0, and a Hugging Face token with access to `google/physical-engineerings-last-exam`.

```sh
git clone https://github.com/google-research/ple
git clone -b ple-final-anuryx https://github.com/dyann1984/horus-ia
cd ple && uv sync
uv run python -m kit check ../horus-ia --env-file local.env
uv run python eval/run.py ../horus-ia --tasks data-center-site-model --env-file local.env
uv run python -m kit artifacts ../horus-ia
```

`local.env` stays outside the repository and holds `MODEL_PROXY_URL`, `MODEL_PROXY_KEY`, `JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL` and `HF_TOKEN`. Add `--cancel-test` to `kit check` to test cancelling as well.

## 4. How our own runs were made (0 USD)

- **Harness model:** gpt-oss-120b on Groq's free tier, through a local LiteLLM gateway. The entry declares `google-cloud/gpt-oss-120b`, the same open weights.
- **Judge:** `qwen/qwen3.8-27b` on Groq, only for the tasks that need one. It is not a frontier model.
- **Machine:** a GitHub Codespace with 4 cores and 16 GB, inside the included free hours.
- **Scripts:** `docs/ple_submission/campaign/`. With `GROQ_API_KEY` and `HF_TOKEN` in the environment:

```sh
bash docs/ple_submission/campaign/setup.sh
bash docs/ple_submission/campaign/run_campaign.sh daily
```

`daily` runs `kit check` if this harness has not passed it yet, and then one task. The free tier allows 200,000 tokens a day, about one task. The script waits until the quota is back, records the score, scans the artifacts for keys and pushes them unchanged.

## 5. Figures, report and package

```sh
python docs/ple_submission/build_package.py --out <folder>
```

It draws the figures from `docs/ple_submission/runs.tsv`, which holds the measured runs, and prints the report with Chrome or Edge. Nothing in it can add or change a score: the numbers of `runs.tsv` come from the evaluator's `results.json`, and the last column, the main failure, was assigned by a person or an AI assistant after reading the run.

## 6. Reproducibility limits

Model replies are not deterministic, so a repeated run can score differently. The free tier forces low reasoning effort and short requests; a provider without that limit gets the full settings, which we have not measured. Runs made before a harness change are kept with the commit that produced them.
