"""embedding_model on knowledge-base datasource create and update requests.

The backend keeps the stored model when the field is omitted or empty and rejects a
different model unless full_reindex is set, so the SDK must send the value as given
and leave it out of the body when the caller did not set it.
"""

from unittest.mock import MagicMock

import pytest

from codemie_sdk.models.datasource import (
    AzureDevOpsWikiDataSourceRequest,
    AzureDevOpsWorkItemDataSourceRequest,
    ConfluenceDataSourceRequest,
    GoogleDataSourceRequest,
    JiraDataSourceRequest,
    UpdateAzureDevOpsWikiDataSourceRequest,
    UpdateAzureDevOpsWorkItemDataSourceRequest,
    UpdateConfluenceDataSourceRequest,
    UpdateGitFaqDataSourceRequest,
    UpdateGoogleDataSourceRequest,
    UpdateJiraDataSourceRequest,
    UpdateXWikiDataSourceRequest,
    UpdateXrayDataSourceRequest,
    XWikiDataSourceRequest,
)
from codemie_sdk.services.datasource import DatasourceService

COMMON = {"name": "my-ds", "project_name": "proj", "description": "d"}
# (update request class, fields it needs besides COMMON)
REQUEST_CLASSES = [
    (UpdateConfluenceDataSourceRequest, {}),
    (UpdateJiraDataSourceRequest, {}),
    (UpdateXrayDataSourceRequest, {"jql": "project = X"}),
    (UpdateGitFaqDataSourceRequest, {}),
    (UpdateGoogleDataSourceRequest, {}),
    (UpdateAzureDevOpsWikiDataSourceRequest, {}),
    (UpdateAzureDevOpsWorkItemDataSourceRequest, {}),
    (UpdateXWikiDataSourceRequest, {}),
]
# Create requests that used to drop embedding_model through extra="ignore".
CREATE_CLASSES = [
    (ConfluenceDataSourceRequest, {"cql": "space = X"}),
    (JiraDataSourceRequest, {"jql": "project = X"}),
    (GoogleDataSourceRequest, {"google_doc": "https://docs.example.com/d/1"}),
    (AzureDevOpsWikiDataSourceRequest, {}),
    (AzureDevOpsWorkItemDataSourceRequest, {}),
    (XWikiDataSourceRequest, {"space": "Main"}),
]


def _update_call(request):
    service = DatasourceService("http://x", "tok")
    service._api = MagicMock()
    service.update("id1", request)
    return service._api.put.call_args.kwargs


@pytest.mark.parametrize("request_cls, extra", REQUEST_CLASSES)
def test_update_sends_embedding_model(request_cls, extra):
    call = _update_call(
        request_cls(**COMMON, **extra, embedding_model="new-model", full_reindex=True)
    )

    assert call["json_data"]["embedding_model"] == "new-model"
    assert call["params"]["full_reindex"] is True


@pytest.mark.parametrize("request_cls, extra", REQUEST_CLASSES)
def test_update_sends_empty_embedding_model(request_cls, extra):
    call = _update_call(request_cls(**COMMON, **extra, embedding_model=""))

    assert call["json_data"]["embedding_model"] == ""


@pytest.mark.parametrize("request_cls, extra", REQUEST_CLASSES)
def test_update_without_embedding_model_omits_it(request_cls, extra):
    call = _update_call(request_cls(**COMMON, **extra))

    assert "embedding_model" not in call["json_data"]


@pytest.mark.parametrize("request_cls, extra", CREATE_CLASSES)
def test_create_keeps_embedding_model(request_cls, extra):
    request = request_cls(**COMMON, **extra, embedding_model="new-model")

    assert request.model_dump()["embedding_model"] == "new-model"


@pytest.mark.parametrize("request_cls, extra", CREATE_CLASSES)
def test_create_without_embedding_model_leaves_it_unset(request_cls, extra):
    request = request_cls(**COMMON, **extra)

    assert request.model_dump(exclude_none=True).get("embedding_model") is None
