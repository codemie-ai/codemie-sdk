"""Models for category-related data structures."""

from pydantic import BaseModel, Field, ConfigDict
from pydantic import AliasChoices, model_validator


class Category(BaseModel):
    """Model for assistant category."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Category ID")
    name: str = Field(..., description="Category display name")
    description: str | None = Field(None, description="Category description")


class CategoryCreateRequest(BaseModel):
    """Model for creating a new category."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., description="Category name")
    description: str | None = Field(None, description="Category description")


class CategoryUpdateRequest(BaseModel):
    """Model for updating an existing category."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., description="Category name")
    description: str | None = Field(None, description="Category description")


class CategoryResponse(BaseModel):
    """Model for category response with assistant counts."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Category ID")
    name: str = Field(..., description="Category name")
    description: str | None = Field(None, description="Category description")
    marketplace_count: int = Field(
        default=0, description="Number of marketplace assistants in this category"
    )
    project_count: int = Field(
        default=0, description="Number of project assistants in this category"
    )
    marketplace_assistant_count: int = Field(
        default=0,
        validation_alias=AliasChoices(
            "marketplaceAssistantCount", "marketplace_assistant_count"
        ),
        description="Number of marketplace assistants in this category",
    )
    project_assistant_count: int = Field(
        default=0,
        validation_alias=AliasChoices(
            "projectAssistantCount", "project_assistant_count"
        ),
        description="Number of project assistants in this category",
    )
    marketplace_workflow_count: int = Field(
        default=0,
        validation_alias=AliasChoices(
            "marketplaceWorkflowCount", "marketplace_workflow_count"
        ),
        description="Number of marketplace workflows in this category",
    )
    project_workflow_count: int = Field(
        default=0,
        validation_alias=AliasChoices("projectWorkflowCount", "project_workflow_count"),
        description="Number of project workflows in this category",
    )
    marketplace_hosted_app_count: int = Field(
        default=0,
        validation_alias=AliasChoices(
            "marketplaceHostedAppCount", "marketplace_hosted_app_count"
        ),
        description="Number of marketplace hosted applications in this category",
    )
    project_hosted_app_count: int = Field(
        default=0,
        validation_alias=AliasChoices(
            "projectHostedAppCount", "project_hosted_app_count"
        ),
        description="Number of project hosted applications in this category",
    )
    total_usage_count: int = Field(
        default=0,
        validation_alias=AliasChoices("totalUsageCount", "total_usage_count"),
        description="Sum of the assistant, workflow and hosted application counts",
    )


class CategoryListMetadata(BaseModel):
    """Metadata for paginated category list response."""

    model_config = ConfigDict(extra="ignore")

    page: int = Field(..., description="Current page number (0-indexed)")
    per_page: int = Field(..., description="Items per page")
    total: int = Field(..., description="Total number of categories")
    total_pages: int = Field(..., description="Total number of pages")


class CategoryListResponse(BaseModel):
    """Model for paginated category list response."""

    model_config = ConfigDict(extra="ignore")

    items: list[CategoryResponse] = Field(
        default_factory=list, description="List of categories with counts"
    )
    metadata: CategoryListMetadata = Field(..., description="Pagination metadata")

    @model_validator(mode="before")
    @classmethod
    def _from_flat_page(cls, data):
        """Read the flat page the list endpoint returns.

        The endpoint answers ``categories`` with ``page``, ``per_page``, ``total`` and
        ``pages`` at the top level, not ``items`` and ``metadata``.
        """
        if isinstance(data, dict) and "categories" in data and "metadata" not in data:
            return {
                "items": data["categories"],
                "metadata": {
                    "page": data.get("page"),
                    "per_page": data.get("per_page"),
                    "total": data.get("total"),
                    "total_pages": data.get("pages"),
                },
            }
        return data
