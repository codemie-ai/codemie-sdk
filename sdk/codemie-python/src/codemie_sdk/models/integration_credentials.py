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

"""Credential key and select-option enums for integration types.

Each ``<Type>Keys`` enum lists the credential keys the platform accepts for an
integration type, and each ``<Type><KeyName>Options`` enum lists the stored
values of a select field. Members are ``StrEnum`` members, so ``str()``, f-strings and JSON all give the
plain value and ``CredentialValues.key`` stays a ``str``.

Keys are the names the platform stores (UI forms and the backend's
``LIST_OF_SENSITIVE_FIELDS``), not the tool config field names; the backend
encrypts and masks values by exact key match.

Two registries map enums to integration types: ``KEY_ENUMS`` and
``OPTION_ENUMS``. A test compares them with a committed snapshot of the
platform's stored key sets (``tests/data/credential_snapshot.json``); it does not
query a live platform. To refresh the snapshot, re-read the stored keys from the
UI forms and the backend, update the JSON, its ``sensitive`` list and its
``source.captured`` date, then rerun the test.

``sensitive`` in the snapshot is a mirror of ``SECRET_KEYS``; whoever refreshes
the snapshot also refreshes ``SECRET_KEYS``, from the platform masked list as of
the snapshot ``source.captured`` date. The two webhook keys
(``gitlab_webhook_token``, ``github_webhook_secret``) are secret in the SDK
though the platform stores them in clear text.

``MsTeamsKeys.ASSISTANT_IDS`` and ``WebhookKeys.GITLAB_FILTER_MR_ACTIONS`` are
UI-only keys in the snapshot: the UI defines them, the backend does not.

``RESOURCE_KEYS`` lists the keys that hold a reference to a platform resource.
MS Teams ``assistant_ids`` can name several assistants: ``CredentialValues.resource``
takes one ``ResourceRef`` or a list of them. The SDK does not cross-check ``kind`` against
``resource_type`` or a reference against ``RESOURCE_KEYS``; tools such as the
CDK do, using ``RESOURCE_KEYS`` as data.

Export decision: all enums and both registries are re-exported from
``codemie_sdk``. The module stays single-file while it is under ~800 lines.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from .integration import CredentialTypes


class JiraKeys(StrEnum):
    """Credential keys of the Jira integration."""

    URL = "url"
    USERNAME = "username"
    TOKEN = "token"
    CLOUD = "is_cloud"
    AUTH_TYPE = "auth_type"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class ConfluenceKeys(StrEnum):
    """Credential keys of the Confluence integration."""

    URL = "url"
    USERNAME = "username"
    TOKEN = "token"
    CLOUD = "is_cloud"
    AUTH_TYPE = "auth_type"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class GitKeys(StrEnum):
    """Credential keys of the Git integration."""

    AUTH_TYPE = "auth_type"
    URL = "url"
    TOKEN = "token"
    APP_ID = "app_id"
    PRIVATE_KEY = "private_key"
    INSTALLATION_ID = "installation_id"
    INSTANCE_URL = "instance_url"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class KubernetesKeys(StrEnum):
    """Credential keys of the Kubernetes integration."""

    URL = "kubernetes_url"
    TOKEN = "kubernetes_token"


class AwsKeys(StrEnum):
    """Credential keys of the AWS integration."""

    REGION = "aws_region"
    ACCESS_KEY_ID = "aws_access_key_id"
    SECRET_ACCESS_KEY = "aws_secret_access_key"
    SESSION_TOKEN = "aws_session_token"


class GcpKeys(StrEnum):
    """Credential keys of the GCP integration."""

    GCP_API_KEY = "gcp_api_key"


class KeycloakKeys(StrEnum):
    """Credential keys of the Keycloak integration."""

    BASE_URL = "base_url"
    REALM = "realm"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class AzureKeys(StrEnum):
    """Credential keys of the Azure integration."""

    SUBSCRIPTION_ID = "azure_subscription_id"
    TENANT_ID = "azure_tenant_id"
    CLIENT_ID = "azure_client_id"
    CLIENT_SECRET = "azure_client_secret"


class ElasticKeys(StrEnum):
    """Credential keys of the Elastic integration."""

    URL = "url"
    API_KEY_ID = "elastic_api_key_id"
    API_KEY = "elastic_api_key"


class OpenApiKeys(StrEnum):
    """Credential keys of the OpenAPI integration."""

    SPEC = "openapi_spec"
    IS_BASIC_AUTH = "is_basic_auth"
    USERNAME = "openapi_username"
    API_KEY = "openapi_api_key"
    AUTH_HEADER_NAME = "auth_header_name"


class EmailKeys(StrEnum):
    """Credential keys of the Email integration."""

    URL = "url"
    AUTH_TYPE = "auth_type"
    SMTP_USERNAME = "smtp_username"
    SMTP_PASSWORD = "smtp_password"
    OAUTH_FROM_EMAIL = "oauth_from_email"
    OAUTH_CLIENT_ID = "oauth_client_id"
    OAUTH_CLIENT_SECRET = "oauth_client_secret"
    OAUTH_TENANT_ID = "oauth_tenant_id"
    OAUTH_AUTHORITY = "oauth_authority"
    OAUTH_SCOPE = "oauth_scope"


class AzureDevOpsKeys(StrEnum):
    """Credential keys of the AzureDevOps integration."""

    URL = "url"
    TOKEN = "token"
    PROJECT = "project"
    ORGANIZATION = "organization"


class SonarKeys(StrEnum):
    """Credential keys of the Sonar integration."""

    URL = "url"
    TOKEN = "token"
    SONAR_PROJECT_NAME = "sonar_project_name"


class SqlKeys(StrEnum):
    """Credential keys of the SQL integration."""

    DIALECT = "dialect"
    HOST = "url"
    PORT = "port"
    USERNAME = "username"
    PASSWORD = "password"
    DATABASE_NAME = "database_name"
    TOKEN = "token"
    ORG = "org"
    BUCKET = "bucket"
    VERIFY_SSL = "verify_ssl"


class TelegramKeys(StrEnum):
    """Credential keys of the Telegram integration."""

    TOKEN = "token"


class ZephyrScaleKeys(StrEnum):
    """Credential keys of the ZephyrScale integration."""

    URL = "url"
    TOKEN = "token"


class ServiceNowKeys(StrEnum):
    """Credential keys of the ServiceNow integration."""

    URL = "url"
    API_KEY = "api_key"


class ReportPortalKeys(StrEnum):
    """Credential keys of the ReportPortal integration."""

    URL = "url"
    API_KEY = "api_key"
    PROJECT = "project"


class XrayKeys(StrEnum):
    """Credential keys of the Xray integration."""

    BASE_URL = "base_url"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class SharePointKeys(StrEnum):
    """Credential keys of the SharePoint integration."""

    URL = "url"
    TENANT_ID = "tenant_id"
    CLIENT_ID = "client_id"
    CLIENT_SECRET = "client_secret"


class XWikiKeys(StrEnum):
    """Credential keys of the XWiki integration."""

    URL = "url"
    USERNAME = "username"
    TOKEN = "token"
    USE_BEARER = "use_bearer"


class ExchangeKeys(StrEnum):
    """Credential keys of the MSExchange integration."""

    AUTH_TYPE = "auth_type"
    MAILBOX = "mailbox"
    EWS_URL = "ews_url"
    SERVICE_ACCOUNT_USERNAME = "service_account_username"
    SERVICE_ACCOUNT_PASSWORD = "service_account_password"
    OAUTH_TENANT_ID = "oauth_tenant_id"
    OAUTH_CLIENT_ID = "oauth_client_id"
    OAUTH_CLIENT_SECRET = "oauth_client_secret"


class SchedulerKeys(StrEnum):
    """Credential keys of the Scheduler integration."""

    IS_ENABLED = "is_enabled"
    SCHEDULE = "schedule"
    TIMEZONE = "timezone"
    RESOURCE_TYPE = "resource_type"
    RESOURCE_ID = "resource_id"
    PROMPT = "prompt"


class WebhookKeys(StrEnum):
    """Credential keys of the Webhook integration."""

    WEBHOOK_ID = "webhook_id"
    IS_ENABLED = "is_enabled"
    SECURE_HEADER_NAME = "secure_header_name"
    SECURE_HEADER_VALUE = "secure_header_value"
    GITHUB_WEBHOOK_SECRET = "github_webhook_secret"
    GITHUB_EVENT_FILTER = "github_event_filter"
    GITHUB_REQUIRE_SHA256 = "github_require_sha256"
    GITLAB_WEBHOOK_TOKEN = "gitlab_webhook_token"
    GITLAB_FILTER_MR_ACTIONS = "gitlab_filter_mr_actions"
    GITLAB_EVENT_FILTER = "gitlab_event_filter"
    RESOURCE_TYPE = "resource_type"
    RESOURCE_ID = "resource_id"


class PluginKeys(StrEnum):
    """Credential keys of the Plugin integration."""

    PLUGIN_KEY = "plugin_key"


class FileSystemKeys(StrEnum):
    """Credential keys of the FileSystem integration."""

    ROOT_DIRECTORY = "root_directory"
    ACTIVATE_COMMAND = "activate_command"


class DialKeys(StrEnum):
    """Credential keys of the DIAL integration."""

    URL = "url"
    API_KEY = "api_key"
    API_VERSION = "api_version"


class A2aKeys(StrEnum):
    """Credential keys of the A2A integration."""

    AUTH_TYPE = "auth_type"
    AUTH_VALUE = "auth_value"
    HEADER_NAME = "header_name"
    USERNAME = "username"
    PASSWORD = "password"
    AWS_REGION = "aws_region"
    AWS_ACCESS_KEY_ID = "aws_access_key_id"
    AWS_SECRET_ACCESS_KEY = "aws_secret_access_key"
    AWS_SESSION_TOKEN = "aws_session_token"
    AWS_SERVICE_NAME = "aws_service_name"


class LiteLlmKeys(StrEnum):
    """Credential keys of the LiteLLM integration."""

    API_KEY = "api_key"
    URL = "url"


class MsTeamsKeys(StrEnum):
    """Credential keys of the MSTeams integration."""

    ASSISTANT_IDS = "assistant_ids"


class ConfluenceAuthTypeOptions(StrEnum):
    """Stored values of the Confluence ``auth_type`` select."""

    PAT = "pat"
    OAUTH = "oauth"


class JiraAuthTypeOptions(StrEnum):
    """Stored values of the Jira ``auth_type`` select."""

    PAT = "pat"
    OAUTH = "oauth"


class A2aAuthTypeOptions(StrEnum):
    """Stored values of the A2A ``auth_type`` select."""

    APIKEY = "apikey"
    BASIC = "basic"
    BEARER = "bearer"
    AWS_SIGNATURE = "aws_signature"


class EmailAuthTypeOptions(StrEnum):
    """Stored values of the Email ``auth_type`` select."""

    BASIC = "basic"
    OAUTH_AZURE = "oauth_azure"


class GitAuthTypeOptions(StrEnum):
    """Stored values of the Git ``auth_type`` select."""

    PAT = "pat"
    GITHUB_APP = "github_app"
    OAUTH = "oauth"


class ExchangeAuthTypeOptions(StrEnum):
    """Stored values of the MSExchange ``auth_type`` select."""

    OAUTH_AZURE = "oauth_azure"
    NTLM = "ntlm"


class SchedulerResourceTypeOptions(StrEnum):
    """Stored values of the Scheduler ``resource_type`` select."""

    ASSISTANT = "assistant"
    WORKFLOW = "workflow"
    DATASOURCE = "datasource"


class SqlDialectOptions(StrEnum):
    """Stored values of the SQL ``dialect`` select."""

    MYSQL = "mysql"
    POSTGRES = "postgres"
    INFLUXDB = "influxdb"
    MSSQL = "mssql"


class WebhookGitlabEventFilterOptions(StrEnum):
    """Stored values of the Webhook ``gitlab_event_filter`` select."""

    OPEN = "open"
    UPDATE = "update"
    CLOSE = "close"
    REOPEN = "reopen"
    MERGE = "merge"
    APPROVED_UNAPPROVED = "approved,unapproved"


class WebhookResourceTypeOptions(StrEnum):
    """Stored values of the Webhook ``resource_type`` select."""

    ASSISTANT = "assistant"
    WORKFLOW = "workflow"
    DATASOURCE = "datasource"


KEY_ENUMS: Mapping[CredentialTypes, type[StrEnum]] = MappingProxyType(
    {
        CredentialTypes.JIRA: JiraKeys,
        CredentialTypes.CONFLUENCE: ConfluenceKeys,
        CredentialTypes.GIT: GitKeys,
        CredentialTypes.KUBERNETES: KubernetesKeys,
        CredentialTypes.AWS: AwsKeys,
        CredentialTypes.GCP: GcpKeys,
        CredentialTypes.KEYCLOAK: KeycloakKeys,
        CredentialTypes.AZURE: AzureKeys,
        CredentialTypes.ELASTIC: ElasticKeys,
        CredentialTypes.OPENAPI: OpenApiKeys,
        CredentialTypes.EMAIL: EmailKeys,
        CredentialTypes.AZURE_DEVOPS: AzureDevOpsKeys,
        CredentialTypes.SONAR: SonarKeys,
        CredentialTypes.SQL: SqlKeys,
        CredentialTypes.TELEGRAM: TelegramKeys,
        CredentialTypes.ZEPHYR_SCALE: ZephyrScaleKeys,
        CredentialTypes.SERVICE_NOW: ServiceNowKeys,
        CredentialTypes.REPORT_PORTAL: ReportPortalKeys,
        CredentialTypes.XRAY: XrayKeys,
        CredentialTypes.SHAREPOINT: SharePointKeys,
        CredentialTypes.XWIKI: XWikiKeys,
        CredentialTypes.MS_EXCHANGE: ExchangeKeys,
        CredentialTypes.SCHEDULER: SchedulerKeys,
        CredentialTypes.WEBHOOK: WebhookKeys,
        CredentialTypes.PLUGIN: PluginKeys,
        CredentialTypes.FILESYSTEM: FileSystemKeys,
        CredentialTypes.DIAL: DialKeys,
        CredentialTypes.A2A: A2aKeys,
        CredentialTypes.LITE_LLM: LiteLlmKeys,
        CredentialTypes.MS_TEAMS: MsTeamsKeys,
    }
)

OPTION_ENUMS: Mapping[tuple[CredentialTypes, str], type[StrEnum]] = MappingProxyType(
    {
        (CredentialTypes.A2A, "auth_type"): A2aAuthTypeOptions,
        (CredentialTypes.CONFLUENCE, "auth_type"): ConfluenceAuthTypeOptions,
        (CredentialTypes.JIRA, "auth_type"): JiraAuthTypeOptions,
        (CredentialTypes.EMAIL, "auth_type"): EmailAuthTypeOptions,
        (CredentialTypes.GIT, "auth_type"): GitAuthTypeOptions,
        (CredentialTypes.MS_EXCHANGE, "auth_type"): ExchangeAuthTypeOptions,
        (CredentialTypes.SCHEDULER, "resource_type"): SchedulerResourceTypeOptions,
        (CredentialTypes.SQL, "dialect"): SqlDialectOptions,
        (
            CredentialTypes.WEBHOOK,
            "gitlab_event_filter",
        ): WebhookGitlabEventFilterOptions,
        (CredentialTypes.WEBHOOK, "resource_type"): WebhookResourceTypeOptions,
    }
)

SECRET_KEYS: frozenset[str] = frozenset(
    {
        "token",
        "kubernetes_token",
        "aws_secret_access_key",
        "aws_access_key_id",
        "aws_session_token",
        "gcp_api_key",
        "client_secret",
        "azure_client_secret",
        "elastic_api_key_id",
        "elastic_api_key",
        "api_key",
        "plugin_key",
        "smtp_password",
        "oauth_client_secret",
        "openapi_api_key",
        "password",
        "secure_header_value",
        "env_vars",
        "auth_value",
        "private_key",
        "access_token",
        "refresh_token",
        "ssh_key",
        "ssh_passphrase",
        "service_account_password",
        "gitlab_webhook_token",
        "github_webhook_secret",
    }
)


_DEFINED_KEYS: Mapping[CredentialTypes, frozenset[str]] = MappingProxyType(
    {t: frozenset(m.value for m in enum_cls) for t, enum_cls in KEY_ENUMS.items()}
)


def is_secret_key(credential_type: CredentialTypes, key: str) -> bool:
    """Tell whether a credential key holds a secret.

    Unknown keys, and types without a key enum (MCP, Google OAuth), count as
    secret. A key is not secret only when the type defines it and it is not in
    ``SECRET_KEYS``.
    """
    if key not in _DEFINED_KEYS.get(credential_type, frozenset()):
        return True
    return key in SECRET_KEYS


RESOURCE_KEYS: Mapping[CredentialTypes, frozenset[str]] = MappingProxyType(
    {
        CredentialTypes.WEBHOOK: frozenset({WebhookKeys.RESOURCE_ID.value}),
        CredentialTypes.SCHEDULER: frozenset({SchedulerKeys.RESOURCE_ID.value}),
        CredentialTypes.MS_TEAMS: frozenset({MsTeamsKeys.ASSISTANT_IDS.value}),
    }
)
