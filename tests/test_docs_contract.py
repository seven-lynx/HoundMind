"""`docs/` against the tree — the checks that keep an audit from being a one-off.

`tests/test_api_routes.py` holds the route table to the contract; this does the same job for the
documentation. Every page is listed in an index, every relative link resolves, every fence closes,
no page cites a gitignored path, and every `settings.<section>.<field>` a page names exists in the
shipped `config/settings.jsonc` or the schema behind it.

A page that deliberately names a *removed* key says so on the same line ("removed", "gone",
"deleted", "no longer"), which is how the migration stubs in `FEATURES_GUIDE.md` §21/§24/§25 keep
their did-you-mean notes without tripping this file.
"""

from __future__ import annotations

import re
from pathlib import Path

import json5

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = REPO_ROOT / "docs"
INDEX = DOCS / "README.md"
PIDOG_INDEX = DOCS / "pidog" / "INDEX.md"
SETTINGS = REPO_ROOT / "config" / "settings.jsonc"
SCHEMA = REPO_ROOT / "src" / "houndmind_ai" / "kernel" / "config_schema.py"
ARCHITECTURE = DOCS / "ARCHITECTURE.md"
BRANDING = DOCS / "branding"
ACCEPTANCE = DOCS / "ACCEPTANCE.md"
TOOLS = REPO_ROOT / "src" / "tools"
TOOLS_PAGE = DOCS / "TOOLS.md"
INSTALL = DOCS / "INSTALL.md"
WEB = REPO_ROOT / "src" / "houndmind_ai" / "services" / "web"
PACKAGES = REPO_ROOT / "src" / "houndmind_ai"

STATUSES = {"contract", "design", "reference", "guide", "runbook", "index", "historical"}
STATUS_LINE = re.compile(r"^Status:\s*\*\*([a-z]+)\*\*", re.MULTILINE)
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"^\s*```+(.*)$")
LOCAL_ONLY = re.compile(r"`(?:\.clinerules|\.houndmind-local|\.github/skills)/")
SETTING = re.compile(r"`settings\.([a-z0-9_]+)\.([a-z0-9_.]+)`")
REMOVED_WORDS = ("removed", "gone", "deleted", "no longer")
TOOL_SECTION = re.compile(r"^## \d+\. `([a-z0-9_]+)`\s*$", re.MULTILINE)
TITLE = re.compile(r"^#{1,6}\s+(.*)$")
EMOJI_RANGES = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF))
EMOJI_JOINERS = {"\u200d", "\ufe0f"}


def pages() -> list[Path]:
    return sorted(path for path in DOCS.rglob("*.md") if path.is_file())


