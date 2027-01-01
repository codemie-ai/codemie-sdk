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

"""Unit tests for CohortService."""

import json
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from codemie_sdk import (
    CohortCreateRequest,
    CohortModelsRequest,
    CohortService,
    CohortUpdateRequest,
)

BASE_URL = "https://your-codemie-host.example.com"
COHORTS = "/v1/admin/cohorts"
STATUS = {"id": "c1", "name": "Team", "status": "Creating", "member_count": 0}
COHORT = {
    "id": "c1",
    "name": "Team",
    "type": "custom",
    "attributes": {"country": "Mixed", "job_title": None},
    "member_count": 2,
    "models": ["model-a"],
    "default_model": "model-a",
    "status": "Ready",
    "mixed_values": {"country": ["Poland", "Spain"]},
}


@pytest.fixture
def service():
    return CohortService(BASE_URL, "token")


@pytest.fixture
def server(monkeypatch):
    """Answers every request with ``server.body`` / ``server.status`` and keeps the sent ones."""

    class Server:
        body: object = {}
        status = 200
        sent: list[requests.PreparedRequest] = []

        def send(self, _session, request, **_kwargs):
            self.sent.append(request)
            response = requests.Response()
            response.status_code = self.status
            response.url = request.url
            response._content = (
                b"" if self.body is None else json.dumps(self.body).encode()
            )
            return response

    fake = Server()
    fake.sent = []
    monkeypatch.setattr(requests.Session, "send", lambda s, r, **k: fake.send(s, r))
    return fake


def _sent(server):
    request = server.sent[-1]
    url = urlparse(request.url)
    body = json.loads(request.body) if request.body else None
    return request.method, url.path, parse_qs(url.query), body


def test_create_posts_the_selection_rule(service, server):
    server.body, server.status = STATUS, 202

    created = service.create(
        CohortCreateRequest(
            name="Team",
            filters={"country": ["Poland"]},
            exceptions=["a@example.com"],
            chosen_ids=["b@example.com"],
        )
    )

    assert _sent(server) == (
        "POST",
        COHORTS,
        {},
        {
            "name": "Team",
            "filters": {"country": ["Poland"]},
            "exceptions": ["a@example.com"],
            "chosen_ids": ["b@example.com"],
        },
    )
    assert (created.id, created.status) == ("c1", "Creating")


def test_list_repeats_filters_and_leaves_out_unset_ones(service, server):
    server.body = {
        "items": [COHORT],
        "total": 1,
        "page": 0,
        "per_page": 5,
        "orphaned": [
            {"id": "p.x", "attribute": "country", "value": "X", "models": ["model-a"]}
        ],
        "model_enforcement_enabled": True,
    }

    listed = service.list(q="tea", type="custom", country=["Poland", "Spain"], page=0)

    method, path, query, _ = _sent(server)
    assert (method, path) == ("GET", COHORTS)
    assert query == {
        "q": ["tea"],
        "type": ["custom"],
        "country": ["Poland", "Spain"],
        "page": ["0"],
    }
    assert listed.total == 1
    assert listed.items[0].model_dump(exclude_none=True)["mixed_values"] == {
        "country": ["Poland", "Spain"]
    }
    assert listed.orphaned[0].value == "X"


def test_get_reads_one_cohort_and_escapes_its_id(service, server):
    server.body = COHORT | {"model_enforcement_enabled": False}

    cohort = service.get("p.a/b")

    assert _sent(server)[:2] == ("GET", f"{COHORTS}/p.a%2Fb")
    assert cohort.models == ["model-a"]
    assert cohort.model_enforcement_enabled is False


def test_update_leaves_out_an_unset_name(service, server):
    server.body = STATUS | {"status": "Ready"}

    service.update("c1", CohortUpdateRequest(chosen_ids=["b@example.com"]))

    assert _sent(server) == (
        "PATCH",
        f"{COHORTS}/c1",
        {},
        {"filters": {}, "exceptions": [], "chosen_ids": ["b@example.com"]},
    )


@pytest.mark.parametrize(
    "call, path",
    [("delete", f"{COHORTS}/c1"), ("clear_models", f"{COHORTS}/c1/models")],
)
def test_delete_routes_return_nothing(service, server, call, path):
    server.body, server.status = None, 204

    assert getattr(service, call)("c1") is None
    assert _sent(server)[:2] == ("DELETE", path)


def test_list_members_sends_search_and_paging(service, server):
    server.body = {
        "items": [{"email": "a@example.com"}],
        "total": 3,
        "page": 1,
        "per_page": 2,
    }

    members = service.list_members("c1", q="a@", page=1, per_page=2)

    assert _sent(server)[:3] == (
        "GET",
        f"{COHORTS}/c1/members",
        {"q": ["a@"], "page": ["1"], "per_page": ["2"]},
    )
    assert (members.items[0].email, members.items[0].country) == ("a@example.com", None)


def test_set_models_puts_the_models_and_the_default(service, server):
    server.body = {"id": "c1", "models": ["model-a"], "default_model": "model-a"}

    saved = service.set_models(
        "c1", CohortModelsRequest(models=["model-a"], default_model="model-a")
    )

    assert _sent(server) == (
        "PUT",
        f"{COHORTS}/c1/models",
        {},
        {"models": ["model-a"], "default_model": "model-a"},
    )
    assert saved.default_model == "model-a"


def test_list_for_user_sends_the_email(service, server):
    server.body = {"items": [{"id": "c1", "name": "Team", "type": "custom"}]}

    cohorts = service.list_for_user("a@example.com")

    assert _sent(server)[:3] == (
        "GET",
        f"{COHORTS}/by-user",
        {"email": ["a@example.com"]},
    )
    assert cohorts.items[0].models is None


def test_list_users_sends_filters_and_reads_attributes(service, server):
    server.body = {
        "items": [{"email": "a@example.com", "country": "Poland", "in_cohort": True}],
        "total": 1,
        "in_cohort_total": 1,
        "page": 0,
        "per_page": 20,
    }

    users = service.list_users(cohort_id="c1", country=["Poland"])

    assert _sent(server)[:3] == (
        "GET",
        "/v1/admin/enrichment-users",
        {"cohort_id": ["c1"], "country": ["Poland"]},
    )
    assert users.items[0].in_cohort is True
    assert users.in_cohort_total == 1


def test_list_values_sends_the_attribute(service, server):
    server.body = {"attribute": "country", "values": ["Poland"]}

    assert service.list_values("country", q="pol").values == ["Poland"]
    assert _sent(server)[:3] == (
        "GET",
        "/v1/admin/enrichment-values",
        {"attribute": ["country"], "q": ["pol"]},
    )


def test_a_refused_request_raises_with_the_response(service, server):
    server.body, server.status = {"error": {"message": "Cohort not found"}}, 404

    with pytest.raises(requests.HTTPError) as exc_info:
        service.get("c1")

    assert exc_info.value.response.json()["error"]["message"] == "Cohort not found"


def test_an_empty_cohort_id_is_refused(service):
    with pytest.raises(ValueError, match="cohort_id"):
        service.delete("")
