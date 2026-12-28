import pytest

from codemie_sdk.models.user import FavoritesData
from codemie_sdk.services.user import UserService


class RecordingApi:
    def __init__(self, answer):
        self._answer = answer
        self.calls = []

    def get(self, endpoint, response_model, params=None, wrap_response=True):
        self.calls.append(("GET", endpoint, params))
        return self._answer

    def put(
        self, endpoint, response_model, json_data=None, params=None, wrap_response=True
    ):
        self.calls.append(("PUT", endpoint, json_data))
        return self._answer


def _service(answer=None):
    service = UserService("https://api.example.com", "token")
    service._api = RecordingApi(answer)
    return service


def test_update_favorites_sends_the_whole_document_from_a_model():
    service = _service()
    service.update_favorites("u1", FavoritesData(hosted_applications=["a"]))
    assert service._api.calls == [
        (
            "PUT",
            "/v1/preferences/u1",
            {
                "favorites": {
                    "assistants": [],
                    "workflows": [],
                    "skills": [],
                    "hosted_applications": ["a"],
                }
            },
        )
    ]


def test_update_favorites_sends_a_dict_as_given():
    service = _service()
    service.update_favorites("u1", {"skills": ["s"]})
    assert service._api.calls[0][2] == {"favorites": {"skills": ["s"]}}


def test_get_favorites_reads_the_route_of_the_kind_and_drops_unset_filters():
    service = _service()
    service.get_favorites(
        "u1", "hosted-applications", page=1, per_page=5, search="x", shared=None
    )
    assert service._api.calls == [
        (
            "GET",
            "/v1/preferences/u1/favorites/hosted-applications",
            {"page": 1, "per_page": 5, "search": "x"},
        )
    ]


def test_get_favorites_rejects_an_unknown_kind():
    with pytest.raises(ValueError):
        _service().get_favorites("u1", "datasources")


def test_get_preferences_reads_the_record_of_the_user():
    service = _service()
    service.get_preferences("u1")
    assert service._api.calls == [("GET", "/v1/preferences/u1", None)]
