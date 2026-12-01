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

"""Tests for the runtime contract findings on workflow execution responses."""

from codemie_sdk.models.workflow import WorkflowExecution, WorkflowExecutionFinding

_EXECUTION = {
    "id": "1",
    "execution_id": "e1",
    "workflow_id": "w1",
    "overall_status": "Succeeded",
    "date": "2026-01-01T00:00:00Z",
    "prompt": "p",
    "update_date": None,
    "created_by": {"user_id": "u", "username": "n", "name": "n"},
}

_FINDING = {
    "id": "f1",
    "execution_state_id": "s1",
    "state_id": "load",
    "iteration_key": "|0|0",
    "check": "input",
    "field": "name",
    "expected": "string",
    "actual": "missing",
    "mode": "warn",
    "message": "Required field 'name' is missing",
    "provenance": {"available": False},
    "date": "2026-01-01T00:00:01Z",
}


def test_execution_parses_findings_and_counters():
    execution = WorkflowExecution.model_validate(
        {**_EXECUTION, "findings": [_FINDING], "findings_total": 3, "dropped_count": 2}
    )

    assert execution.findings == [WorkflowExecutionFinding.model_validate(_FINDING)]
    assert execution.findings[0].provenance == {"available": False}
    assert execution.findings_total == 3
    assert execution.dropped_count == 2


def test_execution_without_runtime_fields_leaves_them_unset():
    execution = WorkflowExecution.model_validate(_EXECUTION)

    assert execution.findings is None
    assert execution.findings_total is None
    assert execution.dropped_count is None


def test_finding_optional_fields_default_to_none():
    required = {
        key: _FINDING[key]
        for key in (
            "execution_state_id",
            "state_id",
            "iteration_key",
            "check",
            "field",
            "mode",
            "message",
        )
    }

    finding = WorkflowExecutionFinding.model_validate(required)

    assert finding.id is None
    assert finding.expected is None
    assert finding.actual is None
    assert finding.provenance is None
    assert finding.date is None
