"""The SSE names are public, and the example compiles and exposes its entry points."""

import importlib.util
import py_compile
from pathlib import Path

import pytest

import codemie_sdk

_NAMES = [
    "SseStream",
    "SseEvent",
    "DEFAULT_READ_TIMEOUT",
    "SseNetworkError",
    "SseStreamError",
    "SseAuthenticationError",
    "SseForbiddenError",
    "SseNotFoundError",
]
_EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sse_streaming.py"


@pytest.mark.parametrize("name", _NAMES)
def test_name_is_exported(name):
    assert hasattr(codemie_sdk, name)
    assert name in codemie_sdk.__all__


def test_example_compiles_and_exposes_entry_points(tmp_path):
    py_compile.compile(str(_EXAMPLE), cfile=str(tmp_path / "x.pyc"), doraise=True)
    spec = importlib.util.spec_from_file_location("sse_streaming_example", _EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("run_assistant", "run_workflow", "main"):
        assert callable(getattr(module, name))
