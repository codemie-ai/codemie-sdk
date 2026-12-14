# Copyright 2026 EPAM Systems, Inc. ("EPAM")
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The platform failure mapper, driven by the shared error case table."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from codemie_sdk.services.project_budget_errors import (
    map_list_error,
    map_typed_error,
)

CASES_PATH = (
    Path(__file__).resolve().parents[2]
    / "shared-test-cases"
    / "project-budget-errors.json"
)
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))
MAPPED_CALLS = [c for c in CASES if c["call"] in ("typed", "list")]


def _http_error(case: dict) -> requests.exceptions.HTTPError:
    response = MagicMock()
    response.status_code = case["status"]
    if "body_text" in case:
        response.text = case["body_text"]
        response.json.side_effect = ValueError("not JSON")
    else:
        response.text = json.dumps(case["body"])
        response.json.return_value = case["body"]
    return requests.exceptions.HTTPError(f"{case['status']} error", response=response)


def _map(case: dict, error: requests.exceptions.HTTPError):
    if case["call"] == "typed":
        return map_typed_error(error)
    return map_list_error(error, filtered=case.get("filter", False))


def test_case_table_is_run_for_mapped_calls():
    assert MAPPED_CALLS


@pytest.mark.parametrize("case", MAPPED_CALLS, ids=[c["name"] for c in MAPPED_CALLS])
def test_shared_error_case(case):
    mapped = _map(case, _http_error(case))
    expect = case["expect"]
    if expect["kind"] == "unmapped":
        assert mapped is None
        return
    assert mapped is not None
    assert mapped.kind == expect["kind"]
    assert mapped.status == expect["status"]
    assert mapped.project is None
    assert str(mapped) == mapped.reason
    if "reason" in expect:
        assert mapped.reason == expect["reason"]
    if "reason_contains" in expect:
        assert expect["reason_contains"] in mapped.reason


def test_mapped_error_keeps_the_http_error_as_cause():
    case = next(c for c in CASES if c["name"] == "budget-off 403 is unavailable")
    error = _http_error(case)
    mapped = map_typed_error(error)
    assert mapped.cause is error
    assert mapped.__cause__ is error


@pytest.mark.parametrize(
    "error",
    [
        ValueError("not a transport error"),
        requests.exceptions.ConnectionError("no response"),
        requests.exceptions.Timeout("timed out"),
        requests.exceptions.HTTPError("403 without response"),
    ],
)
def test_errors_without_an_answer_are_not_mapped(error):
    assert map_typed_error(error) is None
    assert map_list_error(error, filtered=True) is None


def test_a_non_400_on_a_filtered_list_is_not_mapped():
    forbidden = requests.exceptions.HTTPError(
        "403",
        response=_http_error(
            {
                "call": "list",
                "status": 403,
                "body": {"error": {"message": "Budget enforcement"}},
            }
        ).response,
    )
    assert map_list_error(forbidden, filtered=True) is None


def test_a_non_json_403_without_text_still_maps_to_access_denied():
    response = MagicMock()
    response.status_code = 403
    response.json.side_effect = ValueError("no body")
    response.text = ""
    mapped = map_typed_error(
        requests.exceptions.HTTPError("403 Forbidden", response=response)
    )
    assert mapped.kind == "access_denied"
    assert mapped.reason == "403 Forbidden"
