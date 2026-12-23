# HoundMind Release Goals

Status: **reference** — what a release must prove, the command or dated run behind each goal, and
where that proof is taken.
Pairs with: [`TESTING.md`](TESTING.md) (what CI can and cannot prove), [`HARDWARE_TEST.md`](HARDWARE_TEST.md)
(the read-only and motion device ladder), [`INSTALL.md`](INSTALL.md) (the clean install).

A release is ready only when every goal below has a proof taken at the tag commit, or a dated
owner run recorded in the tag's `CHANGELOG.md` section. A proof that cannot fail is not a proof,
and a goal with no proof blocks the tag.

| # | Goal | Proof | Taken |
|---|---|---|---|
| 1 | The supported source has no lint findings | `python -m ruff check src` | CI, tag commit |
| 2 | The hardware-free suite passes on the supported interpreter | `pytest -q` | CI, Python 3.11, tag commit |
| 3 | Types check | `mypy src --ignore-missing-imports` | CI, tag commit |
| 4 | A wheel and sdist build from the tree | `python -m build --sdist --wheel` | CI, tag commit |
| 5 | The docs index, links and commands match the tree | `pytest -q tests/test_docs_contract.py tests/test_docs_anchors.py` | CI, tag commit |
| 6 | The interpreter range and dependency mirrors agree with `pyproject.toml` | `pytest -q tests/test_python_support.py tests/test_dependency_mirrors.py` | CI, tag commit |
| 7 | A clean supported install reaches the console | `python -m tools.installer_verify --run-chain` with a dated log | dated owner run, Pi 4 Bookworm |
| 8 | The read-only hardware ladder passes | `python -m tools.hardware_checkup --skip-motion` exits 0 with four valid sensors, dated log | dated owner run, Pi 4 Bookworm |
| 9 | The shipped defaults are justified by the safety soak or stay off | 30-minute soak record per [`HARDWARE_TEST.md` §12](HARDWARE_TEST.md#12-thermal-and-power-soak), or the release notes state `safety.enabled` stays false | dated owner run / release notes |
| 10 | Version and changelog agree at the tag | `git show --stat vYYYY.MM.DD` shows the three-file bump and the tag's `CHANGELOG.md` section | release commit |

The three-file bump is `pyproject.toml`'s `version`, the `Release:` line in `README.md`, and the
top `CHANGELOG.md` section, as `docs/README.md` states. CI is `.github/workflows/ci.yml`: the
`lint_test`, `mypy` and `package` jobs are the commands in rows 1-4, and pytest carries rows 5-6.
Rows 7-9 are the claims CI cannot make ([`TESTING.md` §"What CI cannot prove"](TESTING.md#what-ci-cannot-prove)); the tag
may not claim them without the dated log.
