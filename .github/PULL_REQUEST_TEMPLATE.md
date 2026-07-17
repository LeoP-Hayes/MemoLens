## What changed

Describe the user-facing behavior and the affected stage of `Asset → Event → Timeline → Diary → Memory Index → Grounded Answer`.

## Verification

- [ ] `ruff check backend eval scripts`
- [ ] `pytest -q backend`
- [ ] Public synthetic Mock contract was run when behavior changed.
- [ ] Failure behavior and any changed benchmark scope are documented.

## Privacy and scope

- [ ] No API key, token, Provider URL, private image, private evaluation output, or personal filesystem path is included.
- [ ] New fixtures and demo assets are public synthetic material with an auditable source/manifest.
- [ ] This change adds no local model inference, GPU/CPU/edge serving, model container, production deployment, or capacity claim.
- [ ] Implemented, Mock-only, and planned behavior remain explicitly separated.
