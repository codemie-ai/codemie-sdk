"""embedding_model on knowledge-base datasource updates.

The backend keeps the stored model when the field is omitted or empty and rejects a
different model unless full_reindex is set, so the SDK must send the value as given
and leave it out of the body when the caller did not set it.
"""

from unittest.mock import MagicMock

import pytest

from codemie_sdk.models.datasource import (
    UpdateAzureDevOpsWikiDataSourceRequest,
    UpdateAzureDevOpsWorkItemDataSourceRequest,
    UpdateGitFaqDataSourceRequest,
    UpdateGoogleDataSourceRequest,
    UpdateJiraDataSourceRequest,
    UpdateXWikiDataSourceRequest,
)
from codemie_sdk.services.datasource import DatasourceService

COMMON = {"name": "my-ds", "project_name": "proj", "description": "d"}
REQUEST_CLASSES = [
    UpdateJiraDataSourceRequest,
    UpdateGitFaqDataSourceRequest,
    UpdateGoogleDataSourceRequest,
    UpdateAzureDevOpsWikiDataSourceRequest,
    UpdateAzureDevOpsWorkItemDataSourceRequest,
    UpdateXWikiDataSourceRequest,
]


def _update_call(request):
    service = DatasourceService("http://x", "tok")
    service._api = MagicMock()
    service.update("id1", request)
    return service._api.put.call_args.kwargs


@pytest.mark.parametrize("request_cls", REQUEST_CLASSES)
def test_update_sends_embedding_model(request_cls):
    call = _update_call(
        request_cls(**COMMON, embedding_model="new-model", full_reindex=True)
    )

    assert call["json_data"]["embedding_model"] == "new-model"
    assert call["params"]["full_reindex"] is True


@pytest.mark.parametrize("request_cls", REQUEST_CLASSES)
def test_update_sends_empty_embedding_model(request_cls):
    call = _update_call(request_cls(**COMMON, embedding_model=""))

    assert call["json_data"]["embedding_model"] == ""


@pytest.mark.parametrize("request_cls", REQUEST_CLASSES)
def test_update_without_embedding_model_omits_it(request_cls):
    call = _update_call(request_cls(**COMMON))

    assert "embedding_model" not in call["json_data"]
