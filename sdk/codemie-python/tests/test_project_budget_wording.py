"""The platform wording both SDKs classify, read from the shared fixture."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project_budget_errors import map_list_error, map_typed_error

WORDING = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "shared-test-cases"
        / "project-budget-platform-wording.json"
    ).read_text(encoding="utf-8")
)


def _failure(status: int, reason: str) -> requests.exceptions.HTTPError:
    response = MagicMock(status_code=status, text=reason)
    response.json.return_value = {"error": {"message": reason}}
    return requests.exceptions.HTTPError(str(status), response=response)


def test_budget_off_403_is_unavailable_and_keeps_the_platform_reason():
    mapped = map_typed_error(_failure(403, WORDING["budget_off_reason"]))

    assert isinstance(mapped, ProjectBudgetError)
    assert mapped.kind == "unavailable"
    assert mapped.reason == WORDING["budget_off_reason"]


def test_enforcement_400_is_unavailable_for_a_filtered_list():
    mapped = map_list_error(
        _failure(400, WORDING["enforcement_off_reason"]), filtered=True
    )

    assert isinstance(mapped, ProjectBudgetError)
    assert mapped.kind == "unavailable"
    assert mapped.reason == WORDING["enforcement_off_reason"]


def test_enforcement_400_is_not_remapped_for_an_unfiltered_list():
    assert (
        map_list_error(_failure(400, WORDING["enforcement_off_reason"]), filtered=False)
        is None
    )
