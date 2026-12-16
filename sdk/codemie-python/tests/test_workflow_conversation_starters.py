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

"""Tests for conversation starters on the workflow request and response models."""

from codemie_sdk.models.workflow import (
    Workflow,
    WorkflowCreateRequest,
    WorkflowUpdateRequest,
)

BASE = {"project": "demo", "name": "wf", "yaml_config": "states: []"}


def test_create_request_sends_conversation_starters_in_order():
    request = WorkflowCreateRequest(
        **BASE, conversation_starters=["Draft a plan", "List risks"]
    )

    assert request.model_dump()["conversation_starters"] == [
        "Draft a plan",
        "List risks",
    ]


def test_update_request_omits_conversation_starters_when_not_set():
    request = WorkflowUpdateRequest(**BASE, description="d")

    assert "conversation_starters" not in request.model_dump(exclude_none=True)


def test_update_request_sends_empty_list_to_clear_conversation_starters():
    request = WorkflowUpdateRequest(**BASE, description="d", conversation_starters=[])

    assert request.model_dump(exclude_none=True)["conversation_starters"] == []


def test_workflow_parses_conversation_starters():
    workflow = Workflow.model_validate(
        {"project": "demo", "name": "wf", "conversation_starters": ["a", "b"]}
    )

    assert workflow.conversation_starters == ["a", "b"]


def test_workflow_defaults_conversation_starters_to_empty_list():
    workflow = Workflow.model_validate({"project": "demo", "name": "wf"})

    assert workflow.conversation_starters == []
