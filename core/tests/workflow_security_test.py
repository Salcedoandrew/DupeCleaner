# Regression tests for CI token handling (2026-12 token audit).
#
# The app itself stores no API tokens; the only tokens in this repo are
# GitHub Actions ones (the implicit GITHUB_TOKEN and the TX_TOKEN secret
# used to push translation sources to Transifex). These tests pin the
# workflow properties that keep those tokens from being stolen by code
# that runs in CI (dependency installs, pre-commit hooks, build scripts):
#
# * every workflow declares least-privilege ``permissions`` so the
#   GITHUB_TOKEN is read-only unless a job explicitly needs more;
# * ``actions/checkout`` never persists the GITHUB_TOKEN in .git/config
#   (``persist-credentials: false``), where later steps could read it;
# * third-party actions are pinned to a full commit SHA, not a mutable
#   tag;
# * the Transifex client (which runs with TX_TOKEN in its environment)
#   is a pinned release tarball verified against a pinned SHA-256,
#   never ``curl ... | bash`` from a moving branch.

import re
from pathlib import Path

import pytest

WORKFLOWS_DIR = Path(__file__).resolve().parents[2] / ".github" / "workflows"

pytestmark = pytest.mark.skipif(
    not WORKFLOWS_DIR.is_dir(),
    reason="workflow files not present (e.g. running from an sdist)",
)


def _workflows():
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(WORKFLOWS_DIR.glob("*.yml"))}


def test_every_workflow_declares_least_privilege_permissions():
    for name, text in _workflows().items():
        # Top-level (unindented) permissions block.
        assert re.search(r"^permissions:", text, re.MULTILINE), f"{name} has no top-level permissions block"
        assert "contents: read" in text, f"{name} does not restrict the GITHUB_TOKEN to contents: read"
        assert "write-all" not in text, f"{name} grants write-all"


def test_checkout_never_persists_github_token():
    for name, text in _workflows().items():
        checkouts = text.count("actions/checkout@")
        assert text.count("persist-credentials: false") >= checkouts, (
            f"{name}: every checkout must set persist-credentials: false "
            "so the GITHUB_TOKEN is not left in .git/config for later steps"
        )


def test_third_party_actions_pinned_to_commit_sha():
    for name, text in _workflows().items():
        for ref in re.findall(r"uses:\s*(\S+)", text):
            assert re.search(r"@[0-9a-f]{40}$", ref), f"{name}: action {ref!r} is not pinned to a full commit SHA"


def test_no_pipe_to_shell_installs():
    for name, text in _workflows().items():
        assert not re.search(r"curl[^|\n]*\|\s*(bash|sh)\b", text), f"{name} pipes a download into a shell"


def test_transifex_client_is_pinned_and_checksum_verified():
    text = _workflows()["tx-push.yml"]
    assert "TX_TOKEN" in text  # the secret this protects
    assert re.search(r"TX_SHA256:\s*\"[0-9a-f]{64}\"", text), "tx tarball SHA-256 must be pinned in the workflow"
    assert "sha256sum -c" in text, "tx tarball must be checksum-verified before use"
