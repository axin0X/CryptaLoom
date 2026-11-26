# Minimal working rule pack (contributor example)

This pack is intentionally small: one Python rule, three fixtures and no
runtime side effects. It lives outside `src/cryptaloom/rules/packs/`, so it is
**not loaded by CryptaLoom** until a contributor deliberately moves it there.
It exists so you can copy the shape, run the validator, and see exactly what a
complete rule needs.

## Validate it

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml --fixtures-root .
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml --fixtures-root .
```

Expected: `validated 1 rule packs (1 rules: 1 api_detection, 0 algorithms, 0 libraries)`.

Remove `tests.boundary`, point a fixture at a missing file, or invent a
`rule_id` that already exists to see the validator reject the pack. The
validator uses the same Pydantic model, quality gate and registry uniqueness
check as the runtime loader.

## What each file proves

| File | Purpose |
|---|---|
| `rule-pack.yaml` | One `api_detection` rule with every required field |
| `fixtures/positive.py` | The rule must hit a real `hashlib.sha256(...)` call |
| `fixtures/negative.py` | The whole file must produce zero findings |
| `fixtures/boundary.py` | Dynamic access is deliberately not a hit |

The positive fixture must exercise **every** symbol in the rule. The negative
fixture covers the most common false-positive shapes: comments, strings, a
same-name user function and an unused import. The boundary fixture records a
limit instead of pretending the detector can resolve it.

## Turning this into a core contribution

1. Put the rule in an existing or new pack under
   `src/cryptaloom/rules/packs/`, with a unique `rule_pack_id` and a bumped
   `rule_pack_version`.
2. Put fixtures under `tests/fixtures/detection/python/` and update the
   `tests.*` paths to be repository-root relative.
3. Add the rule to `docs/rules-coverage.md` and update `CHANGELOG.md`.
4. Run the focused checks in `docs/rules-authoring.md` §4, then:

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate --fixtures-root .
.\.venv\Scripts\python.exe -m pytest tests\integration\test_rule_coverage.py -q
```

The pack is data, not code: it cannot register detectors, execute commands or
change the service layer. See `docs/rules-quickstart.md` for the short version
and `docs/rules-authoring.md` for the full contract.
