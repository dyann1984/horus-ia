# AMUN reserved validation set: commitment

Written before the reserved set was run by any version (engine or live).

| Set | Problems | SHA-256 of [id, statement, expected] (bench/pharaoh/problems.py `fingerprint`) |
|---|---|---|
| dev | 200 | `23a8744fdefc21224e7a5574f7dcb68922fc321e53dddd15a381d94ff2c145db` |
| holdout | 120 | `e8d2e5946c2b4465ec92bb6c8240e805cc33d10243d314e30b0f846e97294956` |

- The holdout set is generated from the seed `amun-holdout:<family>`; the dev set from `pharaoh:` and `amun:`.
  No holdout problem shares its parameters with a dev problem.
- During development only the dev set was run (engine mode). The V5 code under test is frozen at the commit
  that adds this file; any later change to `ptah/`, `amun/`, `thoth/`, `phoenix/`, `harness.py` or
  `horus_tools.py` must be reported with the holdout results it affects.
- "Reserved" means withheld from development, not secret: the generator is in this repository.
- These are internal HORUS problems. No PLE or other official evaluation data was used.
