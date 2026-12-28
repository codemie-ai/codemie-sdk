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

"""Project budgets service for the CodeMie SDK (administration of per-project budgets)."""

from ..utils import ApiRequestHandler, TokenSource


class ProjectBudgetsService:
    """Service for the administration routes of project budgets under ``/v1/admin/project-budgets``."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the project budgets service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def reset(self, budget_id: str) -> dict:
        """Reset a project budget and its member enforcement state (maintainer only).

        The spend counters of the budget are cleared through the active budget
        provider. A caller who is not a maintainer (403), an unknown budget id (404) and
        a provider failure raise ``requests.HTTPError``.

        Args:
            budget_id: The project budget identifier

        Returns:
            The budget after the reset, as the API returns it (``budget_id``,
            ``project_name``, ``budget_category``, ``budget_reset_at`` and the rest of
            the project budget fields).
        """
        if not budget_id:
            raise ValueError("budget_id must be a non-empty string")
        return self._api.post(
            f"/v1/admin/project-budgets/{budget_id}/reset",
            dict,
            wrap_response=False,
        )
