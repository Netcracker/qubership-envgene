import subprocess
import sys

from envgene.common.logging import handle_exception, install_excepthook


def test_install_excepthook_sets_handler(monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.__excepthook__)
    install_excepthook()
    assert sys.excepthook is handle_exception


def test_import_does_not_set_excepthook():
    code = "import sys, envgene.common.logging; assert sys.excepthook is sys.__excepthook__"
    subprocess.run([sys.executable, "-c", code], check=True)
