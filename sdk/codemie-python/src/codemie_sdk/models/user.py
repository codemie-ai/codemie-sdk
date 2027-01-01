"""Models for user-related data structures."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PaginationInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    total: int
    page: int
    per_page: int


class AdminUserProjectInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    display_name: Optional[str] = None
    is_project_admin: bool = False
    is_default: bool = False


class UserBudgetAssignmentInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category: str
    budget_id: str
    budget_name: Optional[str] = None
    max_budget: Optional[float] = None
    budget_duration: Optional[str] = None
    budget_reset_at: Optional[str] = None
    current_spending: Optional[float] = None
    spend_unavailable: bool = False
    spend_partial: bool = False
    spend_missing_amount: Optional[float] = None


class AdminUserListItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    username: str
    email: str
    name: Optional[str] = None
    user_type: Optional[str] = None
    is_active: bool
    is_admin: bool
    is_maintainer: bool = False
    auth_source: Optional[str] = None
    last_login_at: Optional[str] = None
    projects: List[AdminUserProjectInfo] = []
    budget_assignments: List[UserBudgetAssignmentInfo] = []
    date: Optional[str] = None


class PaginatedUserListResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    data: List[AdminUserListItem]
    pagination: PaginationInfo


class CodeMieUserDetail(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    username: str
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None
    user_type: Optional[str] = None
    is_active: bool
    is_admin: bool
    is_maintainer: bool = False
    auth_source: Optional[str] = None
    email_verified: bool = False
    last_login_at: Optional[str] = None
    projects: List[AdminUserProjectInfo] = []
    project_limit: Optional[int] = None
    knowledge_bases: List[str] = []
    date: Optional[str] = None
    update_date: Optional[str] = None
    deleted_at: Optional[str] = None


class LocalRegistrationResponse(BaseModel):
    """Result of a sign-up on a local-auth deployment.

    With email verification off the account can be used at once: ``access_token`` and ``user``
    are set. With it on only ``message`` is set, and the account waits for the verification.
    """

    model_config = ConfigDict(extra="ignore")

    access_token: Optional[str] = None
    user: Optional[CodeMieUserDetail] = None
    message: Optional[str] = None


class AdminUserProject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    project_name: str
    is_project_admin: bool = False
    is_default: bool = False
    date: Optional[str] = None


class UserProjectsResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    projects: List[AdminUserProject] = []


class AdminUserConversation(BaseModel):
    """A conversation fetched by (user_id, conversation_id) via the admin API.

    Only the fields the SDK's admin remap/ownership checks need; the backend
    document carries many more (history, assistant data, etc.).
    """

    model_config = ConfigDict(extra="ignore")

    conversation_id: str
    user_id: Optional[str] = None


class User(BaseModel):
    """Model representing a user profile."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    user_id: str = Field(
        description="Unique identifier of the user", validation_alias="userId"
    )
    name: str = Field(description="Full name of the user")
    username: str = Field(description="Username for authentication")
    email: str = Field(description="User email")
    is_admin: bool = Field(
        description="Whether the user has admin privileges", validation_alias="isAdmin"
    )
    applications: list[str] = Field(
        default_factory=list, description="List of applications the user has access to"
    )
    applications_admin: list[str] = Field(
        default_factory=list,
        description="List of applications where user has admin rights",
        validation_alias="applicationsAdmin",
    )
    projects: list[AdminUserProjectInfo] = Field(
        default_factory=list,
        description="Projects the user belongs to, including the default-project flag",
    )
    picture: str = Field(default="", description="URL to user's profile picture")
    knowledge_bases: list[str] = Field(
        default_factory=list,
        description="List of knowledge bases the user has access to",
        validation_alias="knowledgeBases",
    )


class UserData(BaseModel):
    """Model representing user data."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str | None = Field(
        default=None, description="Unique identifier of the user data record"
    )
    date: str | None = Field(default=None, description="Creation timestamp")
    update_date: str | None = Field(default=None, description="Last update timestamp")
    user_id: str | None = Field(default=None, description="Associated user identifier")


class FavoritesData(BaseModel):
    """The favorites document of a user: ids of the favorited items, per kind."""

    model_config = ConfigDict(extra="ignore")

    assistants: List[str] = Field(default_factory=list)
    workflows: List[str] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    hosted_applications: List[str] = Field(default_factory=list)


class UserPreferences(BaseModel):
    """Preferences record of a user: pinned assistants and the favorites document."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    pinned_assistants: List[str] = Field(default_factory=list)
    favorites: FavoritesData = Field(default_factory=FavoritesData)


class FavoritesList(BaseModel):
    """One page of a user's favorites of one kind, as rendered cards.

    Each entry of ``data`` is the card the platform renders for the item; its keys depend on
    the kind (hosted application cards carry ``suspended``, for example).
    """

    model_config = ConfigDict(extra="ignore")

    data: List[Dict[str, Any]] = Field(default_factory=list)
    page: int
    per_page: int
    total: int
    pages: int
