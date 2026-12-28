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

"""Tests for conversation assistant data whose assistant no longer exists."""

from codemie_sdk.models.conversation import AssistantDataItem


def test_assistant_data_item_accepts_null_assistant_name():
    item = AssistantDataItem.model_validate(
        {
            "assistant_id": "deleted-workflow-id",
            "assistant_name": None,
            "assistant_icon": None,
            "assistant_type": None,
        }
    )

    assert item.assistant_id == "deleted-workflow-id"
    assert item.assistant_name is None


def test_assistant_data_item_keeps_assistant_name():
    item = AssistantDataItem.model_validate(
        {
            "assistant_id": "1",
            "assistant_name": "n",
            "assistant_icon": None,
            "assistant_type": None,
        }
    )

    assert item.assistant_name == "n"
