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

"""Unit tests for the category usage counts and the category list page."""

from codemie_sdk.models.categories import CategoryListResponse, CategoryResponse


def _category_payload(**overrides):
    payload = {
        "id": "data_analysis",
        "name": "Data Analysis",
        "description": "Analysis helpers",
        "marketplaceAssistantCount": 1,
        "projectAssistantCount": 2,
        "marketplaceWorkflowCount": 3,
        "projectWorkflowCount": 4,
        "marketplaceHostedAppCount": 5,
        "projectHostedAppCount": 6,
        "totalUsageCount": 21,
        "createdAt": "2026-01-01T00:00:00Z",
    }
    payload.update(overrides)
    return payload


def test_category_reads_every_usage_count_from_the_camel_case_keys():
    category = CategoryResponse.model_validate(_category_payload())

    assert category.marketplace_assistant_count == 1
    assert category.project_assistant_count == 2
    assert category.marketplace_workflow_count == 3
    assert category.project_workflow_count == 4
    assert category.marketplace_hosted_app_count == 5
    assert category.project_hosted_app_count == 6
    assert category.total_usage_count == 21


def test_category_without_usage_counts_defaults_them_to_zero():
    category = CategoryResponse.model_validate(
        {"id": "data_analysis", "name": "Data Analysis"}
    )

    assert category.project_workflow_count == 0
    assert category.total_usage_count == 0


def test_category_list_reads_the_flat_page_the_endpoint_returns():
    page = CategoryListResponse.model_validate(
        {
            "categories": [_category_payload()],
            "page": 0,
            "per_page": 10,
            "total": 1,
            "pages": 1,
        }
    )

    assert [item.id for item in page.items] == ["data_analysis"]
    assert page.items[0].project_hosted_app_count == 6
    assert page.metadata.page == 0
    assert page.metadata.per_page == 10
    assert page.metadata.total == 1
    assert page.metadata.total_pages == 1


def test_category_list_still_reads_items_with_metadata():
    page = CategoryListResponse.model_validate(
        {
            "items": [_category_payload()],
            "metadata": {"page": 0, "per_page": 10, "total": 1, "total_pages": 1},
        }
    )

    assert page.items[0].name == "Data Analysis"
    assert page.metadata.total_pages == 1
