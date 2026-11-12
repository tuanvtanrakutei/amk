# Working in this repository

The contribution rules apply to agents too, the test scope rule among them: a small change whose own
tests already pass runs only those test files, `build_stage_cards.py --check` and
`validate_structure.py --package plugins/ak --repository-root .`; the full suite is for a release or a
change that crosses many scripts, and CI runs it as CONTRIBUTING.md describes. Say in the report which
tests ran.

@CONTRIBUTING.md
