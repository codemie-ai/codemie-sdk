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

"""Unit tests for LLMService.list_without_cohort_limit."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.models.llm import LLMModel
from codemie_sdk.services.llm import LLMService


@pytest.mark.parametrize(
    "arguments, params",
    [
        ({}, {"apply_cohort_limit": "false"}),
        (
            {"include_all": True},
            {"apply_cohort_limit": "false", "include_all": "true"},
        ),
    ],
)
def test_list_without_cohort_limit_turns_the_limit_off(arguments, params):
    with patch("codemie_sdk.services.llm.ApiRequestHandler") as handler_cls:
        service = LLMService("https://example.test", "token")
    api = handler_cls.return_value
    api.get = MagicMock(return_value=[])

    service.list_without_cohort_limit(**arguments)

    api.get.assert_called_once_with(
        "/v1/llm_models", list[LLMModel], params=params, wrap_response=False
    )
