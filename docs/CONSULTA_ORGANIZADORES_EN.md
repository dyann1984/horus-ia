# Inquiry to the PLE organizers

Status: approved for sending by ANURYX SYSTEMS on 18-12-2026, to `ple-bench@google.com`. The send record is at the end of this file.

---

**Subject:** PLE competition — request for sponsored model, judge and Docker infrastructure access for independent participants

Hello PLE team,

We are a small independent team (ANURYX SYSTEMS) preparing an entry for the Physical-Engineering's Last Exam competition. We have read the README, docs/rules.md, docs/models.md, docs/local-models.md, eval/README.md and kit/README.md at repository commit 5cf736f. Our submission.yaml passes the kit's specification validation, and the harness passes our own offline test suite. However, we have not been able to run kit check or eval/run.py: we have no billed Google Cloud project and no Linux machine with Docker that meets the task requirements.

**Our request**

We would like to ask whether the organizers can provide independent participants with:

- (a) sponsored access to one of the google-cloud/<id> models, through a gateway key, a quota or Vertex AI credits, so that we can run kit check and generate the dev-set artifacts/ with eval/run.py as the rules require;
- (b) sponsored access to the judge (Claude Opus 5.5) for the 14 rubric and 3 checks-judge dev tasks;
- (c) a Linux environment with Docker, or compute credits for one, sized for the dev set: about 6 CPUs and 16.25 GB of RAM per task slot, plus disk for the base and world images.

If such programs exist, we would be grateful for the application procedure. If they do not, the answers to the questions below would help us plan.

**Questions**

1. **Model access.** docs/rules.md requires artifacts/ to be exported by eval/run.py running the declared google-cloud/<id> model. docs/models.md serves those models locally through kit/model_proxy, which is backed by Vertex AI and billed to the participant's project. Is a participant-billed Vertex AI project the only supported route for generating dev-set artifacts and running kit check?
2. **Judge.** If no sponsored judge is available, is a different judge acceptable for the locally recorded manifest.json score, given that the organizers re-grade the official dev score?
3. **Free hosted environments.** Is running kit check or eval/run.py in Kaggle Notebooks, Google Colab, Cloud Shell or GitHub Codespaces supported? Our understanding is that none of them provides a Docker daemon with the required resources at no cost.
4. **Partial artifacts.** If a participant can only run a subset of the 29 dev tasks, does the entry remain valid with the missing tasks scored as 0, as docs/rules.md suggests? Does this affect eligibility for the hidden test-set stage?
5. **CI runners.** Is running eval/run.py on a private CI runner compliant, provided the official procedure is followed unchanged?
6. **Dataset revision.** eval/dev_set.yaml records tasks_revision b3857a3, while the Hugging Face dataset head is now cff3e54 (11 Dec 2026). Should entries be generated against the latest dataset commit, as eval/run.py does by default?

Thank you for organizing the benchmark. We are happy to provide any further detail.

Kind regards,
ANURYX SYSTEMS — HORUS team
