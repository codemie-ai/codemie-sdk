from unittest.mock import MagicMock, patch

from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.models.skill import SkillBundlePreviewResponse
from codemie_sdk.services.skill import SkillService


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


def test_import_bundle_preview_uploads_zip_as_multipart(tmp_path):
    archive = tmp_path / "bundle.zip"
    archive.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
    with patch("codemie_sdk.services.skill.ApiRequestHandler") as handler:
        api = MagicMock()
        handler.return_value = api
        service = SkillService("https://example.test", "token")
        service.import_bundle_preview(archive)

    endpoint, model = api.post_multipart.call_args.args
    files = api.post_multipart.call_args.kwargs["files"]
    assert endpoint == "/v1/skills/import-bundle-preview"
    assert model is SkillBundlePreviewResponse
    field, (name, _, mime) = files[0]
    assert (field, name, mime) == ("file", "bundle.zip", "application/zip")
