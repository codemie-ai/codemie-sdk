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

"""The project budget error carries the platform status, reason and ungrouped-budget flag."""

from typing import get_args

from codemie_sdk.models.project_budget import ProjectBudgetError, ProjectBudgetErrorKind


def test_error_kinds_include_unavailable_and_access_denied():
    kinds = get_args(ProjectBudgetErrorKind)
    assert "unavailable" in kinds
    assert "access_denied" in kinds


def test_new_fields_default_to_none():
    error = ProjectBudgetError(
        "no_budget", "project has no budget: demo", project="demo"
    )
    assert error.status is None
    assert error.reason is None
    assert error.has_ungrouped_budgets is None


def test_has_ungrouped_budgets_keeps_true_false_and_unset_apart():
    assert (
        ProjectBudgetError(
            "no_budget", "m", has_ungrouped_budgets=True
        ).has_ungrouped_budgets
        is True
    )
    assert (
        ProjectBudgetError(
            "no_budget", "m", has_ungrouped_budgets=False
        ).has_ungrouped_budgets
        is False
    )
    assert ProjectBudgetError("no_budget", "m").has_ungrouped_budgets is None


def test_status_reason_and_cause_are_kept():
    cause = ValueError("boom")
    error = ProjectBudgetError(
        "access_denied",
        "Access denied",
        status=403,
        reason="Access denied",
        cause=cause,
    )
    assert error.status == 403
    assert error.reason == "Access denied"
    assert error.cause is cause
    assert error.__cause__ is cause
