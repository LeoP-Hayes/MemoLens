# Contributing to MemoLens

MemoLens is an iOS-oriented multimodal memory assistant. Contributions should preserve the evidence chain:

```text
Asset → Event → Timeline → Diary → Memory Index → Grounded Answer
```

## Scope and safety

- Do not commit API keys, tokens, Provider URLs, `.env` files, private images, private evaluation outputs, databases, recordings, or personal filesystem paths.
- Use only public synthetic fixtures and the manifest-backed files under `demo_assets/public/` for reviewable tests and demos.
- Do not add local model inference, GPU/CPU/edge serving, model containers, production deployment, load balancing, or capacity claims. Existing Docker Mock material is historical test evidence, not a product deployment route.
- Keep implemented behavior, deterministic Mock behavior, external Provider observations, and planned work explicitly separate.

## Local development checks

The repository uses an in-process Mock contract; it does not need an API key, a model endpoint, Docker, or private pictures.

```bash
python -m venv .venv
.venv/bin/python -m pip install -e "./backend[dev]"
.venv/bin/ruff format --check backend eval scripts
.venv/bin/ruff check backend eval scripts
.venv/bin/pytest -q backend
.venv/bin/python scripts/check_repository_consistency.py
.venv/bin/python eval/run_core_eval.py \
  --fixtures eval/fixtures/core_v2.jsonl \
  --output /tmp/core_v2_mock.jsonl
.venv/bin/python eval/verify_core_v2_reproducibility.py
.venv/bin/python eval/build_day26_benchmark.py --check-contract
.venv/bin/python scripts/check_mvp_candidate.py --require-git-head
.venv/bin/python scripts/check_day27_governance.py
.venv/bin/python scripts/check_day28_release.py --require-tag
```

`core_v2` contains only frozen public synthetic cards. It verifies contracts such as schema, citations, refusal handling, cache behavior, and deterministic snapshots; it does not establish real-vision quality, Provider performance, or online capacity.

## Pull requests

1. Keep a change narrow and explain its affected pipeline stage and failure boundary.
2. Add or update a deterministic test when observable behavior changes.
3. Update the relevant report, issue log, and open-question entry when the change closes a real problem or creates a new limitation.
4. Run the checks above. The GitHub workflow repeats only Mock-safe checks.
5. Use the pull-request checklist and redact all logs before posting them.

For security-sensitive findings, follow [SECURITY.md](SECURITY.md) rather than attaching sensitive material to an issue or pull request.
