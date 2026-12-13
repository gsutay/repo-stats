Scripts: `python scripts/update.py` (needs GH_TOKEN from the stats GitHub App; never run with a personal token). Tests: `python -m unittest discover -s tests -v`. Lint: `ruff check scripts tests`, `actionlint`.

Invariants: standard library only; only public, non-fork, non-archived repositories are ever written to data/, badges/ or README.md; never log tokens; pin every action to a full commit SHA. Everything else: README.md.
