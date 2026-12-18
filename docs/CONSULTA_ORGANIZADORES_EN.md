# Draft inquiry to the PLE organizers (NOT SENT)

Status: draft for ANURYX SYSTEMS to review. Nothing has been sent. The address published on ple-bench.com is `ple-bench@google.com`; the Kaggle competition discussion forum is an alternative. Sending requires the team's explicit approval.

---

**Subject:** PLE competition — compute and model access for generating dev-set `artifacts/` without a billed Google Cloud project

Hello PLE team,

We are a small team preparing an entry for the Physical-Engineering's Last Exam competition. We have read the README, `docs/rules.md`, `docs/models.md`, `docs/local-models.md`, `eval/README.md` and `kit/README.md` (repository commit `5cf736f`). Our `submission.yaml` passes the kit's specification validation and the harness passes our own offline test suite, but we have not yet been able to run `kit check` or `eval/run.py`. We would be grateful for clarification on the points below.

1. **Model access for dev-set artifacts.** `docs/rules.md` requires the committed `artifacts/` to be exported by `eval/run.py` running the `google-cloud/<id>` model declared in `submission.yaml`. `docs/models.md` describes serving those models locally through `kit/model_proxy`, backed by Vertex AI and billed to the participant's own Google Cloud project. The competition page says the evaluator supplies the key in evaluation. Is there any sponsored gateway, key, quota or credit that participants can use to generate their dev-set `artifacts/` and run `kit check`? Or is a participant-billed Vertex AI project the only supported route?

2. **Judge model.** The 14 `rubric` and 3 `checks-judge` dev tasks need a judge (Claude Opus 5.5 by default). Is the judge also available to participants through a sponsored endpoint? If not, is a different judge acceptable for the locally recorded `manifest.json` score, given that the official dev score is re-graded by the organizers?

3. **Compute credits.** Are there any Google Cloud, Kaggle or other compute credits or sponsored resources for participants who cannot provision a machine with Docker and about 6 CPUs and 16 GB of RAM per task slot, plus disk for the world images?

4. **Free hosted environments.** Can you confirm whether running `kit check` or `eval/run.py` inside Kaggle Notebooks, Google Colab or Cloud Shell is supported? Our understanding is that none of them provides a Docker daemon with the required resources.

5. **Partial artifacts.** If a participant can afford only a subset of the 29 dev tasks, does the entry remain valid with missing tasks scored as `0` (as `docs/rules.md` suggests)? Does that affect eligibility for the hidden test-set stage?

6. **CI runners.** Is running `eval/run.py` on a private CI runner (for example GitHub Actions, where the standard private runner has 2 vCPUs, 8 GB of RAM and a 14 GB disk) considered compliant, provided the official procedure is followed unchanged?

7. **Dataset revision.** `eval/dev_set.yaml` records `tasks_revision b3857a3…`, while the Hugging Face dataset head is now `cff3e54…` (11 Dec 2026). Should entries be generated against the latest dataset commit, as `eval/run.py` does by default?

Thank you for organizing the benchmark. We are happy to provide more detail.

Kind regards,
ANURYX SYSTEMS — HORUS team
