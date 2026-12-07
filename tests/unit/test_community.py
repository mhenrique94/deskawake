"""Contratos estáticos dos arquivos de comunidade e governança.

A suíte é headless: lê os arquivos como texto e, quando PyYAML está
disponível, valida a sintaxe das Issue Forms. Nenhum teste acessa a rede.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GITHUB = REPO_ROOT / ".github"
ISSUE_TEMPLATE = GITHUB / "ISSUE_TEMPLATE"
REPO_URL = "https://github.com/mhenrique94/deskawake"
DISCUSSIONS_URL = f"{REPO_URL}/discussions"
ADVISORY_URL = f"{REPO_URL}/security/advisories/new"
CONTACT_EMAIL = "contato@manivasoftware.com.br"

COMMUNITY_FILES = (
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "AGENTS.md",
)


def _text(path: Path | str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _assert_tokens(source: str, tokens: tuple[str, ...]) -> None:
    for token in tokens:
        assert token in source, token


@pytest.mark.parametrize("name", COMMUNITY_FILES)
def test_community_files_exist_and_are_substantial(name):
    source = _text(name)

    assert source.startswith("# "), f"{name} precisa de um título H1"
    assert "\n## " in source, f"{name} precisa de pelo menos uma seção"


@pytest.mark.parametrize("name", ("README.md", "README.en.md"))
def test_readmes_place_badges_below_title(name):
    lines = _text(name).splitlines()

    assert lines[0] == "# DeskAwake"
    after_title = [line for line in lines[1:] if line.strip()]
    badges = []
    for line in after_title:
        if not line.startswith("[!["):
            break
        badges.append(line)

    block = "\n".join(badges)
    assert len(badges) >= 3, "badges ausentes logo abaixo do título"
    assert "actions/workflows/ci.yml/badge.svg" in block
    assert "LICENSE" in block
    assert "pyproject.toml" in block


def test_readmes_link_contribution_guide():
    pt = _text("README.md")
    en = _text("README.en.md")

    assert "## Contribuição" in pt
    assert "## Contributing" in en
    for source in (pt, en):
        _assert_tokens(
            source,
            (
                "CONTRIBUTING.md",
                "CODE_OF_CONDUCT.md",
                "SECURITY.md",
                DISCUSSIONS_URL,
            ),
        )


def test_contributing_documents_development_contract():
    _assert_tokens(
        _text("CONTRIBUTING.md"),
        (
            "English",
            "python3 -m venv --system-site-packages .venv",
            ".venv/bin/pip install pytest",
            "uv sync",
            "dbus-run-session -- .venv/bin/python -m pytest -q",
            "tests/unit",
            "-m slow",
            "tests/conftest.py",
            "desktop-file-validate",
            "appstreamcli validate --no-net",
            "packaging/check-po.sh",
            "packaging/check-version.sh",
            "packaging/build-all.sh",
            "--allow-dirty",
            "packaging/test-deb.sh",
            "bin/deskawake",
            "bin/deskawake-launch",
            "core/environment.py",
            "core/inhibitors.py",
            "core/daemon.py",
            "tests/dbus_contract.py",
            "tests/integration/fakes/",
            "packaging/flatpak/permissions.md",
            ".git/info/exclude",
            "good first issue",
            "help wanted",
            "Conventional Commits",
        ),
    )


def test_security_policy_documents_private_channels():
    _assert_tokens(
        _text("SECURITY.md"),
        (
            ADVISORY_URL,
            CONTACT_EMAIL,
            "0.2",
            "D-Bus",
            "Flatpak",
            "Plasmoid",
            "Não abra",
        ),
    )


def test_code_of_conduct_is_contributor_covenant():
    _assert_tokens(
        _text("CODE_OF_CONDUCT.md"),
        (
            "Contributor Covenant",
            "2.1",
            CONTACT_EMAIL,
            "Aplicação",
            "Nossos padrões",
        ),
    )


def test_agents_documents_governance_invariants():
    _assert_tokens(
        _text("AGENTS.md"),
        (
            "test_flatpak_kit_has_no_manifest",
            "SPEC_MARKERS",
            "test_no_maintainer_scripts",
            "test_daemon_log_lines_are_english",
            "packaging/update-po.sh",
            "core/identity.py",
            "br.com.manivasoftware.DeskAwake",
            "br.com.manivasoftware.deskawake",
            "org.local",
            "--system-site-packages",
            "uv.lock",
            "tests/conftest.py",
            ".git/info/exclude",
            "check-version.sh",
            "Flathub",
            "Refs #",
            "Closes #",
        ),
    )


ISSUE_FORMS = (
    ("bug_report.yml", "bug", ("summary", "steps", "expected", "actual")),
    (
        "feature_request.yml",
        "enhancement",
        ("motivation", "proposal", "impact", "alternatives"),
    ),
    (
        "compatibility_report.yml",
        "compatibility",
        ("distro", "desktop", "session", "channel", "backend", "verify"),
    ),
)


@pytest.mark.parametrize("name,label,fields", ISSUE_FORMS)
def test_issue_forms_have_required_structure(name, label, fields):
    source = _text(ISSUE_TEMPLATE / name)

    assert source.startswith("name: ")
    assert f'labels: ["{label}"]' in source
    assert "body:" in source
    assert "type: markdown" in source
    for field in fields:
        assert f"id: {field}" in source, field


def test_issue_form_config_points_to_community_channels():
    source = _text(ISSUE_TEMPLATE / "config.yml")

    assert "blank_issues_enabled: false" in source
    assert DISCUSSIONS_URL in source
    assert ADVISORY_URL in source


def test_pull_request_template_contract():
    _assert_tokens(
        _text(GITHUB / "pull_request_template.md"),
        (
            "## Resumo",
            "## Issue relacionada",
            "Refs #",
            "Closes #",
            "## Tipo de mudança",
            "## Checklist",
            "docs/",
            "segredos",
            "pytest",
        ),
    )


def test_issue_forms_parse_as_yaml():
    yaml = pytest.importorskip("yaml")

    paths = sorted(
        path
        for path in ISSUE_TEMPLATE.glob("*.yml")
        if path.name != "config.yml"
    )
    assert len(paths) == 3, "Issue Forms ausentes"
    for path in paths:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), path
        assert data.get("body"), path


def test_community_links_point_to_this_repository():
    paths = [REPO_ROOT / name for name in COMMUNITY_FILES]
    paths += [REPO_ROOT / "README.md", REPO_ROOT / "README.en.md"]
    paths += sorted(ISSUE_TEMPLATE.glob("*.yml"))
    paths += [GITHUB / "pull_request_template.md"]

    pattern = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
    # Atribuição oficial do Contributor Covenant; o restante é o repositório.
    allowed = {("mhenrique94", "deskawake"), ("mozilla", "diversity")}
    for path in paths:
        for owner, repo in pattern.findall(path.read_text(encoding="utf-8")):
            normalized = (owner, repo.removesuffix(".git"))
            assert normalized in allowed, f"{path}: {owner}/{repo}"
