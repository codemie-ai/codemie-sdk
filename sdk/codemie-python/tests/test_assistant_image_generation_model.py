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

from types import SimpleNamespace

from codemie_sdk.models.assistant import (
    Assistant,
    AssistantCreateRequest,
    AssistantUpdateRequest,
    AssistantVersion,
)
from codemie_sdk.services.assistant import AssistantService

BASE = {
    "name": "a",
    "description": "d",
    "system_prompt": "p",
    "project": "proj",
    "llm_model_type": "chat-model",
}


class DummyApi:
    def __init__(self):
        self.last_call = SimpleNamespace(json_data=None)

    def post(self, endpoint, response_model, json_data=None, **kwargs):
        self.last_call.json_data = json_data
        return {"ok": True}

    def put(self, endpoint, response_model, json_data=None, **kwargs):
        self.last_call.json_data = json_data
        return {"ok": True}


def _service(api):
    service = AssistantService("https://api.example.com", "token")
    service._api = api
    return service


def test_assistant_image_generation_model_defaults_to_none():
    assert Assistant.model_validate(BASE).image_generation_model is None


def test_assistant_parses_image_generation_model():
    assistant = Assistant.model_validate({**BASE, "image_generation_model": "img"})
    assert assistant.image_generation_model == "img"


def test_assistant_version_parses_image_generation_model():
    version = AssistantVersion.model_validate(
        {
            "version_number": 1,
            "created_date": "2026-01-01T00:00:00Z",
            "system_prompt": "p",
            "image_generation_model": "img",
        }
    )
    assert version.image_generation_model == "img"


def test_create_service_sends_image_generation_model_when_set():
    api = DummyApi()
    _service(api).create(AssistantCreateRequest(**BASE, image_generation_model="img"))
    assert api.last_call.json_data["image_generation_model"] == "img"


def test_create_service_omits_image_generation_model_when_not_set():
    api = DummyApi()
    _service(api).create(AssistantCreateRequest(**BASE))
    assert "image_generation_model" not in api.last_call.json_data


def test_update_service_omits_image_generation_model_when_not_set():
    api = DummyApi()
    _service(api).update("id1", AssistantUpdateRequest(**BASE))
    assert "image_generation_model" not in api.last_call.json_data
