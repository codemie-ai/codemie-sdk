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

"""Tests for the Workflow model's unique_users_count field."""

from codemie_sdk.models.workflow import Workflow


def test_workflow_reads_unique_users_count():
    workflow = Workflow.model_validate(
        {"id": "wf-1", "project": "demo", "name": "demo", "unique_users_count": 3}
    )

    assert workflow.unique_users_count == 3


def test_workflow_unique_users_count_defaults_to_none():
    workflow = Workflow.model_validate(
        {"id": "wf-1", "project": "demo", "name": "demo"}
    )

    assert workflow.unique_users_count is None
