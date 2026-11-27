## Stage

<!-- Which roadmap stage does this change belong to (e.g. v1.2, v1.4, v1.6)? -->

## What changed

<!-- One paragraph. Link the matching section of docs/PROJECT_PLAN_V2.md if relevant. -->

## Evidence and tests

- [ ] `python -m pytest --cov --cov-fail-under=85` passes locally
- [ ] `python -m ruff check .` and `python -m ruff format --check .` pass
- [ ] `python -m mypy` passes
- [ ] `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build` pass
- [ ] New or changed rules ship positive, negative **and** boundary fixtures
- [ ] `python -m cryptaloom rules validate --fixtures-root .` passes (rule changes)
- [ ] No raw source excerpts, keys, tokens or certificates are stored or logged

## Honesty checklist

- [ ] No hardcoded or synthetic scan results are presented as real findings
- [ ] Every new finding carries evidence type, scope, confidence and limitations
- [ ] `unknown` / `candidate` / `needs_review` is used where evidence is insufficient
- [ ] Docs (`README`, `docs/`, `CHANGELOG.md`) match the code

## Windows / Linux

- [ ] Verified on Windows PowerShell (state the version)
- [ ] States whether POSIX checks ran on a Linux host; GitHub Actions is currently disabled
- [ ] No new dependency on WSL, Docker, Git Bash or admin rights

## Known limitations

<!-- Anything a reviewer must not assume this change proves. -->
