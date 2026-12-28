"""Tests for the read access to skill version history."""

import json
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
import requests

import codemie_sdk
from codemie_sdk.exceptions import ApiError
from codemie_sdk.models.skill import SkillDetailResponse, SkillListResponse
from codemie_sdk.services.skill import SkillService

_BASE = "https://api.example.test/v1/skills/s1"

_AUTHOR = {"id": "u1", "username": "jdoe", "name": "J Doe"}

_SUMMARIES = [
    {
        "version_number": 2,
        "created_date": "2026-10-02T10:00:00Z",
        "created_by": _AUTHOR,
        "change_notes": "tighten wording",
        "has_no_categories": False,
    },
    {
        "version_number": 1,
        "created_date": "2026-10-01T10:00:00Z",
        "created_by": None,
        "change_notes": None,
        "has_no_categories": True,
    },
]

_VERSION = {
    "version_number": 3,
    "created_date": "2026-10-03T10:00:00Z",
    "created_by": _AUTHOR,
    "change_notes": "add guide",
    "name": "s",
    "description": "d",
    "content": "c",
    "categories": ["engineering"],
    "toolkits": [{"toolkit": "Git", "tools": [{"name": "x"}]}],
    "mcp_servers": [{"name": "custom-server", "enabled": False}],
    "companion_files": [
        {
            "path": "docs/guide.md",
            "mime_type": "text/markdown",
            "encoding": "text",
            "size_bytes": 12,
            "storage_key": "k/1",
            "checksum": "abc",
        }
    ],
    "enabled_builtin_subagents": ["explore"],
    "unresolved_requirements": [{"type": "mcp", "name": "custom-server"}],
}

_SKILL = {
    "id": "s1",
    "name": "s",
    "description": "d",
    "project": "p",
    "visibility": "project",
    "createdDate": "2026-10-01T00:00:00Z",
    "updatedDate": "2026-10-03T00:00:00Z",
    "content": "c",
}


def _response(body, status_code=200):
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps(body).encode()
    return response


@pytest.fixture
def http_get():
    with patch("codemie_sdk.utils.http.requests.get") as mock_get:
        yield mock_get


@pytest.fixture
def service():
    return SkillService("https://api.example.test", "token")


def _call(http_get):
    kwargs = http_get.call_args.kwargs
    return kwargs["url"], kwargs["params"]


def test_list_versions_requests_first_page_by_default(service, http_get):
    http_get.return_value = _response({"versions": []})

    assert service.list_versions("s1") == []
    assert _call(http_get) == (f"{_BASE}/versions", {"page": 0})


def test_list_versions_sends_page_and_per_page_when_given(service, http_get):
    http_get.return_value = _response({"versions": []})

    service.list_versions("s1", page=2, per_page=50)

    assert _call(http_get) == (f"{_BASE}/versions", {"page": 2, "per_page": 50})


def test_list_versions_keeps_order_and_exposes_fields(service, http_get):
    http_get.return_value = _response({"versions": _SUMMARIES})

    newest, oldest = service.list_versions("s1")

    assert isinstance(newest, codemie_sdk.SkillVersionSummary)
    assert (newest.version_number, oldest.version_number) == (2, 1)
    assert newest.created_date == datetime(2026, 10, 2, 10, tzinfo=timezone.utc)
    assert newest.created_by.username == "jdoe"
    assert newest.change_notes == "tighten wording"
    assert oldest.created_by is None
    assert oldest.change_notes is None
    assert oldest.has_no_categories is True


@pytest.mark.parametrize("body", [{}, [], {"versions": None}])
def test_list_versions_rejects_body_without_versions_list(service, http_get, body):
    http_get.return_value = _response(body)

    with pytest.raises(ApiError):
        service.list_versions("s1")


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.get_version("s1", 1),
        lambda s: s.compare_versions("s1", 1, 2),
        lambda s: s.get_version_companion_file("s1", 1, "a.md"),
    ],
    ids=["get", "compare", "file"],
)
def test_empty_reply_raises_api_error(service, http_get, call):
    response = _response(None)
    response._content = b""
    http_get.return_value = response

    with pytest.raises(ApiError):
        call(service)


