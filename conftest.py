"""Standalone test setup. Only known bot dependencies may skip shared tests."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
if importlib.util.find_spec("discord") is None:
    sys.path.insert(1, str(ROOT / "standalone" / "shims"))
os.environ.setdefault("KAIA_NO_REEXEC", "1")
os.environ.setdefault("KAIACORD_LOG_FILE", str(ROOT / "logs" / "kaiastrudel.test.log"))

_BOT_MODULES = {"utils.commands", "utils.radio"}
_BOT_IMPORTS = {("utils.audio", "records"), ("utils.radio", "live")}
_BOT_FILES = {"utils/infrastructure/system/shutdown_fixed.py"}


def _kaiacord_only(exc: BaseException) -> str | None:
    """Never turn an unrelated error, or a broken shared import, into a skip."""
    if isinstance(exc, ModuleNotFoundError) and exc.name in _BOT_MODULES:
        return exc.name
    if isinstance(exc, ImportError):
        for package, symbol in _BOT_IMPORTS:
            if exc.name == package and str(exc).startswith(f"cannot import name '{symbol}' from "):
                return f"{package}.{symbol}"
    if isinstance(exc, FileNotFoundError) and exc.filename in _BOT_FILES:
        return str(exc.filename)
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    outcome = yield
    if outcome.excinfo and item.path.is_relative_to(ROOT / "tools" / "tests"):
        missing = _kaiacord_only(outcome.excinfo[1])
        if missing:
            outcome.force_exception(pytest.skip.Exception(f"Kaiacord-only: needs {missing}", _use_item_location=True))
