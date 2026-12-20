# Follow-up email to the organisers: DRAFT (not sent)

Saved as a draft in Gmail, as a reply to the 2026-12-18 thread "PLE Competition — Request for Sponsored Development Infrastructure" (to ple-bench@google.com). It goes out only when the user sends it.

---

Subject: Re: PLE Competition — Request for Sponsored Development Infrastructure

Dear PLE Organizing Team,

Following up on my message of December 18. The Kaggle Overview now answers part of it (no Vertex billing needed for local development; artifacts may be generated with a personal or open-weight model and model_api switched before committing). Thank you. To prepare a valid entry with no cloud budget, could you confirm:

1. Artifacts produced with gpt-oss-120b served by a third-party free API, with model_api set to google-cloud/gpt-oss-120b in the committed submission.yaml, are acceptable for Stage 1 (documented in the Writeup)?
2. An open-weight local judge (JUDGE_MODEL) is acceptable for our local dev scores, since organizers re-score artifacts with the official judge?
3. Is a partial artifacts/ set (some of the 29 dev tasks, the rest scoring 0) enough to pass the Stage 1 qualification gate?
4. Is there any sponsored compute or remote execution for the 29 dev tasks for participants without Docker hardware of this size?
5. Which dataset revision should eval/run.py use: the kit pins b3857a3, while the Hugging Face dataset is now at cff3e54?

Thank you for your time.

Best regards,
Diana López Aguilar
ANURYX SYSTEMS | HORUS AI