@pytest.mark.parametrize(
    "call, body",
    [
        (lambda s, i: s.list_versions(i), {"versions": []}),
        (lambda s, i: s.get_version(i, 3), _VERSION),
        (lambda s, i: s.compare_versions(i, 1, 2), {"differences": {}}),
        (
            lambda s, i: s.get_version_companion_file(i, 1, "a.md"),
            {"path": "a.md", "content": "x"},
        ),
    ],
    ids=["list", "get", "compare", "file"],
)
def test_skill_id_is_encoded_in_the_path(service, http_get, call, body):
    http_get.return_value = _response(body)

    call(service, "a/b?c#d")

    assert "/v1/skills/a%2Fb%3Fc%23d/versions" in _call(http_get)[0]


def test_get_version_returns_every_versioned_field(service, http_get):
    http_get.return_value = _response(_VERSION)

    version = service.get_version("s1", 3)

    assert _call(http_get)[0] == f"{_BASE}/versions/3"
    assert isinstance(version, codemie_sdk.SkillVersion)
    dumped = version.model_dump(mode="json", exclude_unset=True)
    expected = json.loads(json.dumps(_VERSION))
    del expected["companion_files"][0]["storage_key"]
    del expected["companion_files"][0]["checksum"]
    expected["created_by"]["user_id"] = expected["created_by"].pop("id")
    assert dumped == expected
    assert not hasattr(version.companion_files[0], "storage_key")
    assert not hasattr(version.companion_files[0], "checksum")


def test_compare_versions_returns_body(service, http_get):
    body = {
        "version1": {"version_number": 1},
        "version2": {"version_number": 2},
        "differences": {"content": {"changed": True}},
    }
    http_get.return_value = _response(body)

    assert service.compare_versions("s1", 1, 2) == body
    assert _call(http_get)[0] == f"{_BASE}/versions/1/compare/2"


def test_get_version_companion_file_sends_path_as_query(service, http_get):
    http_get.return_value = _response(
        {
            "path": "docs/a b#1.md",
            "mime_type": "text/markdown",
            "encoding": "text",
            "size_bytes": 5,
            "content": "hello",
        }
    )

    file = service.get_version_companion_file("s1", 3, "docs/a b#1.md")

    assert _call(http_get) == (
        f"{_BASE}/versions/3/companion-files/content",
        {"path": "docs/a b#1.md"},
    )
    assert (file.content, file.encoding) == ("hello", "text")
    assert (file.mime_type, file.size_bytes) == ("text/markdown", 5)


@pytest.mark.parametrize(
    "call, status_code",
    [
        (lambda s: s.list_versions("s1"), 403),
        (lambda s: s.get_version("s1", 1), 403),
        (lambda s: s.compare_versions("s1", 1, 2), 403),
        (lambda s: s.get_version_companion_file("s1", 1, "a.md"), 403),
        (lambda s: s.get_version_companion_file("s1", 1, "a.md"), 404),
    ],
    ids=["list", "get", "compare", "file", "file-missing"],
)
def test_refusal_raises_http_error(service, http_get, call, status_code):
    http_get.return_value = _response({"message": "refused"}, status_code)

    with pytest.raises(requests.HTTPError) as error:
        call(service)

    assert error.value.response.status_code == status_code


@pytest.mark.parametrize("model", [SkillListResponse, SkillDetailResponse])
@pytest.mark.parametrize("number", [3, 0])
def test_skill_responses_expose_version(model, number):
    skill = model.model_validate({**_SKILL, "version": number})

    assert skill.version == number
    assert skill.updated_date == datetime(2026, 10, 3, tzinfo=timezone.utc)


@pytest.mark.parametrize("model", [SkillListResponse, SkillDetailResponse])
def test_skill_responses_without_version_parse(model):
    assert model.model_validate(_SKILL).version is None
