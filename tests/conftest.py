"""No VS Code command line in tests: gaffyview.code_cli() returns None unless a test sets GIDDY_CODE.
Short claim waits: no VS Code window answers in tests."""
import pytest

from giddy import gaffyview


@pytest.fixture(autouse=True)
def _no_code_cli(monkeypatch):
    monkeypatch.setenv("GIDDY_CODE", "giddy-test-no-code-cli")
    monkeypatch.setattr(gaffyview, "CLAIM_S", 0.05)
    monkeypatch.setattr(gaffyview, "OPEN_S", 10.0)
    monkeypatch.setattr(gaffyview, "WAIT_S", 20.0)
