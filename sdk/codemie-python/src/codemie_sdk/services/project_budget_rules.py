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

"""Local rules for project budgets: percentage split, assign inputs, active group.

Behaviour matches the Node SDK; one shared case table runs in both test suites.
"""

import math
import re
from typing import Any, Mapping, Sequence

from ..models.project_budget import ProjectBudgetError, ProjectBudgetGroup

CATEGORIES = ("platform", "cli", "premium_models")
SUM_TOLERANCE = 0.5
AMOUNT_TOLERANCE = 0.01
DURATION_PATTERN = re.compile(r"^[1-9]\d*[smhd]$", re.ASCII)
_DURATION_SOURCE = r"^[1-9]\d*[smhd]$"


def _invalid(message: str) -> ProjectBudgetError:
    return ProjectBudgetError("invalid_request", message)


def _is_finite(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an int too large for a float
        return False


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(value)


def _round9(value: float) -> float:
    scaled = value * 1e9
    if not math.isfinite(scaled):
        return value
    return math.floor(scaled + 0.5) / 1e9


def resolve_split(categories: Mapping[str, float] | None = None) -> dict[str, float]:
    """Resolve a percentage split.

    No split (None or empty) means 100% platform; an unnamed remainder goes to platform; when
    platform is named the percentages must sum to 100 within 0.5. Categories at 0 are left out.

    Raises:
        ProjectBudgetError: kind ``invalid_request``.
    """
    named = list((categories or {}).items())
    if not named:
        return {"platform": 100}
    for name, pct in named:
        if name not in CATEGORIES:
            raise _invalid(
                f"unknown category: {name} (expected one of {', '.join(CATEGORIES)})"
            )
        if not _is_finite(pct):
            raise _invalid(f"percentage for {name} must be finite")
        if pct < 0 or pct > 100:
            raise _invalid(f"percentage for {name} must be between 0 and 100")
    split = {name: pct for name, pct in named if pct > 0 or name == "platform"}
    total = sum(pct for _, pct in named)
    if "platform" in dict(named):
        if not split["platform"] > 0:
            raise _invalid("platform must be greater than 0")
        if abs(total - 100) > SUM_TOLERANCE:
            raise _invalid(
                f"category percentages must sum to 100 (within {SUM_TOLERANCE}), got {_fmt(total)}"
            )
        return split
    remainder = _round9(100 - total)
    if remainder <= 0:
        raise _invalid(
            f"nothing left for platform: the named categories already take {_fmt(total)}%"
        )
    return {"platform": remainder, **split}


def resolve_amounts(
    amounts: Mapping[str, float], total: float | None = None
) -> tuple[float, dict[str, float]]:
    """Resolve per-category amounts into the total and a percentage split.

    The total is the sum of the amounts, rounded to 9 decimals. A given total must match that
    sum within ``AMOUNT_TOLERANCE`` and is then kept. Platform must be named, because the total
    is the sum: an unnamed platform would get nothing.

    Raises:
        ProjectBudgetError: kind ``invalid_request``.
    """
    for name, amount in amounts.items():
        if name not in CATEGORIES:
            raise _invalid(
                f"unknown category: {name} (expected one of {', '.join(CATEGORIES)})"
            )
        if not _is_finite(amount):
            raise _invalid(f"amount for {name} must be finite")
        if amount <= 0:
            raise _invalid(f"amount for {name} must be positive")
    amount_sum = _round9(sum(amounts.values()))
    if total is not None:
        if not _is_finite(total):
            raise _invalid("total must be finite")
        if abs(_round9(total - amount_sum)) > AMOUNT_TOLERANCE:
            raise _invalid(
                f"total {_fmt(total)} does not match the sum of the amounts {_fmt(amount_sum)}"
            )
    if "platform" not in amounts:
        raise _invalid(
            "nothing left for platform: name platform among the amounts, the total is their sum"
        )
    percents = {
        name: _round9(amount * 100 / amount_sum) for name, amount in amounts.items()
    }
    return (amount_sum if total is None else total), resolve_split(percents)


def validate_assign(total_amount: float, budget_duration: str) -> None:
    """Validate the total and the duration of a new budget.

    Raises:
        ProjectBudgetError: kind ``invalid_request``.
    """
    if not _is_finite(total_amount):
        raise _invalid("total must be finite")
    if total_amount <= 0:
        raise _invalid("total must be positive")
    if not isinstance(budget_duration, str) or not DURATION_PATTERN.fullmatch(
        budget_duration
    ):
        raise _invalid(
            f'duration must match {_DURATION_SOURCE} (for example 30d), got "{budget_duration}"'
        )


def _deleted_at(item: ProjectBudgetGroup | Mapping[str, Any]) -> Any:
    if isinstance(item, Mapping):
        return item.get("deleted_at")
    return getattr(item, "deleted_at", None)


def active_group(
    items: Sequence[ProjectBudgetGroup | Mapping[str, Any]], project: str
) -> ProjectBudgetGroup | Mapping[str, Any]:
    """Pick the active group (``deleted_at`` unset) from a list that also holds removed groups.

    ``items`` may hold group models or plain dicts (the raw list returns dicts); the picked
    item is returned as given.

    Raises:
        ProjectBudgetError: ``no_budget`` when none is active, ``multiple_active_groups`` for two
            or more.
    """
    active = [item for item in items if _deleted_at(item) is None]
    if not active:
        raise ProjectBudgetError(
            "no_budget", f"project has no budget: {project}", project=project
        )
    if len(active) > 1:
        raise ProjectBudgetError(
            "multiple_active_groups",
            f"project {project} has {len(active)} active budget groups (expected one)",
            project=project,
        )
    return active[0]
