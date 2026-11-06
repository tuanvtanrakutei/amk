# Contributing

Thank you for improving the Access Modernization Kit.

## Before opening a change

- Do not include real Access databases, SQL data, credentials, DSNs, customer documents, screenshots, or app-specific facts.
- Use synthetic fixtures with invented names and values.
- Preserve the canonical five-phase analyst instruction.
- Keep CodeWiki as an architectural acknowledgement only; do not introduce it as a dependency or vendor its source.
- Keep workers isolated and coordinator-only merge intact.

## Development setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r plugins/ak/requirements-dev.txt
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r plugins/ak/requirements-dev.txt
```

Only live Access extraction (`extract_access.ps1` and the `capture_*` PowerShell scripts) needs
Windows. CI runs the suite on Windows, Linux and macOS.

## Validation

The full suite, run by CI on every pull request and by `check_release.py` before a release:

```powershell
python -m compileall -q scripts
python plugins/ak/scripts/validate_structure.py --package plugins/ak --repository-root .
python -m pytest -q
```

**Test scope.** A small change whose own tests already pass runs only those test files, `build_stage_cards.py --check` and `validate_structure.py --package plugins/ak --repository-root .`. The full suite (about 20 minutes, 3600 tests) is for a release (`check_release.py`) or a change that crosses many scripts; CI runs it on every PR. Say in the report which tests ran.

```powershell
python -m pytest -q plugins/ak/tests/test_<the changed script>.py
python plugins/ak/modernize/scripts/build_stage_cards.py --check
python plugins/ak/scripts/validate_structure.py --package plugins/ak --repository-root .
```

If a change touches Access automation, also parse `plugins/ak/scripts/extract_access.ps1` with PowerShell and report whether executable COM/DAO extraction was actually tested. Never imply that dry-run validation proves live extraction.

## Change rules

- Update schemas, examples, scripts, references, and validators together when changing a contract.
- Update `plugins/ak/specifications/package.json` and `CHANGELOG.md` for a release-worthy change.

## Releases

Before tagging, run the release check with the reference set:

```bash
AK_REFERENCE_SET=<folder holding the reference phase documents> python plugins/ak/scripts/check_release.py
```

It stops when the version differs between any of the places it is written (the plugin manifests, the marketplace, the package specification, `CITATION.cff`, the changelog's top entry, the investigate skill's heading), and when the three tests that calibrate the phase contract against the reference set fail or do not run. Those tests read customer documents that cannot be in this repository, so they skip on every pull request; the release is where they must pass. On a machine without the set, `--skip-reference "<reason>"` releases without them and prints the reason, which the release notes repeat.
- Keep `plugins/ak/skills/investigate/SKILL.md` under 500 lines and move detailed conditional guidance to `plugins/ak/references/`.
- Use source-backed evidence for legacy-system behavior and label assumptions clearly.
- Preserve backward compatibility when practical; document deliberate breaks.

## Pull requests

Describe scope, validation performed, untested runtime paths, security impact, and whether output contracts changed. A passing CI run does not authorize access to live databases or proprietary corpora.

By submitting a contribution, you agree that it is licensed under Apache License 2.0 as described in the repository license.
