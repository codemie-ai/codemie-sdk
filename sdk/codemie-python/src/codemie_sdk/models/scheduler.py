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

"""Scheduler models for the CodeMie SDK."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SchedulerResourceRef(BaseModel):
    """The assistant, workflow or datasource a scheduler runs."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    type: str


class SchedulerProjectRef(BaseModel):
    """The project a scheduler belongs to."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str


class SchedulerSchedule(BaseModel):
    """When a scheduler runs."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    cron: str
    description: str
    timezone: str
    next_run_at: str | None = Field(default=None, alias="nextRunAt")


class SchedulerLastRun(BaseModel):
    """The latest run of a scheduler."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    status: str
    started_at: str = Field(alias="startedAt")


class SchedulerListItem(BaseModel):
    """One scheduler row of the list."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    name: str
    resource: SchedulerResourceRef
    project: SchedulerProjectRef
    schedule: SchedulerSchedule
    is_enabled: bool = Field(alias="isEnabled")
    scope: str | None = None
    last_run: SchedulerLastRun | None = Field(default=None, alias="lastRun")


class SchedulerPagination(BaseModel):
    """Pagination metadata of the scheduler list."""

    model_config = ConfigDict(extra="ignore")

    page: int
    per_page: int
    total: int
    pages: int


class SchedulerListResponse(BaseModel):
    """Paginated scheduler list."""

    model_config = ConfigDict(extra="ignore")

    items: list[SchedulerListItem]
    pagination: SchedulerPagination


class SchedulerFilterOptions(BaseModel):
    """The resources and projects the scheduler list can be filtered by."""

    model_config = ConfigDict(extra="ignore")

    resources: list[SchedulerResourceRef]
    projects: list[SchedulerProjectRef]


class SchedulerRunNowResponse(BaseModel):
    """The manual run that ``POST /v1/schedulers/{scheduler_id}/run`` started."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    status: str
    trigger: str
    started_at: str = Field(alias="startedAt")


class SchedulerRunListItem(BaseModel):
    """One row of the scheduler run history."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    scheduler: dict[str, str]
    resource: SchedulerResourceRef
    project: SchedulerProjectRef
    status: str
    trigger: str
    started_at: str = Field(alias="startedAt")
    finished_at: str | None = Field(default=None, alias="finishedAt")
    duration_ms: int | None = Field(default=None, alias="durationMs")
    execution_id: str | None = Field(default=None, alias="executionId")
    error: dict[str, Any] | None = None


class SchedulerRunListResponse(BaseModel):
    """Paginated scheduler run history."""

    model_config = ConfigDict(extra="ignore")

    items: list[SchedulerRunListItem]
    pagination: SchedulerPagination


class SchedulerRunConfig(BaseModel):
    """The schedule a run was started under."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    cron: str
    human_readable_schedule: str = Field(alias="humanReadableSchedule")
    timezone: str


class SchedulerRunResult(BaseModel):
    """The result of a run, when the run has one to show."""

    model_config = ConfigDict(extra="ignore")

    available: bool
    content: Any | None = None


class SchedulerRunLogEntry(BaseModel):
    """One log line of a run."""

    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    timestamp: str
    level: str
    message: str
    step: str | None = None


class SchedulerRunDetail(BaseModel):
    """One scheduler run with its input, result and logs."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    scheduler: dict[str, str]
    resource: SchedulerResourceRef
    project: SchedulerProjectRef
    status: str
    trigger: str
    started_at: str = Field(alias="startedAt")
    finished_at: str | None = Field(default=None, alias="finishedAt")
    duration_ms: int | None = Field(default=None, alias="durationMs")
    execution_id: str | None = Field(default=None, alias="executionId")
    scheduler_config: SchedulerRunConfig | None = Field(
        default=None, alias="schedulerConfig"
    )
    input: dict[str, Any] | None = None
    result: SchedulerRunResult
    logs: list[SchedulerRunLogEntry]
    conversation_id: str | None = Field(default=None, alias="conversationId")
    resource_execution_id: str | None = Field(default=None, alias="resourceExecutionId")
    workflow_execution_id: str | None = Field(default=None, alias="workflowExecutionId")
    error: dict[str, Any] | None = None
    input_tokens: int | None = Field(default=None, alias="inputTokens")
    output_tokens: int | None = Field(default=None, alias="outputTokens")
    execution_cost: float | None = Field(default=None, alias="executionCost")
