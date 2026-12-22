from unittest.mock import MagicMock

import pytest

from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.models.skill import SkillBundlePreviewResponse
from codemie_sdk.services.assistant import AssistantService
from codemie_sdk.services.skill import SkillService

ARCHIVE_BYTES = b"PK\x05\x06" + b"\x00" * 18


def test_chat_request_sends_skill_ids_when_set():
    payload = AssistantChatRequest(text="hi", skill_ids=["s-1", "s-2"]).model_dump(
        exclude_none=True, by_alias=True
    )
    assert payload["skill_ids"] == ["s-1", "s-2"]


def test_chat_request_omits_skill_ids_when_unset():
    payload = AssistantChatRequest(text="hi").model_dump(
        exclude_none=True, by_alias=True
    )
    assert "skill_ids" not in payload


@pytest.mark.parametrize(
    "send",
    [
        lambda service, request: service.chat("a1", request),
        lambda service, request: service.chat_with_version("a1", 2, request),
        lambda service, request: service.chat_by_slug("slug", request),
    ],
    ids=["chat", "chat_with_version", "chat_by_slug"],
)
def test_assistant_chat_calls_send_skill_ids(send):
    service = AssistantService("https://api.example.com", "token")
    service._api = MagicMock()

    send(service, AssistantChatRequest(text="hi", skill_ids=["s-1"]))

    body = service._api.post.call_args.kwargs["json_data"]
    assert body["skill_ids"] == ["s-1"]


def test_bundle_preview_parses_companion_files():
    response = SkillBundlePreviewResponse.model_validate(
        {
            "name": "s",
            "description": "d",
            "content": "c",
            "companion_files": [
                {"path": "scripts/run.py", "content": "print(1)", "size_bytes": 8}
            ],
            "bundle_warning": None,
        }
    )
    assert response.companion_files[0].path == "scripts/run.py"
    assert response.companion_files[0].content == "print(1)"


def _upload(tmp_path, **kwargs):
    archive = tmp_path / "bundle.zip"
    archive.write_bytes(ARCHIVE_BYTES)
    service = SkillService("https://api.example.com", "token")
    service._api = MagicMock()
    sent = {}

    def record(endpoint, model, **call_kwargs):
        field, (name, handle, mime) = call_kwargs["files"][0]
        sent.update(
            endpoint=endpoint,
            model=model,
            field=field,
            name=name,
            mime=mime,
            data=handle.read(),
            wrap_response=call_kwargs.get("wrap_response"),
        )

    service._api.post_multipart.side_effect = record
    service.import_bundle_preview(archive, **kwargs)
    return sent


def test_import_bundle_preview_uploads_zip_as_multipart(tmp_path):
    sent = _upload(tmp_path)

    assert sent["endpoint"] == "/v1/skills/import-bundle-preview"
    assert sent["model"] is SkillBundlePreviewResponse
    assert (sent["field"], sent["name"], sent["mime"]) == (
        "file",
        "bundle.zip",
        "application/zip",
    )
    assert sent["data"] == ARCHIVE_BYTES
    assert sent["wrap_response"] is False


def test_import_bundle_preview_sends_the_given_filename(tmp_path):
    sent = _upload(tmp_path, filename="my-skill.zip")

    assert sent["name"] == "my-skill.zip"
