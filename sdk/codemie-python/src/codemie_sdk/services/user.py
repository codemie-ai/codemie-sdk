"""User service implementation."""

from typing import Any, Dict, List, Optional

from ..models.user import (
    AdminUserConversation,
    AdminUserProject,
    CodeMieUserDetail,
    FavoritesData,
    FavoritesList,
    LocalRegistrationResponse,
    PaginatedUserListResponse,
    User,
    UserData,
    UserPreferences,
    UserProjectsResponse,
)
from ..utils.http import ApiRequestHandler, TokenSource

FAVORITES_KINDS = ("assistants", "skills", "workflows", "hosted-applications")


class UserService:
    """Service for managing user profile and preferences."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the User service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates. Default: True
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def about_me(self) -> User:
        """Get current user profile.

        Returns:
            User profile information
        """
        return self._api.get("/v1/user", User, wrap_response=False)

    def register_local_account(
        self,
        email: str,
        username: str,
        password: str,
        name: Optional[str] = None,
    ) -> LocalRegistrationResponse:
        """Sign up a new account (local auth mode only, limited to a few calls per hour).

        The endpoint is public, so the request carries no Authorization header.

        Args:
            email: Email address of the new account
            username: Username (3-50 chars)
            password: Password of the new account
            name: Optional display name, the username when omitted

        Returns:
            The access token and the new user, or only a message when the deployment
            requires the email to be verified first
        """
        payload = {"email": email, "username": username, "password": password}
        if name is not None:
            payload["name"] = name
        return self._api.post(
            "/v1/local-auth/register",
            LocalRegistrationResponse,
            json_data=payload,
            wrap_response=False,
            include_auth=False,
        )

    def update_profile(
        self,
        name: Optional[str] = None,
        picture: Optional[str] = None,
        email: Optional[str] = None,
    ) -> User:
        """Update the current user's own profile (local auth mode only).

        Args:
            name: New display name
            picture: New picture URL
            email: New email address

        Returns:
            The updated user profile
        """
        fields = {"name": name, "picture": picture, "email": email}
        return self._api.put(
            "/v1/user/profile",
            User,
            json_data={k: v for k, v in fields.items() if v is not None},
            wrap_response=False,
        )

    def get_data(self) -> UserData:
        """Get user data and preferences.

        Returns:
            User data and preferences
        """
        return self._api.get("/v1/user/data", UserData, wrap_response=False)

    def list_admin_users(
        self,
        page: int = 0,
        per_page: int = 20,
        search: Optional[str] = None,
        filters: Optional[str] = None,
    ) -> PaginatedUserListResponse:
        """List all users with pagination and filtering (admin only).

        Args:
            page: Page number (0-indexed)
            per_page: Results per page (10, 20, 50, or 100)
            search: Search string matching email, username, or name
            filters: Stringified JSON with filter keys: projects, user_type, is_active, platform_role, budgets
        """
        params: Dict[str, Any] = {"page": page, "per_page": per_page}
        if search is not None:
            params["search"] = search
        if filters is not None:
            params["filters"] = filters
        return self._api.get(
            "/v1/admin/users",
            PaginatedUserListResponse,
            params=params,
            wrap_response=False,
        )

    def get_admin_user(self, user_id: str) -> CodeMieUserDetail:
        """Get full details for a specific user (admin only).

        Args:
            user_id: The user's unique identifier
        """
        return self._api.get(
            f"/v1/admin/users/{user_id}", CodeMieUserDetail, wrap_response=False
        )

    def update_admin_user(self, user_id: str, **kwargs: Any) -> CodeMieUserDetail:
        """Update editable fields of a user (SuperAdmin only).

        Args:
            user_id: The user's unique identifier
            **kwargs: Fields to update (name, picture, is_admin, is_maintainer, is_active, project_limit, etc.)
        """
        return self._api.put(
            f"/v1/admin/users/{user_id}",
            CodeMieUserDetail,
            json_data=kwargs,
            wrap_response=False,
        )

    def get_user_projects(self, user_id: str) -> List[AdminUserProject]:
        """Get a user's project memberships (admin only).

        Args:
            user_id: The user's unique identifier
        """
        response = self._api.get(
            f"/v1/admin/users/{user_id}/projects",
            UserProjectsResponse,
            wrap_response=False,
        )
        return response.projects

    def assign_user_to_project(
        self,
        user_id: str,
        project_name: str,
        is_project_admin: bool = False,
    ) -> dict:
        """Grant a user access to a project (SuperAdmin only).

        Args:
            user_id: The user's unique identifier
            project_name: Name of the project to grant access to
            is_project_admin: Whether the user should be a project admin
        """
        return self._api.post(
            f"/v1/admin/users/{user_id}/projects",
            dict,
            json_data={
                "project_name": project_name,
                "is_project_admin": is_project_admin,
            },
            wrap_response=False,
        )

    def remove_user_from_project(self, user_id: str, project_name: str) -> None:
        """Remove a user's access to a project (SuperAdmin only).

        Args:
            user_id: The user's unique identifier
            project_name: Name of the project to remove access from
        """
        self._api.delete(
            f"/v1/admin/users/{user_id}/projects/{project_name}",
            dict,
            wrap_response=False,
        )

    def update_user_project_role(
        self, user_id: str, project_name: str, is_project_admin: bool
    ) -> None:
        """Change a user's role within a project (SuperAdmin only).

        Args:
            user_id: The user's unique identifier
            project_name: Name of the project
            is_project_admin: Whether the user should be a project admin
        """
        self._api.put(
            f"/v1/admin/users/{user_id}/projects/{project_name}",
            dict,
            json_data={"is_project_admin": is_project_admin},
            wrap_response=False,
        )

    def set_default_project(self, user_id: str, project_name: str) -> dict:
        """Mark a project as the user's default project (admin or maintainer).

        Replaces any previously set default. The user must be a member of the project.

        Args:
            user_id: The user's unique identifier
            project_name: Name of the project to mark as default
        """
        return self._api.put(
            f"/v1/admin/users/{user_id}/projects/{project_name}/default",
            dict,
            json_data={},
            wrap_response=False,
        )

    def clear_default_project(self, user_id: str, project_name: str) -> dict:
        """Unset a project as the user's default project (admin or maintainer).

        Args:
            user_id: The user's unique identifier
            project_name: Name of the project to unset as default
        """
        return self._api.delete(
            f"/v1/admin/users/{user_id}/projects/{project_name}/default",
            dict,
            wrap_response=False,
        )

    def deactivate_user(self, user_id: str) -> dict:
        """Deactivate (soft-delete) a user (SuperAdmin only).

        Args:
            user_id: The user's unique identifier

        Returns:
            Response body, e.g. {"message": "User deactivated successfully"}
        """
        return self._api.delete(
            f"/v1/admin/users/{user_id}",
            dict,
            wrap_response=False,
        )

    def reactivate_user(self, user_id: str) -> CodeMieUserDetail:
        """Reactivate a previously deactivated user (SuperAdmin only).

        Reactivation has its own endpoint: updating a user with is_active=True is
        refused by the API.

        Args:
            user_id: The user's unique identifier

        Returns:
            Updated user details with is_active=True
        """
        return self._api.post(
            f"/v1/admin/users/{user_id}/reactivate",
            CodeMieUserDetail,
            wrap_response=False,
        )

    def remap_user(self, old_user_id: str, new_user_id: str) -> CodeMieUserDetail:
        """Remap a pre-Keycloak user id to a new id (SuperAdmin only).

        Rewrites the user's row and every table that references it (true FKs,
        denormalized user_id/created_by columns, JSONB CreatedByUser blobs) from
        `old_user_id` to `new_user_id` in one transaction. Re-running the same pair
        after a successful remap is a no-op that returns the existing user.

        Args:
            old_user_id: The id currently on the row.
            new_user_id: The id to move the row (and its content) to.

        Returns:
            The remapped user's details, at its new id.
        """
        return self._api.post(
            "/v1/admin/users/remap",
            CodeMieUserDetail,
            json_data={"old_user_id": old_user_id, "new_user_id": new_user_id},
            wrap_response=False,
        )

    def get_admin_user_conversation(
        self, user_id: str, conversation_id: str
    ) -> AdminUserConversation:
        """Get a conversation, scoped to the user id it must belong to (admin only).

        Args:
            user_id: The id the conversation's `user_id` must match.
            conversation_id: The conversation's unique identifier.

        Returns:
            The conversation, including its own `user_id`.
        """
        return self._api.get(
            f"/v1/admin/users/{user_id}/conversations/{conversation_id}",
            AdminUserConversation,
            wrap_response=False,
        )

    def get_preferences(self, user_id: str) -> UserPreferences:
        """Get the preferences record of a user: pinned assistants and favorites.

        Only the user themselves or a platform admin may read it.

        Args:
            user_id: The user's unique identifier
        """
        return self._api.get(
            f"/v1/preferences/{user_id}", UserPreferences, wrap_response=False
        )

    def update_favorites(
        self, user_id: str, favorites: FavoritesData | Dict[str, List[str]]
    ) -> UserPreferences:
        """Replace the favorites document of a user.

        The platform replaces the whole document, so a call that omits a kind (for example
        ``skills``) clears it: read the current favorites first and send them back together
        with the change. Pinned assistants are left as they are.

        Args:
            user_id: The user's unique identifier
            favorites: Favorited ids per kind, a ``FavoritesData`` or a dict with the keys
                ``assistants``, ``workflows``, ``skills`` and ``hosted_applications``
        """
        document = (
            favorites.model_dump()
            if isinstance(favorites, FavoritesData)
            else dict(favorites)
        )
        return self._api.put(
            f"/v1/preferences/{user_id}",
            UserPreferences,
            json_data={"favorites": document},
            wrap_response=False,
        )

    def get_favorites(
        self,
        user_id: str,
        kind: str,
        page: int = 0,
        per_page: int = 12,
        **filters: Any,
    ) -> FavoritesList:
        """List the favorites of a user of one kind as rendered cards, filtered and paged.

        Args:
            user_id: The user's unique identifier
            kind: One of ``assistants``, ``skills``, ``workflows`` or ``hosted-applications``
            page: Page number (0-indexed)
            per_page: Results per page (1 to 100)
            **filters: Filters the route of the kind accepts, such as ``search``, ``project``,
                ``categories``, ``created_by``, ``shared`` (all kinds but skills) and
                ``visibility`` (skills only). Filters set to None are not sent.

        Raises:
            ValueError: If ``kind`` is not one of the kinds above
        """
        if kind not in FAVORITES_KINDS:
            raise ValueError(
                f"Unknown favorites kind {kind!r}, expected one of {FAVORITES_KINDS}"
            )
        params: Dict[str, Any] = {"page": page, "per_page": per_page}
        params.update(
            {key: value for key, value in filters.items() if value is not None}
        )
        return self._api.get(
            f"/v1/preferences/{user_id}/favorites/{kind}",
            FavoritesList,
            params=params,
            wrap_response=False,
        )