def label(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def test_every_page_declares_a_status() -> None:
    """A page without a `Status:` line does not say who it binds, so it cannot be quoted safely."""
    problems = []
    for page in pages():
        match = STATUS_LINE.search(page.read_text(encoding="utf-8"))
        if match is None or match.group(1) not in STATUSES:
            problems.append(label(page))
    assert not problems, f"missing or unknown Status header: {problems}"


def test_every_page_is_listed_in_an_index() -> None:
    """`docs/README.md` for the top level, `docs/pidog/INDEX.md` for the reference set."""
    root_index = INDEX.read_text(encoding="utf-8")
    pidog_index = PIDOG_INDEX.read_text(encoding="utf-8")
    problems = []
    for page in pages():
        if page in (INDEX, PIDOG_INDEX):
            continue
        index = pidog_index if page.parent.name == "pidog" else root_index
        if page.name not in index:
            problems.append(label(page))
    assert not problems, f"page not reachable from its index: {problems}"


_NUMBER_WORDS = {
    24: "Twenty-four",
    25: "Twenty-five",
    26: "Twenty-six",
    27: "Twenty-seven",
    28: "Twenty-eight",
    29: "Twenty-nine",
    30: "Thirty",
    31: "Thirty-one",
    32: "Thirty-two",
    33: "Thirty-three",
}
INDEX_COUNT = re.compile(r"^([A-Z][a-z]+(?:-[a-z]+)?) documents plus one reference set", re.MULTILINE)


def test_the_index_states_the_number_of_documents_it_links() -> None:
    """The intro's count is the tables' own promise, so derive it from the links.

    The sentence drifted from 23 to 24 while pages were added, so the tree is the authority:
    every markdown link in `docs/README.md` other than the pidog reference set is a document.
    """
    text = INDEX.read_text(encoding="utf-8")
    match = INDEX_COUNT.search(text)
    assert match is not None, "docs/README.md no longer states the document count"
    linked = {
        target.split("#", 1)[0]
        for target in LINK.findall(text)
        if target.split("#", 1)[0].endswith(".md")
    }
    documents = linked - {"pidog/INDEX.md"}
    expected = _NUMBER_WORDS.get(len(documents))
    assert expected is not None, f"add {len(documents)} to _NUMBER_WORDS"
    assert match.group(1) == expected, (
        f"docs/README.md says {match.group(1)} documents; its tables link {len(documents)}"
    )


def test_release_goals_checklist_names_a_proof_for_every_goal() -> None:
    """RR-01: every release goal carries a runnable command or a dated owner run."""
    goals = DOCS / "RELEASE_GOALS.md"
    assert goals.is_file(), "docs/RELEASE_GOALS.md is missing"
    text = goals.read_text(encoding="utf-8")
    assert "Status: **reference**" in text
    rows = [line for line in text.splitlines() if re.match(r"^\|\s*\d+\s*\|", line)]
    assert len(rows) >= 8, f"release goals table has only {len(rows)} goal row(s)"
    for row in rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert len(cells) == 4, f"malformed release goal row: {row}"
        proof = cells[2]
        assert proof not in ("", "-", "TBD"), f"goal {cells[0]} has no proof"
        assert "`" in proof or "dated owner run" in proof, (
            f"goal {cells[0]} has neither a command nor a dated owner run: {proof}"
        )
    for name in re.findall(r"tests/test_[a-z0-9_]+\.py", text):
        assert (REPO_ROOT / name).is_file(), f"release goals name a missing test file: {name}"
    assert "RELEASE_GOALS.md" in INDEX.read_text(encoding="utf-8"), "docs/RELEASE_GOALS.md is not indexed"
def test_privacy_policy_covers_assistant_outbound_data() -> None:
    """RR-16: the opt-in assistant's outbound data has a tracked, indexed policy."""
    privacy = DOCS / "PRIVACY.md"
    assert privacy.is_file(), "docs/PRIVACY.md is missing"
    text = privacy.read_text(encoding="utf-8")
    assert "Status: **reference**" in text
    for needle in (
        "modules.assistant",
        "settings.assistant.base_url",
        "settings.assistant.system_prompt",
        "settings.assistant.api_key_env",
        "settings.assistant.api_key_path",
        "settings.voice_assistant.stt.backend",
        "settings.voice_assistant.stt.vosk_model_path",
        "device token",
    ):
        assert needle in text, f"docs/PRIVACY.md does not mention {needle}"
    assert "PRIVACY.md" in INDEX.read_text(encoding="utf-8"), "docs/PRIVACY.md is not indexed"
def test_backup_guide_covers_user_data() -> None:
    """RR-32: backup and restore of config, places, routines and face data is documented."""
    backup = DOCS / "BACKUP.md"
    assert backup.is_file(), "docs/BACKUP.md is missing"
    text = backup.read_text(encoding="utf-8")
    assert "Status: **guide**" in text
    for needle in (
        "config/settings.jsonc",
        "data/home_map.json",
        "data/calibration.json",
        "~/.houndmind/places.json",
        "~/.houndmind/places/views/",
        "~/.houndmind/routines/",
        "~/.houndmind/face/",
        "systemctl stop houndmind",
        "systemctl start houndmind",
    ):
        assert needle in text, f"docs/BACKUP.md does not mention {needle}"
    assert "BACKUP.md" in INDEX.read_text(encoding="utf-8"), "docs/BACKUP.md is not indexed"
    install = (DOCS / "INSTALL.md").read_text(encoding="utf-8")
    assert "BACKUP.md" in install, "docs/INSTALL.md does not link docs/BACKUP.md"
def test_release_artifacts_are_documented_as_unsigned() -> None:
    """RR-17: no code signing, so the notes and install guide must say artifacts are unsigned."""
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased = changelog.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
    assert "unsigned" in unreleased.lower(), (
        "CHANGELOG.md [Unreleased] does not say artifacts are unsigned"
    )
    install = (DOCS / "INSTALL.md").read_text(encoding="utf-8")
    assert "unsigned" in install.lower(), "docs/INSTALL.md does not say artifacts are unsigned"
def _png_size(path: Path) -> tuple[int, int]:
    """Width and height from the IHDR chunk; a PNG header is fixed-width, so no image library."""
    header = path.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", f"not a PNG: {path.name}"
    return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")


def test_brand_baseline_is_documented_and_pinned() -> None:
    """RR-25 and RR-27: the palette, wordmark stack and canonical assets are a tracked contract."""
    page = BRANDING / "README.md"
    assert page.is_file(), "docs/branding/README.md is missing"
    text = page.read_text(encoding="utf-8")
    assert "Status: **reference**" in text, "brand page does not declare its status"
    for token in (
        "`--ink` | `#0B1014` | `#F6F4EF`",
        "`--amber` | `#F0A53A` | `#9C600F`",
        "`--amber-deep` | `#B8732A` | `#C8862A`",
        "`--teal` | `#3FBFA0` | `#147A63`",
        "`--text` | `#E9EEF3` | `#1B2027`",
        "`--muted` | `#8FA0B0` | `#5B6572`",
        "`--rose` | `#E0555E` | `#B2333C`",
    ):
        assert token in text, f"brand palette row missing or drifted: {token}"
    for needle in (
        "**Wordmark**: `Space Grotesk Bold` or `Segoe UI Bold`",
        "`Cascadia Mono`",
        "`Hound` in `#0B1014` (light surface) / `#F0A53A` (dark surface)",
        "`Mind` accented in `#147A63` (light surface) / `#3FBFA0` (dark surface)",
    ):
        assert needle in text, f"brand wordmark documentation missing or drifted: {needle}"
    for name in (
        "mark.svg",
        "mark-mono.svg",
        "logo.svg",
        "favicon.svg",
        "icon-512.png",
        "social-card.svg",
        "social-card.png",
    ):
        asset = BRANDING / name
        assert asset.is_file() and asset.stat().st_size > 0, f"canonical brand asset missing: {name}"
        assert name in text, f"canonical asset not named on the brand page: {name}"
    assert _png_size(BRANDING / "social-card.png") == (1200, 630), "social card must be 1200x630"
    assert "branding/README.md" in INDEX.read_text(encoding="utf-8"), "brand page is not indexed"
    for name in ("icon-192.png", "icon-512.png", "favicon.ico"):
        asset = WEB / name
        assert asset.is_file() and asset.stat().st_size > 0, f"web console icon missing: {name}"
def test_uninstall_is_documented() -> None:
    """RR-09: docs/INSTALL.md documents uninstall, and the user guide points at it."""
    install = (DOCS / "INSTALL.md").read_text(encoding="utf-8")
    assert "## Uninstalling" in install, "docs/INSTALL.md has no Uninstalling section"
    assert "[Uninstalling](#uninstalling)" in install, "Contents list does not link Uninstalling"
    for needle in (
        "sudo systemctl disable --now houndmind",
        "/etc/systemd/system/houndmind.service",
        "rm -rf ~/HoundMind",
        "rm -rf ~/.houndmind",
        "places/views/",
        "api_token",
        "~/pidog/sounds",
        "dtoverlay=hifiberry-dac",
    ):
        assert needle in install, f"docs/INSTALL.md uninstall instructions omit {needle}"
    guide = (DOCS / "user-guide.md").read_text(encoding="utf-8")
    assert "INSTALL.md#uninstalling" in guide, "user guide does not point at the Uninstalling section"


def test_uninstall_clean_env_proof_is_recorded() -> None:
    """RR-09: a dated clean-environment run records install, run and uninstall."""
    install = (DOCS / "INSTALL.md").read_text(encoding="utf-8")
    assert "### Clean-environment proof (2026-12-23)" in install, "dated clean-env proof is missing"
    for needle in (
        "pip install --ignore-requires-python",
        "houndmind_ai.main --dry-run",
        "pip uninstall -y houndmind",
        "ModuleNotFoundError: No module named 'houndmind_ai'",
    ):
        assert needle in install, f"clean-environment proof omits {needle}"


def test_every_relative_link_resolves() -> None:
    """A link is a promise. An anchor-only link is skipped; a path must exist on disk."""
    problems = []
    for page in pages():
        for target in LINK.findall(page.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#", 1)[0]
            if not path:
                continue
            if not (page.parent / path).exists():
                problems.append(f"{label(page)} -> {target}")
    assert not problems, f"broken relative link: {problems}"


def test_every_fence_closes() -> None:
    """A language-tagged fence inside an open block is the bug class this catches.

    A closing fence must have no info string. When one does, the block that opened earlier never
    closed and every heading after it renders as code — which is how two reference pages used to
    lose half their headings.
    """
    problems = []
    for page in pages():
        opened = False
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            match = FENCE.match(line)
            if match is None:
                continue
            info = match.group(1).strip()
            if not opened:
                opened = True
            elif info:
                problems.append(f"{label(page)}:{number} opens a tagged fence while one is open")
            else:
                opened = False
        if opened:
            problems.append(f"{label(page)}: last fence is never closed")
    assert not problems, "; ".join(problems)


def test_no_page_cites_a_local_only_path() -> None:
    """`.clinerules/`, `.houndmind-local/` and `.github/skills/` are gitignored.

    A tracked page that points at one is broken for every reader but its author. A page may still
    *name* one while explaining that it is excluded, which is what the `gitignored` escape is for.
    """
    problems = []
    for page in pages():
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            if "gitignored" in line.lower():
                continue
            match = LOCAL_ONLY.search(line)
            if match is not None:
                problems.append(f"{label(page)}:{number} cites {match.group(0)[1:-1]}")
    assert not problems, "; ".join(problems)


def _shipped_settings() -> dict:
    return json5.loads(SETTINGS.read_text(encoding="utf-8")).get("settings", {})


def _schema_fields() -> set[str]:
    """Every key name the validator knows, read from the schema source.

    Loose on purpose: it answers "has this project ever defined a key by this name", not "is it in
    the right section". A name that exists nowhere is the failure this catches.
    """
    text = SCHEMA.read_text(encoding="utf-8")
    return set(re.findall(r'"([a-z][a-z0-9_]*)"\s*:', text))


def _resolves(node: object, parts: list[str]) -> bool:
    for part in parts:
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def test_no_page_claims_the_installer_issues_the_token() -> None:
    """`services/auth.py::TokenStore.ensure()` creates the token; nothing else does.

    A page that says the installer writes `~/.houndmind/api_token` sends an operator to a file that
    does not exist until the runtime has started once, and `scripts/installer_core.py` never touches
    it. The claim lived in `FEATURES_GUIDE.md` and `GLOSSARY.md` long after the code settled (#16).
    """
    offenders: list[str] = []
    for page in pages():
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            if "install-issued" in line or "installer pre-creates" in line:
                offenders.append(f"{label(page)}:{number}")
    assert offenders == [], f"the installer does not issue the device token: {offenders}"


PACKAGE_ROW = re.compile(r"^ {2}([a-z_][a-z0-9_]*)/\s+(.*)$")


def _package_rows(layout: str) -> dict[str, list[str]]:
    """The package rows of the tree, unwrapped: a long row continues on lines indented under it."""
    rows: dict[str, list[str]] = {}
    current = ""
    for line in layout.splitlines():
        match = PACKAGE_ROW.match(line)
        if match:
            current = match.group(1)
            rows[current] = match.group(2).split()
        elif current and line.startswith(" " * 14):
            rows[current].extend(line.split())
    return rows


def _modules_the_listing_omits(layout: str) -> dict[str, list[str]]:
    """Every module a package ships, checked against the row that is meant to name it.

    A package with no row at all is a finding too: the page reads as an inventory, so an absent row
    says the package does not exist.
    """
    rows = _package_rows(layout)
    omitted: dict[str, list[str]] = {}
    for package in sorted(PACKAGES.iterdir()):
        if not (package / "__init__.py").is_file():
            continue
        shipped = sorted(path.name for path in package.glob("*.py") if path.name != "__init__.py")
        missing = [name for name in shipped if name not in rows.get(package.name, [])]
        if missing or package.name not in rows:
            omitted[package.name] = missing
    return omitted


def test_the_architecture_listing_names_every_shipped_file() -> None:
    """§2 is the "where does this live" page, so an unlisted file reads as one that does not exist.

    The block drifted three times — `kernel/` (#68), `src/tools/` plus the web app (#359), and the package rows (#364) — because
    nothing but a reviewer's eye compared it with the tree. This is that eye, in the shape the rest of
    this file already uses: the page may explain a file, but it may not leave one out.
    """
    text = ARCHITECTURE.read_text(encoding="utf-8")
    layout = text[text.index("src/houndmind_ai/") : text.index("src/tools/")]
    tools_block = text[text.index("src/tools/") : text.index("```", text.index("src/tools/"))]
    # The web listing wraps onto a second line, so the whole `services/` row is the block to search.
    services_start = text.index("services/   api.py")
    web_block = text[services_start : text.index("```", services_start)]

    missing_packages = _modules_the_listing_omits(layout)
    assert missing_packages == {}, (
        f"package rows missing from the ARCHITECTURE listing: {missing_packages}"
    )
    tools = sorted(path.stem for path in TOOLS.glob("*.py") if path.stem != "__init__")
    missing_tools = [name for name in tools if f"{name}.py" not in tools_block]
    web = sorted(path.name for path in WEB.iterdir() if path.is_file())
    missing_web = [name for name in web if name not in web_block]

    assert missing_tools == [], f"src/tools/ entries missing from ARCHITECTURE.md §2: {missing_tools}"
    assert missing_web == [], f"services/web/ files missing from ARCHITECTURE.md §2: {missing_web}"
    assert "panels/" in web_block, "the panel split is part of the listing"


def test_cited_settings_keys_exist() -> None:
    """A `settings.<section>.<field>` a page names must resolve, or the page cost a user a load error."""
    shipped = _shipped_settings()
    known = _schema_fields()
    problems = []
    for page in pages():
        lines = page.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            # A removal note may wrap onto the next line, so look one either side before judging.
            window = " ".join(lines[max(0, index - 1) : index + 2]).lower()
            if any(word in window for word in REMOVED_WORDS):
                continue
            for section, rest in SETTING.findall(line):
                if section not in shipped:
                    continue  # the section ships from schema defaults only; nothing to compare
                parts = rest.split(".")
                if _resolves(shipped[section], parts) or parts[-1] in known:
                    continue
                problems.append(f"{label(page)}:{index + 1} settings.{section}.{rest}")
    assert not problems, f"settings key that exists nowhere: {problems}"


def test_every_tool_has_a_section_in_the_tools_page() -> None:
    """`docs/TOOLS.md` calls itself the catalogue, so a tool with no section is a tool nobody finds.

    The page drifted while every other gate stayed green: `validate_routines` shipped in `84b8540`
    (#427) and the soak harness in `ebe64e0`/`ffec819` (#434, #435) with no row and no section, and
    `tests/test_the_architecture_listing_names_every_shipped_file` guards `docs/ARCHITECTURE.md` §2
    only. This is the same eye for the page an operator actually opens, and it holds the Contents
    list to the sections so a new section is reachable by anchor as well.
    """
    text = TOOLS_PAGE.read_text(encoding="utf-8")
    sections = TOOL_SECTION.findall(text)
    tools = sorted(path.stem for path in TOOLS.glob("*.py") if path.stem != "__init__")
    missing = [name for name in tools if name not in sections]
    assert missing == [], f"src/tools/ entries with no section in docs/TOOLS.md: {missing}"
    unlisted = [name for name in sections if f"[`{name}`]" not in text]
    assert unlisted == [], f"a section with no row in the Contents list: {unlisted}"


def _title_has_emoji(title: str) -> bool:
    for char in title:
        code = ord(char)
        if char in EMOJI_JOINERS or any(low <= code <= high for low, high in EMOJI_RANGES):
            return True
    return False


def test_no_docs_heading_carries_emoji() -> None:
    """An emoji in a heading is a slug, a grep and a screen-reader label read differently (#457)."""
    problems: list[str] = []
    for page in pages():
        inside = False
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            if FENCE.match(line):
                inside = not inside
                continue
            if inside:
                continue
            match = TITLE.match(line)
            if match and _title_has_emoji(match.group(1)):
                problems.append(f"{label(page)}:{number}")
    assert problems == [], f"docs heading with an emoji: {problems}"


def test_install_documents_how_to_roll_back_an_upgrade() -> None:
    """RR-10: the rollback path is a procedure, not a deleted paragraph.

    Rolling back is the one upgrade path that has to restore files an upgrade changed - the
    pre-upgrade config, because a key the newer build added is an unknown-key load error on the
    older one. The section and every step are pinned so a rewrite cannot drop a step.
    """
    text = INSTALL.read_text(encoding="utf-8")
    assert "## Rolling back an upgrade" in text
    assert "[Rolling back an upgrade](#rolling-back-an-upgrade)" in text
    for step in (
        "sudo systemctl stop houndmind",
        "git -C ~/HoundMind checkout v2026.11.16",
        "scripts/install_houndmind.sh",
        "cp config/settings.jsonc.bak config/settings.jsonc",
        "cp -a ~/.houndmind.bak ~/.houndmind",
        "sudo systemctl start houndmind",
    ):
        assert step in text, f"rolling back an upgrade lost a step: {step}"
    assert "Rollback proof (2026-12-23)" in text
    for marker in (
        "routines ['minimal'] refusals 0",
        "places ['kitchen'] refusals 0",
        "config.settings.localization: unknown key",
    ):
        assert marker in text, f"rollback proof lost a marker: {marker}"
def test_built_wheel_acceptance_is_recorded() -> None:
    """RR-07: a built artifact must be installed and exercised, not merely built.

    The run is dated output from a clean virtual environment. Pin the page, its index row and the
    markers that prove the installed entry point, config validator and packaged web assets ran.
    """
    text = ACCEPTANCE.read_text(encoding="utf-8")
    assert "Status: **guide**" in text
    assert "[`ACCEPTANCE.md`](ACCEPTANCE.md)" in INDEX.read_text(encoding="utf-8")
    assert "## Wheel acceptance (2026-12-23)" in text
    wheel = text.split("## Sdist acceptance (2026-12-23)", 1)[0]
    for marker in (
        "houndmind-2026.11.16-py3-none-any.whl",
        "Dry run: 38 modules built, nothing started, no tick",
        "0 error(s), 0 warning(s)",
        "web files 24",
        "icon-192.png",
    ):
        assert marker in wheel, f"wheel acceptance lost a marker: {marker}"


def test_built_sdist_acceptance_is_recorded() -> None:
    """RR-07: the source distribution is installed and exercised from a clean environment too."""
    text = ACCEPTANCE.read_text(encoding="utf-8")
    assert "## Sdist acceptance (2026-12-23)" in text
    sdist = text.split("## Sdist acceptance (2026-12-23)", 1)[1]
    for marker in (
        "houndmind-2026.11.16.tar.gz",
        "Building wheel for houndmind (pyproject.toml): finished with status 'done'",
        "Dry run: 38 modules built, nothing started, no tick",
        "0 error(s), 0 warning(s)",
        "web files 24",
    ):
        assert marker in sdist, f"sdist acceptance lost a marker: {marker}"

def test_product_page_and_preview_card_are_pinned() -> None:
    """RR-28: a product page without its download routes or preview card is not a landing page."""
    product = DOCS / "PRODUCT.md"
    card = DOCS / "branding" / "social-card.png"
    card_svg = DOCS / "branding" / "social-card.svg"
    assert product.is_file(), "docs/PRODUCT.md is the product page"
    text = product.read_text(encoding="utf-8")
    match = STATUS_LINE.search(text)
    assert match is not None and match.group(1) == "reference", "the product page declares its Status"
    assert "PRODUCT.md" in INDEX.read_text(encoding="utf-8"), "docs/README.md indexes the product page"
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject)
    assert version is not None, "pyproject.toml declares the release version"
    v = version.group(1)
    routes = (
        "https://github.com/seven-lynx/HoundMind/releases/latest",
        f"https://github.com/seven-lynx/HoundMind/releases/tag/v{v}",
        "https://github.com/seven-lynx/HoundMind/archive/refs/heads/main.tar.gz",
        "https://github.com/seven-lynx/HoundMind",
    )
    missing = [route for route in routes if route not in text]
    assert missing == [], f"the product page is missing download routes: {missing}"
    assert f"v{v}" in text, f"the product page names the current release v{v}"
    assert "branding/social-card.png" in text, "the product page links the preview card"
    assert card_svg.is_file(), "docs/branding/social-card.svg is the card source"
    data = card.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "the preview card is a PNG"
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    assert (width, height) == (1200, 630), f"the preview card is 1200x630, got {width}x{height}"



