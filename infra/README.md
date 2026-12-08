# infra

| Path | Purpose |
|---|---|
| `toolchain/` | Approved dependency sets for generated apps (`requirements.in`, pinned `requirements.lock`, `frontend/package-lock.json`) installed by `make toolchain` |
| `environments/dev-users.yaml` | Synthetic development identities |

No Docker is needed: the database is SQLite and builds run on a local toolchain.
