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

"""Models for the cohort administration service."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class CohortType(str, Enum):
    """How a cohort came to exist."""

    CUSTOM = "custom"
    PREDEFINED = "predefined"


class CohortStatus(str, Enum):
    """Creation status of a custom cohort; a predefined cohort has none."""

    CREATING = "Creating"
    READY = "Ready"
    FAILED = "Failed"


class CohortSelection(BaseModel):
    """A selection rule: users matching the filters, minus the exceptions, plus the chosen ids.

    ``filters`` maps a user attribute (``country``, ``job_title``, ``primary_skill`` or
    ``job_title_group``) to the accepted values: any value of one attribute matches, and
    every attribute must match. ``exceptions`` and ``chosen_ids`` hold user e-mails.
    """

    filters: dict[str, list[str]] = Field(default_factory=dict)
    exceptions: list[str] = Field(default_factory=list)
    chosen_ids: list[str] = Field(default_factory=list)


class CohortCreateRequest(CohortSelection):
    """Request body for creating a custom cohort."""

    name: str


class CohortUpdateRequest(CohortSelection):
    """Request body for editing a custom cohort.

    Users matching the filters and the chosen ids are added to the current members, the
    exceptions are removed. Without a name the cohort keeps its name.
    """

    name: str | None = None


class CohortModelsRequest(BaseModel):
    """Request body for setting the models of a cohort."""

    models: list[str]
    default_model: str | None = None


class CohortEnforcement(BaseModel):
    """Whether the deployment applies the model limits of cohorts."""

    model_config = ConfigDict(extra="ignore")

    model_enforcement_enabled: bool = True
    model_enforcement_notice: str | None = None


class CohortStatusResponse(CohortEnforcement):
    """Answer to creating or editing a cohort."""

    id: str
    name: str
    status: str
    failure_reason: str | None = None
    member_count: int = 0


class Cohort(BaseModel):
    """A custom or predefined cohort as the list shows it.

    An attribute reads ``Mixed`` when the members hold different values; ``mixed_values``
    then lists them. ``models`` and ``default_model`` are None when no models are set.
    """

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    type: str
    attributes: dict[str, str | None] = Field(default_factory=dict)
    member_count: int = 0
    models: list[str] | None = None
    default_model: str | None = None
    status: str | None = None
    failure_reason: str | None = None
    mixed_values: dict[str, list[str]] = Field(default_factory=dict)


class CohortDetail(Cohort, CohortEnforcement):
    """One cohort read by its id."""


class OrphanedCohortAssignment(BaseModel):
    """Models set for a predefined cohort whose value no user holds any more."""

    model_config = ConfigDict(extra="ignore")

    id: str
    attribute: str
    value: str
    models: list[str] = Field(default_factory=list)
    default_model: str | None = None


class CohortListResponse(CohortEnforcement):
    """One page of cohorts; pages are zero-based."""

    items: list[Cohort]
    total: int
    page: int
    per_page: int
    orphaned: list[OrphanedCohortAssignment] = Field(default_factory=list)


class CohortMember(BaseModel):
    """A member of a cohort; the attributes are None for a user without enrichment data."""

    model_config = ConfigDict(extra="ignore")

    email: str
    first_name: str | None = None
    last_name: str | None = None
    country: str | None = None
    job_title: str | None = None
    primary_skill: str | None = None
    job_title_group: str | None = None


class CohortMemberListResponse(CohortEnforcement):
    """One page of cohort members; pages are zero-based."""

    items: list[CohortMember]
    total: int
    page: int
    per_page: int


class CohortModelsResponse(CohortEnforcement):
    """The models of a cohort as they were stored."""

    id: str
    models: list[str]
    default_model: str


class UserCohort(BaseModel):
    """A cohort that contains a given user."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    type: str
    models: list[str] | None = None
    default_model: str | None = None


class UserCohortListResponse(CohortEnforcement):
    """The cohorts of one user."""

    items: list[UserCohort]


class EnrichmentUser(CohortMember):
    """A platform user to choose for a cohort."""

    name: str | None = None
    in_cohort: bool = False


class EnrichmentUserListResponse(BaseModel):
    """One page of users to choose from; pages are zero-based.

    ``in_cohort_total`` counts the matching users who are members of the requested cohort.
    """

    model_config = ConfigDict(extra="ignore")

    items: list[EnrichmentUser]
    total: int
    in_cohort_total: int = 0
    page: int
    per_page: int


class EnrichmentValuesResponse(BaseModel):
    """The values users hold for one attribute."""

    model_config = ConfigDict(extra="ignore")

    attribute: str
    values: list[str]
