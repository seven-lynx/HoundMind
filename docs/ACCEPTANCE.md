# Built artifact acceptance

Status: **guide** — how to install a built wheel or sdist into a clean virtual environment and
exercise the installed runtime on a workstation, and the dated runs recorded here.
Pairs with: [`TESTING.md`](TESTING.md), [`INSTALL.md`](INSTALL.md), `pyproject.toml`

An acceptance run proves the files that ship in the wheel or sdist are enough to install and start.
It is not a device run: the installed entry point is exercised with `--dry-run`, so it loads the
config and builds the registry without starting a tick or touching hardware. CI on Python 3.11
remains the compatibility gate; the workstation interpreter here is outside `requires-python` and
is named with each run.

## Procedure

From the repository root in PowerShell:

```powershell
$repo = (Get-Location).Path
.venv-dev\Scripts\python.exe -m build --sdist --wheel
python -m venv "$env:TEMP\hnd-accept-wheel"
& "$env:TEMP\hnd-accept-wheel\Scripts\python.exe" -m pip install --ignore-requires-python "$repo\dist\houndmind-2026.11.16-py3-none-any.whl"
Push-Location $env:TEMP
& "$env:TEMP\hnd-accept-wheel\Scripts\houndmind.exe" --config "$repo\config\settings.jsonc" --dry-run
& "$env:TEMP\hnd-accept-wheel\Scripts\python.exe" -m tools.validate_config --config "$repo\config\settings.jsonc"
Pop-Location
```

No dog is needed and no module ticks. `--ignore-requires-python` is needed only when the
workstation interpreter is outside `>=3.11,<3.14`; record the interpreter with the result.

## Wheel acceptance (2026-12-23)

Run on a Windows workstation with Python 3.14.5 (`.venv-dev`), outside the declared
`>=3.11,<3.14` range, so pip was given `--ignore-requires-python`: the run proves the built
artifact installs and starts offline, while CI on 3.11 remains the compatibility gate.

`.venv-dev\Scripts\python.exe -m build --sdist --wheel` produced
`houndmind-2026.11.16-py3-none-any.whl`. A fresh venv installed it and pip reported
`Successfully installed ... houndmind-2026.11.16 ...`; `pip show houndmind` reported:

```text
Name: houndmind
Version: 2026.11.16
```

From a neutral working directory, the installed entry point and the installed tools package
answered:

```text
> houndmind.exe --config $repo\config\settings.jsonc --dry-run
... INFO houndmind_ai.main: Dry run: 38 modules built, nothing started, no tick
exit 0
> python -m tools.validate_config --config $repo\config\settings.jsonc
0 error(s), 0 warning(s) in $repo\config\settings.jsonc
exit 0
```

The installed package also carried the web console files, not only Python modules:

```text
web files 24
icons ['icon-192.png', 'icon-512.png']
```

## Sdist acceptance (2026-12-23)

The same Windows workstation (Python 3.14.5, outside `requires-python`) installed
`houndmind-2026.11.16.tar.gz` into a second fresh venv with `--ignore-requires-python`. Pip built
the wheel from the sdist and installed it:

```text
Building wheel for houndmind (pyproject.toml): finished with status 'done'
Successfully installed ... houndmind-2026.11.16 ...
exit 0
```

From a neutral working directory, the installed entry point and tools package answered the same
way as the wheel install:

```text
> houndmind.exe --config $repo\config\settings.jsonc --dry-run
... INFO houndmind_ai.main: Dry run: 38 modules built, nothing started, no tick
exit 0
> python -m tools.validate_config --config $repo\config\settings.jsonc
0 error(s), 0 warning(s) in $repo\config\settings.jsonc
exit 0
```

The sdist install also carried the web console files:

```text
web files 24
icons ['icon-192.png', 'icon-512.png']
```
