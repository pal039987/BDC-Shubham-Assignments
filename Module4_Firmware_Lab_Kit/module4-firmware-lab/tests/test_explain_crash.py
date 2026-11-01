import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "tools/explain_crash.py"
LOG_PATH = PROJECT_ROOT / "crash_logs/hardfault_01.txt"


def load_script():
    spec = importlib.util.spec_from_file_location("explain_crash", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sends_log_and_manual_prompt_to_responses_api(monkeypatch, capsys):
    create = Mock(return_value=SimpleNamespace(output_text="Fault analysis"))
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    fake_openai = ModuleType("openai")
    fake_openai.APIError = type("APIError", (Exception,), {})
    fake_openai.OpenAI = Mock(return_value=client)
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")

    result = load_script().main([str(LOG_PATH)])

    assert result == 0
    assert capsys.readouterr().out == "Fault analysis\n"
    fake_openai.OpenAI.assert_called_once_with(api_key="test-key")
    call = create.call_args.kwargs
    assert call["model"] == "test-model"
    assert "Decode CFSR, HFSR and BFAR" in call["instructions"]
    assert "Do not guess function names" in call["instructions"]
    assert call["input"] == LOG_PATH.read_text(encoding="utf-8")


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")

    with pytest.raises(SystemExit) as exc_info:
        load_script().main([str(LOG_PATH)])

    assert exc_info.value.code == 2


def test_reports_api_errors(monkeypatch, capsys):
    api_error = type("APIError", (Exception,), {})
    create = Mock(side_effect=api_error("request rejected"))
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    fake_openai = ModuleType("openai")
    fake_openai.APIError = api_error
    fake_openai.OpenAI = Mock(return_value=client)
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")

    with pytest.raises(SystemExit) as exc_info:
        load_script().main([str(LOG_PATH)])

    assert exc_info.value.code == 1
    assert "OpenAI API request failed: request rejected" in capsys.readouterr().err
