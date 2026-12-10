# Seivings: notes for Claude

Read `HANDOFF.md` first: goal, current state, what already failed and why, and the next step. Update it before ending a working session.

## Working rules

- **Measure before claiming.** Every number in the README comes from a run you can repeat (`benchmarks/bench.py`, tests, fixtures). Label synthetic results as synthetic and report first sight scores before tuning.
- **Prefer silence to guessing.** Heuristics that add information (control marks, verdicts) need a zero false marks test with lookalike traps.
- **Never call the paid API by accident.** Tests use a fake client; `benchmarks/whole_picture.py` only calls the API with `--run` and the owner's approval.
- **Behavior changes need proof.** Snapshot outputs on all test images before a refactor and confirm they are identical after, unless the change is intended.
- **Simplicity first, surgical changes.** The least code that solves the problem; touch only what the task needs; say the assumptions and the check that will prove it before building (from the Karpathy guidelines).
- **Writing style.** No em dashes or en dashes in docs, comments or messages.
- **Releases.** The owner publishes GitHub releases; this session cannot. Bump the version in `pyproject.toml`, `src/seivings/__init__.py` and `plugin/.claude-plugin/plugin.json` together.

## Commands

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev,mcp]"
pytest -q                          # 93 pass, 2 skipped here (live API, opt in; desktop clipboard, Windows and Mac only)
python benchmarks/bench.py         # must match the table in README.md
claude plugin validate plugin      # plugin and marketplace manifests
node extension/test.cjs extension/dist tests/fixtures   # after python extension/build.py
node web/text.test.mjs             # browser engine rules
```
