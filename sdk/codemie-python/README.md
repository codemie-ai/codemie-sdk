# CodeMie Python SDK

Python SDK for CodeMie services. This SDK provides a comprehensive interface to interact with CodeMie services, including LLM (Large Language Models), assistants, workflows, and tools.

See the [parity guide](../../docs/PARITY.md) for how this SDK relates to the Node.js SDK.

## Table of Contents

- [Installation](#installation)
- [Usage](#usage)
  - [Basic Usage](#basic-usage)
- [Service Details](#service-details)
  - [LLM Service](#llm-service)
  - [Assistant Service](#assistant-service)
    - [Core Methods](#core-methods)
    - [Advanced Features](#advanced-features)
    - [Prompt Variables Support](#prompt-variables-support)
    - [Headroom (token compression)](#headroom-token-compression)
    - [Assistant Versioning](#assistant-versioning)
  - [Datasource Service](#datasource-service)
    - [Supported Datasource Types](#supported-datasource-types)
    - [Core Methods](#core-methods-1)
    - [Datasource Status](#datasource-status)
    - [Best Practices for Datasources](#best-practices-for-datasources)
  - [Integration Service](#integration-service)
    - [Integration Types](#integration-types)
    - [Core Methods](#core-methods-2)
    - [Credential Key Enums](#credential-key-enums)
    - [Secret Keys and Resource References](#secret-keys-and-resource-references)
    - [Best Practices for Integrations](#best-practices-for-integrations)
  - [Project Service](#project-service)
  - [Workflow Service](#workflow-service)
    - [Core Methods](#core-methods-3)
    - [Workflow Execution](#workflow-execution)
    - [Workflow Configuration](#workflow-configuration)
    - [Workflow Builder](#workflow-builder)
    - [Workflow Node Types](#workflow-node-types)
    - [Best Practices](#best-practices)
    - [Error Handling](#error-handling)
    - [Workflow Status Monitoring](#workflow-status-monitoring)
  - [Conversation Service](#conversation-service)
    - [Core Methods](#core-methods-4)
  - [File Service](#file-service)
    - [Core Methods](#core-methods-5)
  - [User Service](#user-service)
    - [Core Methods](#core-methods-6)
  - [Task Service](#task-service)
    - [Core Methods](#core-methods-7)
  - [Webhook Service](#webhook-service)
    - [Core Methods](#core-methods-8)
  - [Vendor Services](#vendor-services)
    - [Vendor Assistant Service](#vendor-assistant-service)
    - [Vendor Workflow Service](#vendor-workflow-service)
    - [Vendor Knowledge Base Service](#vendor-knowledge-base-service)
    - [Vendor Guardrail Service](#vendor-guardrail-service)
- [Streaming (SSE)](#streaming-sse)
- [Error Handling](#error-handling-1)
- [Authentication](#authentication)
  - [Required Parameters](#required-parameters)
  - [Usage Examples](#usage-examples)
- [Best Practices](#best-practices-1)
- [Support](#support)
- [Development](#development)
  - [Setup](#setup)
  - [Code Quality](#code-quality)
  - [Building Package](#building-package)

## Installation

```sh
pip install codemie-sdk-python
```

## Usage

### Basic usage

```python
from codemie_sdk import CodeMieClient

# Initialize client with authentication parameters
client = CodeMieClient(
    auth_server_url="https://your-keycloak-host.example.com/auth",
    auth_client_id="your-client-id",
    auth_client_secret="your-client-secret",
    auth_realm_name="your-realm",
    codemie_api_domain="https://your-codemie-host.example.com/code-assistant-api"
)
```

## Service Details

### LLM Service

The LLM service provides access to language models and embedding models.

**Available Methods:**

1. **list()** - Retrieves a list of available LLM models
2. **list_embeddings()** - Retrieves a list of available embedding models

Each LLM model contains:
- Model identifier
- Model capabilities
- Configuration parameters

**Example:**
```python
# List available LLM models
llm_models = client.llms.list()

# Include all models, not only the default set
all_llm_models = client.llms.list(include_all=True)

# List available embedding models
embedding_models = client.llms.list_embeddings()
```

### Assistant Service

The Assistant service allows you to manage and interact with CodeMie assistants:

#### Core Methods

1. **List Assistants**
```python
assistants = client.assistants.list(
    minimal_response=True,  # Return minimal assistant info
    scope="visible_to_user",  # or "created_by_user"
    page=0,
    per_page=12,
    filters={"key": "value"}  # Optional filters
)
```

2. **Get Assistant Details**
```python
# By ID
assistant = client.assistants.get("assistant-id")

# By Slug
assistant = client.assistants.get_by_slug("assistant-slug")
```

3. **Create Assistant**
```python
from codemie_sdk.models.assistant import AssistantCreateRequest

request = AssistantCreateRequest(
    name="My Assistant",
    description="Assistant description",
    instructions="Assistant instructions",
    tools=["tool1", "tool2"],
    # Additional parameters as needed
)
new_assistant = client.assistants.create(request)
```

4. **Update Assistant**
```python
from codemie_sdk.models.assistant import AssistantUpdateRequest

request = AssistantUpdateRequest(
    name="Updated Name",
    description="Updated description",
    # Other fields to update
)
updated_assistant = client.assistants.update("assistant-id", request)
```

5. **Delete Assistant**
```python
result = client.assistants.delete("assistant-id")
```

#### Advanced Features

6. **Chat with Assistant (with MCP header propagation)**
```python
from codemie_sdk.models.assistant import AssistantChatRequest

chat_request = AssistantChatRequest(
    text="Your message here",
    stream=False,  # Set to True for streaming response
    propagate_headers=True,  # Enable propagation of X-* headers to MCP servers
)
# Pass X-* headers to forward to MCP servers
response = client.assistants.chat(
    "assistant-id",
    chat_request,
    headers={
        "X-Tenant-ID": "tenant-abc-123",
        "X-User-ID": "user-456",
        "X-Request-ID": "req-123",
    },
)
```

7. **Chat with Assistant by slug (with MCP header propagation)**
```python
chat_request = AssistantChatRequest(
    text="Your message here",
    propagate_headers=True,
)
response = client.assistants.chat_by_slug(
    "assistant-slug",
    chat_request,
    headers={
        "X-Environment": "production",
        "X-Feature-Flag-Beta": "true",
    },
)
```

8. **Utilize structured outputs with Assistant**
```python
from pydantic import BaseModel

class OutputSchema(BaseModel):
    requirements: list[str]

chat_request = AssistantChatRequest(
    text="Your message here",
    stream=False,
    output_schema=OutputSchema,
    # Additional parameters
)

response = client.assistants.chat("id", chat_request)
# response.generated is a Pydantic object
```
Or using JSON schema in dict format
```python
output_schema = {
    "properties": {
        "requirements": {
            "items": {"type": "string"},
            "title": "Requirements",
            "type": "array",
        }
    },
    "required": ["requirements"],
    "title": "OutputSchema",
    "type": "object",
}

chat_request = AssistantChatRequest(
    text="Your message here",
    stream=False,
    output_schema=output_schema,
    # Additional parameters
)

response = client.assistants.chat("id", chat_request)
# response.generated is a dict corresponding to the JSON schema
```

9. **Work with Prebuilt Assistants**
```python
# List prebuilt assistants
prebuilt = client.assistants.get_prebuilt()

# Get specific prebuilt assistant
prebuilt_assistant = client.assistants.get_prebuilt_by_slug("assistant-slug")
```

10. **Get Available Tools**
```python
tools = client.assistants.get_tools()
```

#### Disabled Context Tools

`disabled_context_tools` (list of default datasource tool names opted out, e.g. `["search_kb"]`) is available on assistant create/update requests and on `Assistant` / `AssistantVersion` responses (defaults to `[]`). Omit it on update to leave the current value unchanged; pass `[]` to clear it.

#### Prompt Variables Support

The SDK supports assistant-level prompt variables that the backend already exposes via the `prompt_variables` field.

Create and update an assistant with prompt variables:
```python
from codemie_sdk.models.assistant import AssistantCreateRequest, AssistantUpdateRequest, PromptVariable

# Create
create_req = AssistantCreateRequest(
    name="My Assistant",
    description="Assistant description",
    system_prompt="Instructions. Use {{project_name}} in responses.",
    toolkits=[],
    project="my_project",
    llm_model_type="gpt-4o",
    context=[],
    conversation_starters=[],
    mcp_servers=[],
    assistant_ids=[],
    prompt_variables=[
        PromptVariable(key="project_name", default_value="Delta", description="Current project"),
        PromptVariable(key="region", default_value="eu"),
    ],
)
client.assistants.create(create_req)

# Update
update_req = AssistantUpdateRequest(
    **create_req.model_dump(),
    prompt_variables=[
        PromptVariable(key="project_name", default_value="Delta-Updated"),
        PromptVariable(key="region", default_value="us"),
    ],
)
client.assistants.update("assistant-id", update_req)
```

#### Headroom (token compression)

Headroom compresses user messages and tool outputs before they reach the model. It takes effect on LangGraphAgent runs only. For AIToolsAgent runs the config is stored but has no effect. The backend feature must be enabled.

Set it on an assistant. Leaving `headroom_config` out of an update keeps the stored value:
```python
from codemie_sdk.models.assistant import AssistantCreateRequest
from codemie_sdk.models.headroom import HeadroomConfig

create_req = AssistantCreateRequest(
    name="My Assistant",
    description="Assistant description",
    system_prompt="Instructions.",
    project="my_project",
    llm_model_type="gpt-4o",
    headroom_config=HeadroomConfig(enabled=True, strategy="balanced"),  # lossless | balanced | aggressive
)
client.assistants.create(create_req)

assistant = client.assistants.get("assistant-id")
print(assistant.headroom_config)
```

For a workflow, add a top-level `headroom:` key to `yaml_config`. A per-assistant override inside `assistants[]` is also set in the YAML only. Read the result back with `client.workflows.get(...)`, which exposes `headroom_config` (every field optional).
```yaml
headroom:
  enabled: true
  strategy: aggressive
assistants:
  - id: reviewer
    model: gpt-4.1-mini
    system_prompt: You review pull requests.
```

Message history items (`HistoryItem.headroom`) and `TokensUsage.headroom` carry the savings (`HeadroomSavings`: `tokens_original`, `tokens_compacted`, `tokens_saved`, `mode`, `strategy`, `calls`).

Analytics methods return a 404 when the backend feature is disabled:
```python
from codemie_sdk.models.analytics import AnalyticsQueryParams, PaginatedAnalyticsQueryParams

params = AnalyticsQueryParams(time_period="last_7_days")
summary = client.analytics.get_headroom_summary(params)
timeseries = client.analytics.get_headroom_timeseries(params)
by_strategy = client.analytics.get_headroom_by_strategy(
    PaginatedAnalyticsQueryParams(time_period="last_7_days", page=0, per_page=20)
)
```

#### Assistant Versioning

The SDK provides full assistant versioning capabilities.

1. **List Versions**
```python
# Get all versions of an assistant
versions = client.assistants.list_versions("assistant-id", page=0, per_page=20)
for version in versions:
    print(f"Version {version.version_number}")
```

2. **Get Specific Version**
```python
# Get details of a specific version
version = client.assistants.get_version("assistant-id", version_number=2)
print(version.system_prompt)
```

3. **Compare Versions**
```python
from codemie_sdk.models.assistant import AssistantVersionDiff

# Compare two versions to see what changed
diff = client.assistants.compare_versions("assistant-id", version1=1, version2=3)
print(diff.summary)
```

4. **Rollback to Version**
```python
# Rollback assistant to a previous version
response = client.assistants.rollback_to_version("assistant-id", version_number=2)
print(f"Rolled back to version {response.version_number}")
```

5. **Chat with Specific Version**
```python
from codemie_sdk.models.assistant import AssistantChatRequest

# Chat with a specific version of the assistant
request = AssistantChatRequest(text="Hi", stream=False)
response = client.assistants.chat_with_version("assistant-id", version_number=2, request)
print(response.generated)
```

### Datasource Service

The Datasource service enables managing various types of data sources in CodeMie, including code repositories, Confluence spaces, Jira projects, files, and Google documents.

#### Supported Datasource Types

- `CODE`: Code repository datasources
- `CONFLUENCE`: Confluence knowledge base
- `JIRA`: Jira knowledge base
- `FILE`: File-based knowledge base
- `GOOGLE`: Google documents
- `AZURE_DEVOPS_WIKI`: Azure DevOps Wiki knowledge base (requires Azure DevOps integration)

#### Core Methods

1. **Create Datasource**
```python
from codemie_sdk.models.datasource import (
    CodeDataSourceRequest,
    ConfluenceDataSourceRequest,
    JiraDataSourceRequest,
    GoogleDataSourceRequest,
    AzureDevOpsWikiDataSourceRequest
)

# Create Code Datasource
code_request = CodeDataSourceRequest(
    name="my_repo",  # lowercase letters and underscores only
    project_name="my_project",
    description="My code repository",
    link="https://github.com/user/repo",
    branch="main",
    index_type="code",  # or "summary" or "chunk-summary"
    files_filter="*.py",  # optional
    embeddings_model="model_name",
    summarization_model="gpt-4",  # optional
    docs_generation=False  # optional
)
result = client.datasources.create(code_request)

# Create Confluence Datasource
confluence_request = ConfluenceDataSourceRequest(
    name="confluence_kb",
    project_name="my_project",
    description="Confluence space",
    cql="space = 'MYSPACE'",
    include_restricted_content=False,
    include_archived_content=False,
    include_attachments=True,
    include_comments=True
)
result = client.datasources.create(confluence_request)

# Create Jira Datasource
jira_request = JiraDataSourceRequest(
    name="jira_kb",
    project_name="my_project",
    description="Jira project",
    jql="project = 'MYPROJECT'",
    # Optional, off by default. Changing either on update triggers a full reindex.
    include_attachments=True,
    include_comments=True
)
result = client.datasources.create(jira_request)

# Create Google Doc Datasource
google_request = GoogleDataSourceRequest(
    name="google_doc",
    project_name="my_project",
    description="Google document",
    google_doc="document_url"
)
result = client.datasources.create(google_request)

# Create Azure DevOps Wiki Datasource
# Note: Requires Azure DevOps integration to be configured
ado_wiki_request = AzureDevOpsWikiDataSourceRequest(
    name="ado_wiki",
    project_name="my_project",
    description="Azure DevOps Wiki",
    setting_id="azure-devops-integration-id",  # Integration ID with ADO credentials
    wiki_query="*",  # Path filter (see wiki_query format below)
    wiki_name="MyProject.wiki"  # Optional: specific wiki name (leave empty for all wikis)
)
result = client.datasources.create(ado_wiki_request)

# Important: wiki_query Path Format
# The page path should NOT include "/Overview/Wiki" and must start from the page level.
#
# Example: If your Azure DevOps breadcrumbs show:
#   "ProjectName/WikiName/Overview/Wiki/Page1/Page2"
#
# Then use: "/Page1/*" as the path
#
# Build the path using breadcrumb values, NOT the page URL.
#
# Common patterns:
#   - "*" - Index all pages in the wiki
#   - "/Engineering/*" - Index all pages under /Engineering folder
#   - "/Engineering/Architecture" - Index only the Architecture page
```

2. **Update Datasource**
```python
from codemie_sdk.models.datasource import UpdateCodeDataSourceRequest, UpdateAzureDevOpsWikiDataSourceRequest

# Update Code Datasource
update_request = UpdateCodeDataSourceRequest(
    name="my_repo",
    project_name="my_project",
    description="Updated description",
    branch="develop",
    full_reindex=True,  # optional reindex parameters
    skip_reindex=False,
    resume_indexing=False
)
result = client.datasources.update("datasource_id", update_request)

# Update Azure DevOps Wiki Datasource
ado_update_request = UpdateAzureDevOpsWikiDataSourceRequest(
    name="ado_wiki",
    project_name="my_project",
    description="Updated description",
    wiki_query="/Engineering/*",  # Update path filter (see wiki_query format above)
    wiki_name="MyProject.wiki",
    full_reindex=True  # Trigger full reindex
)
result = client.datasources.update("datasource_id", ado_update_request)
```

**Reindex Options for Azure DevOps Wiki:**
Azure DevOps Wiki datasources support the following reindex options:
- `full_reindex=True` - Completely reindex all pages (clears existing data and reindexes)
- `skip_reindex=True` - Update metadata without reindexing content

Note: Azure DevOps Wiki does not support `incremental_reindex` or `resume_indexing` options.

3. **List Datasources**
```python
# List all datasources with filtering and pagination
datasources = client.datasources.list(
    page=0,
    per_page=10,
    sort_key="update_date",  # or "date"
    sort_order="desc",  # or "asc"
    datasource_types=["CODE", "CONFLUENCE", "AZURE_DEVOPS_WIKI"],  # optional filter by type
    projects=["project1", "project2"],  # optional filter by projects
    owner="John Doe",  # optional filter by owner
    status="COMPLETED"  # optional filter by status
)
```

4. **Get Datasource Details**
```python
# Get single datasource by ID
datasource = client.datasources.get("datasource_id")

# Access Azure DevOps Wiki specific fields
if datasource.type == "knowledge_base_azure_devops_wiki":
    wiki_info = datasource.azure_devops_wiki
    if wiki_info:
        print(f"Wiki Query: {wiki_info.wiki_query}")
        print(f"Wiki Name: {wiki_info.wiki_name}")
```

5. **Delete Datasource**
```python
# Delete datasource by ID
result = client.datasources.delete("datasource_id")
```

#### Datasource Status

Datasources can have the following statuses:
- `COMPLETED`: Indexing completed successfully
- `FAILED`: Indexing failed
- `FETCHING`: Fetching data from source
- `IN_PROGRESS`: Processing/indexing in progress

#### Datasource Limitations

- **This SDK cannot rename or move a datasource.** An update addresses a datasource by its project and name
  (provider datasources by their id), so the SDK has no way to change either; the platform supports a project
  move, but the SDK does not expose it yet. A different name addresses a different datasource, or is not found.
  The search index and any assistant that uses the datasource refer to it by that name, so they would stop
  matching after a rename. To "rename", create a new datasource, point your assistants at it, then delete the
  old one.
- **File datasources are not supported by the Infrastructure-as-Code tooling** built on this SDK. Creating
  one needs the file contents uploaded together with the request, which a declarative document cannot carry.
  Use `create_file_datasource(...)` with the files directly instead.
- **Some updates overwrite what they omit.** An SVN update is written in full by the platform, so
  `UpdateSvnDataSourceRequest` requires the visibility flag (`shared_with_project`), `prompt`, `files_filter`
  and `docs_generation`; pass the current values (`None` clears a nullable one). A SharePoint update with
  `full_reindex=True` on an OAuth datasource (`oauth_codemie` / `oauth_custom`) needs `access_token`.
- **Changing a knowledge base's embedding model needs a full reindex.** The update requests take
  `embedding_model`: omitted or empty keeps the stored model, and a different one needs `full_reindex=True`
  (for Jira, Xray and both Azure DevOps types, without `incremental_reindex`); otherwise the platform answers 422.
- **SVN datasources are not found by `list(datasource_types=[DataSourceType.SVN])`.** `DataSourceType.SVN` only
  selects the request route. The platform stores an SVN datasource with the index type you picked (`code`,
  `summary` or `chunk-summary`) and `vcs_type="svn"`, so filtering by `SVN` returns an empty list. Filter by the
  code index types and use `datasource.svn`, which is set only for SVN datasources, to tell them apart.

#### Best Practices for Datasources

1. **Naming Convention**:
   - Use lowercase letters and underscores for datasource names
   - Keep names descriptive but concise

2. **Performance Optimization**:
   - Use appropriate filters when listing datasources
   - Consider pagination for large result sets
   - Choose appropriate reindex options based on your needs

3. **Error Handling**:
   - Always check datasource status after creation/update
   - Handle potential failures gracefully
   - Monitor processing information for issues

4. **Security**:
   - Be careful with sensitive data in filters and queries
   - Use proper access controls when sharing datasources
   - Regularly review and clean up unused datasources

### Integration Service

The Integration service manages both user and project-level integrations in CodeMie, allowing you to configure and manage various integration settings.

#### Integration Types

- `USER`: User-level integrations
- `PROJECT`: Project-level integrations

#### Core Methods

1. **List Integrations**
```python
from codemie_sdk.models.integration import IntegrationType

# List user integrations with pagination
user_integrations = client.integrations.list(
    setting_type=IntegrationType.USER,
    page=0,
    per_page=10,
    filters={"some_filter": "value"}  # optional
)

# List project integrations
project_integrations = client.integrations.list(
    setting_type=IntegrationType.PROJECT,
    per_page=100
)
```

2. **Get Integration**
```python
# Get integration by ID
integration = client.integrations.get(
    integration_id="integration_id",
    setting_type=IntegrationType.USER
)

# Get integration by alias
integration = client.integrations.get_by_alias(
    alias="integration_alias",
    setting_type=IntegrationType.PROJECT
)
```

3. **Create Integration**
```python
from codemie_sdk.models.integration import Integration

# Create new integration
new_integration = Integration(
    setting_type=IntegrationType.USER,
    alias="my_integration",
    # Add other required fields based on integration type
)
result = client.integrations.create(new_integration)
```

4. **Update Integration**
```python
# Update existing integration
updated_integration = Integration(
    setting_type=IntegrationType.USER,
    alias="updated_alias",
    # Add other fields to update
)
result = client.integrations.update("integration_id", updated_integration)
```

5. **Delete Integration**
```python
# Delete integration
result = client.integrations.delete(
    setting_id="integration_id",
    setting_type=IntegrationType.USER
)
```

#### Credential Key Enums

Credential keys such as `mailbox` are plain strings, so a typo is only caught when the platform rejects it. The SDK has enums with the correct keys and values, so your editor can autocomplete them.

- `<Type>Keys` lists the credential keys of an integration type, for example `ExchangeKeys`.
- `<Type><KeyName>Options` lists the allowed values of a select field, for example `ExchangeAuthTypeOptions`.

```python
from codemie_sdk import CredentialValues, ExchangeAuthTypeOptions, ExchangeKeys

values = [
    CredentialValues(key=ExchangeKeys.AUTH_TYPE, value=ExchangeAuthTypeOptions.NTLM),
    CredentialValues(key=ExchangeKeys.MAILBOX, value="user@example.com"),
]
```

The enums are optional. Enum members work like normal strings, and plain strings are still accepted. The SDK does not reject keys it does not know.

**Key enums** are available for Jira, Confluence, Git, Kubernetes, AWS, GCP, Keycloak, Azure, Elastic, OpenAPI, Email, AzureDevOps, Sonar, SQL, Telegram, ZephyrScale, ServiceNow, ReportPortal, Xray, SharePoint, XWiki, MSExchange, Scheduler, Webhook, Plugin, FileSystem, DIAL, A2A, LiteLLM and MSTeams. For other integration types, use plain strings.

**Option enums** are available for the select fields of A2A, Confluence, Email, Git, Jira, MSExchange, Scheduler, SQL and Webhook.

To look enums up in code, use `KEY_ENUMS` (integration type to key enum) and `OPTION_ENUMS` (`(integration type, key name)` to option enum).

#### Secret Keys and Resource References

`is_secret_key(integration_type, key)` tells whether a credential key holds a secret, so a tool can decide whether a value is safe to write in a file. Enum members and plain strings give the same answer. A key the SDK does not know for that type is treated as secret.

```python
from codemie_sdk import CredentialTypes, WebhookKeys, is_secret_key

is_secret_key(CredentialTypes.WEBHOOK, WebhookKeys.GITLAB_WEBHOOK_TOKEN)  # True
is_secret_key(CredentialTypes.WEBHOOK, "not_a_known_key")  # True
```

`SECRET_KEYS` is the single list of secret key names. `RESOURCE_KEYS` maps an integration type to the keys that hold the id of another resource: `resource_id` for Webhook and Scheduler, `assistant_ids` for MSTeams.

The SDK does not resolve these keys: `value` must hold the platform id of the assistant, workflow or datasource before you call `create`, `update` or `test`.

#### Best Practices for Integrations

1. **Error Handling**:
   - Handle `NotFoundError` when getting integrations by ID or alias
   - Validate integration settings before creation/update
   - Use appropriate setting type (USER/PROJECT) based on context

2. **Performance**:
   - Use pagination for listing integrations
   - Cache frequently accessed integrations when appropriate
   - Use filters to reduce result set size

3. **Security**:
   - Keep integration credentials secure
   - Regularly review and update integration settings
   - Use project-level integrations for team-wide settings
   - Use user-level integrations for personal settings

### Project Service

Manage projects and their members through `client.projects`.

```python
created = client.projects.create_project(name="my-project", description="Demo")
page = client.projects.list_projects(page=0, per_page=20, search="my")
detail = client.projects.get_project_detail("my-project")
client.projects.update_project("my-project", description="New text")
client.projects.delete_project("my-project")

# Members
client.projects.assign_user_to_project("my-project", user_id, is_project_admin=False)
client.projects.update_user_project_assignment("my-project", user_id, is_project_admin=True)
client.projects.remove_user_from_project("my-project", user_id)
client.projects.transfer_ownership("my-project", user_id)

# Bulk and CSV
client.projects.bulk_assign_users_to_project("my-project", users)
client.projects.bulk_remove_users_from_project("my-project", [user_id])
client.projects.validate_users_from_csv("my-project", csv_bytes)
client.projects.import_users_from_csv("my-project", csv_bytes)

# Existence check
if client.projects.project_exists("my-project"):
    ...
```

`project_exists` returns `False` when the project is not found or not visible to the caller (HTTP 404); other HTTP errors are re-raised. Any 404 on that path counts, including one caused by a wrong base URL, a proxy or an older backend, so a misconfigured `api_domain` reports every project as missing. It reads the full project detail. The SDK sets no default request timeout. A failed bulk call may be partly applied, so re-read the members before retrying a remove. See the [parity guide](../../docs/PARITY.md) for differences from the Node.js SDK.

### Workflow Service

The Workflow service enables you to create, manage, and execute workflows in CodeMie. Workflows allow you to automate complex processes and integrate various CodeMie services.

#### Core Methods

1. **Create Workflow**
```python
from codemie_sdk.models.workflow import WorkflowCreateRequest, WorkflowMode

# Create new workflow
workflow_request = WorkflowCreateRequest(
    name="My Workflow",
    description="Workflow description",
    project="project-id",
    yaml_config="your-yaml-configuration",
    mode=WorkflowMode.SEQUENTIAL,  # Optional, defaults to SEQUENTIAL; the value is "Sequential"
    shared=False,       # Optional, defaults to False
    icon_url="https://example.com/icon.png",  # Optional
    categories=["category-id"]  # Optional, up to 3 category IDs
)
result = client.workflows.create_workflow(workflow_request)
```

2. **Update Workflow**
```python
from codemie_sdk.models.workflow import WorkflowMode, WorkflowUpdateRequest

# Update existing workflow. project, name, description and yaml_config are required.
update_request = WorkflowUpdateRequest(
    project="project-id",
    name="Updated Workflow",
    description="Updated description",
    yaml_config="updated-yaml-config",
    mode=WorkflowMode.AUTONOMOUS,  # Optional
    shared=True                    # Optional
)
result = client.workflows.update("workflow-id", update_request)
```

3. **List Workflows**
```python
# List workflows with pagination and filtering
workflows = client.workflows.list(
    page=0,
    per_page=10,
    projects=["project1", "project2"]  # Optional project filter
)
```

4. **Get Workflow Details**
```python
# Get workflow by ID
workflow = client.workflows.get("workflow-id")

# Get prebuilt workflows
prebuilt_workflows = client.workflows.get_prebuilt()
```

5. **Delete Workflow**
```python
result = client.workflows.delete("workflow-id")
```

**Contract keys in `yaml_config`**

`input_schema`, `save_validation`, `runtime_validation` and `require_input_contracts` are YAML keys inside the `yaml_config` string. They are not fields of `WorkflowCreateRequest`, `WorkflowUpdateRequest` or `Workflow`. The SDK sends `yaml_config` unchanged, so the keys round-trip through `create_workflow`, `update` and `get`: what you save is what `workflow.yaml_config` returns.

- Per state: `input_schema` (a JSON Schema string), `save_validation` and `runtime_validation` (`"warn"` or `"strict"`).
- Top level: `save_validation`, `runtime_validation` and `require_input_contracts` (a boolean).

```yaml
require_input_contracts: true
save_validation: strict
states:
  - id: review
    assistant_id: reviewer
    task: Review {{ user_input }}
    input_schema: '{"type": "object", "properties": {"pr": {"type": "string"}}}'
    runtime_validation: warn
    next:
      state_id: end
```

The [workflow builder](#workflow-builder) writes these keys for you: `with_save_validation`, `with_runtime_validation` and `with_require_input_contracts` set the top-level keys, and `add_state` takes `input_schema`, `save_validation` and `runtime_validation` for one state.

Callers that use none of these keys and do not pass `typed_errors` see no change. No `error_format` is sent, and the result still behaves like the dict these calls returned before.

**Typed save result**

`create_workflow` and `update` return a `WorkflowSaveResult`. It is a `dict` of the saved workflow, as these calls returned before, so `result["id"]`, `json.dumps(result)`, `isinstance(result, dict)`, `==`, `copy`, `|`, `setdefault` and `update` work. `result.data` returns the saved workflow as a plain dict. These are attributes:

- `message`: the backend's message.
- `warnings`: a list of `ContractIssue`. Save warnings have `outcome` `"WARNING"` or `"UNVERIFIED"`; `"ERROR"` appears only on the exception below. The values are the `OUTCOME_*` constants.
- `warnings_truncated`: the number of warnings the backend omitted to stay under its cap; 0 when none.
- `coverage`: a `ContractCoverage` with `validated_states`, `total_states`, `uncovered_state_ids`, `analysed` and `cap_reached`. When `cap_reached` is true the validator hit its limit, so coverage is partial.

**Typed contract errors**

```python
from codemie_sdk.models.workflow_validation import ContractValidationError

# Opt in to a typed error. Without typed_errors the behaviour is unchanged.
try:
    result = client.workflows.create_workflow(workflow_request, typed_errors=True)
except ContractValidationError as exc:
    for issue in exc.errors:
        print(issue.state_id, issue.config_path, issue.config_line, issue.message)
    print(exc.warnings, exc.coverage, exc.warnings_truncated)
```

`create_workflow` and `update` take `typed_errors=True`. A contract rejection (HTTP 400) then raises `ContractValidationError` with `errors`, `warnings`, `coverage` and `warnings_truncated`; the original `requests.HTTPError` is `__cause__`. Any other failure is re-raised unchanged. Each entry is a `ContractIssue`. All fields are optional:

| Field | Meaning |
|-------|---------|
| `id` | Issue identifier |
| `state_id` | State the issue belongs to |
| `path` | Path of the offending value |
| `config_path` | Path of the issue in the YAML config |
| `config_line` | Line in the YAML config |
| `config_section` | Section of the YAML config |
| `outcome` | `"ERROR"`, `"WARNING"` or `"UNVERIFIED"` |
| `meta.label` | Display label |
| `meta.strict_source` | Where strict mode came from: `"workflow"` or `"state"` |
| `message` | Text for the author |
| `details` | Extra detail, any shape |
| `kind` | Issue kind, such as `"contract_validation"` |

Integration warnings keep their own fields on the issue: `assistant_ref`, `tool_name`, `credential_type`, `step_id` and `integration_alias`.

**Dry-run**

Both dry-run methods validate without saving and raise `ContractValidationError` on a contract failure. Each returns a `WorkflowDryRunResult` (`message`, `warnings`, `coverage`, `warnings_truncated`). It has no saved workflow and is always truthy.

```python
# Validate a configuration that is not saved yet.
result = client.workflows.dry_run_workflow(
    yaml_config="your-yaml-configuration",
    project="project-id",
)
print(result.warnings, result.coverage)

# Validate an update of a saved workflow. The request is the one update takes.
result = client.workflows.dry_run_saved_workflow("workflow-id", update_request)
print(result.warnings, result.coverage)
```

Issue text comes from the workflow author. Escape it before you render it as HTML. A 404 from a dry-run may mean the backend is older and has no validate endpoint.

**Runtime findings**

`WorkflowExecution` carries `findings`, `findings_total` and `dropped_count`; `findings_by_state()` groups them by `state_id`; findings without a `state_id` are skipped. Each finding is a `WorkflowFinding`. All fields are optional: `id`, `execution_state_id`, `state_id`, `iteration_key`, `check`, `field`, `expected`, `actual`, `mode`, `message`, `provenance` and `date`. `check` and `mode` are open strings. Findings depend on an unmerged backend branch, so until it ships they are empty.

#### Workflow Execution

The SDK provides comprehensive workflow execution management through the WorkflowExecutionService:

1. **Run Workflow (with MCP header propagation)**
```python
# Enable propagation in payload and pass X-* headers to forward to MCP servers
execution = client.workflows.run(
    "workflow-id",
    user_input="optional input",
    propagate_headers=True,
    headers={
        "X-Request-ID": "req-abc-123",
        "X-Source-App": "analytics-ui",
    },
)

# Get execution service for advanced operations
execution_service = client.workflows.executions("workflow-id")
```

2. **Manage Executions**
```python
# List workflow executions
executions = execution_service.list(
    page=0,
    per_page=10
)

# Get execution details
execution = execution_service.get("execution-id")

# Abort running execution
result = execution_service.abort("execution-id")

# Resume interrupted execution with header propagation (query param + headers)
result = execution_service.resume(
    "execution-id",
    propagate_headers=True,
    headers={
        "X-Correlation-ID": "corr-456",
    },
)

# Delete all executions
result = execution_service.delete_all()
```

3. **Work with Execution States**
```python
# Get execution states
states = execution_service.states(execution_id).list()

# Get state output
state_output = execution_service.states(execution_id).get_output(state_id)

# Example of monitoring workflow with state verification
from codemie_sdk.models.workflow import ExecutionStatus


def verify_workflow_execution(execution_service, execution_id):
    execution = execution_service.get(execution_id)
    
    if execution.status == ExecutionStatus.SUCCEEDED:
        # Get and verify states
        states = execution_service.states(execution_id).list()
        
        # States are ordered by completion date
        if len(states) >= 2:
            first_state = states[0]
            second_state = states[1]
            assert first_state.completed_at < second_state.completed_at
            
            # Get state outputs
            for state in states:
                output = execution_service.states(execution_id).get_output(state.id)
                print(f"State {state.id} output: {output.output}")
    
    elif execution.status == ExecutionStatus.FAILED:
        print(f"Workflow failed: {execution_id}")
```

**Execution statuses**

`ExecutionStatus` holds the status of an execution. `SUCCEEDED`, `FAILED` and `ABORTED` are final. These statuses mean that the execution is not finished:

- `RECOVERING`: the pod that ran the execution was lost and another pod is about to continue it from its last checkpoint. Keep polling. This status and `NEEDS_TRIAGE` come from workflow recovery, which the platform turns on with its `workflowRecovery` feature.
- `AUTHENTICATION_REQUIRED`: a step needs the user to sign in, for example to an MCP server. A recovered execution stops here too when a step needs the user's sign-in token, because that token does not survive the loss of the pod. The user signs in and continues the execution with `resume`.
- `NEEDS_TRIAGE`: the platform could not recover the execution. It waits for a person to decide what to do.

A step that ran when the pod was lost keeps its state with status `ABORTED`, and the step runs again as a new state.

#### Workflow Configuration

Workflows support various configuration options:

1. **Modes** (`WorkflowMode`):
- `WorkflowMode.SEQUENTIAL` (value `"Sequential"`): states run one after another, following each state's `next`
- `WorkflowMode.AUTONOMOUS` (value `"Autonomous"`): the platform's older mode, deprecated on the backend

2. **YAML Configuration**:

The `yaml_config` you pass to `WorkflowCreateRequest` describes the workflow's assistants and
states. This one has a single assistant that reviews a pull request:
```yaml
assistants:
  - id: reviewer
    model: gpt-4.1-mini
    system_prompt: You review pull requests and list the problems you find.

states:
  - id: review
    assistant_id: reviewer
    task: Review the pull request described in {{ user_input }}
    next:
      state_id: end
```
Prefer Python over YAML? [Workflow Builder](#workflow-builder) produces this same config, and
[Workflow Node Types](#workflow-node-types) shows how to add tools, custom and transform nodes,
and sub-workflows.

#### Workflow Builder

Writing a workflow by hand means writing YAML and finding out it's wrong only when the backend
rejects it. `WorkflowBuilder` lets you build the same workflow in plain Python instead, with
autocomplete and local validation for the fields the builder itself checks (not a full mirror of
the backend's schema — the backend remains the final check). Every method call gives you back a
new builder, so it's safe to branch off and customize each copy differently without stepping on
the others.

1. **Build a workflow**
```python
from codemie_sdk.builders.workflow import WorkflowBuilder
from codemie_sdk.builders.workflow.definition import WorkflowNextState
from codemie_sdk.models.workflow import WorkflowMode

builder = (
    WorkflowBuilder("release-notes")
    .with_description("Generate release notes from merged PRs")
    .with_mode(WorkflowMode.SEQUENTIAL)
    .add_assistant("parser", system_prompt="Extract structured PR data.")
    .add_assistant("writer", assistant_id="a1b2c3d4-...")  # an existing assistant, by id
    .add_state("parse", "parser", "Extract merged PRs from {{ user_input }}", WorkflowNextState(state_id="draft"))
    .add_state("draft", "writer", "Write the release notes", WorkflowNextState())
)

definition = builder.render()
yaml_config = definition.to_yaml_config()
```

2. **Reference an assistant by name instead of id**
```python
builder_with_ref = builder.add_assistant_ref("reviewer", assistant_name="Release Notes Reviewer")

# Works once you tell it how to look the name up:
builder_with_ref.render().to_yaml_config(resolve_assistant_name=lambda name: my_lookup(name))

# Skip the resolver and it just tells you which name it couldn't find, instead of guessing.
builder_with_ref.render().to_yaml_config()  # raises: unresolved assistant reference: 'Release Notes Reviewer'
```

3. **Branches, loops, retries, and human checkpoints**
```python
from codemie_sdk.builders.workflow.definition import (
    WorkflowRetryPolicy,
    WorkflowStateCondition,
    WorkflowStateSwitch,
    WorkflowStateSwitchCondition,
)

# Every add_state() call returns a new builder — keep reassigning it, or the
# call is a no-op and chaining further calls on the old builder re-adds the
# same id and raises "duplicate state id".

# if / else
builder = builder.add_state("check_count", "writer", "Assemble the notes", WorkflowNextState(
    condition=WorkflowStateCondition(expression="count > 0", then="publish", otherwise="end")
))

# switch / case
builder = builder.add_state("route", "writer", "Route by language", WorkflowNextState(
    switch=WorkflowStateSwitch(
        cases=[
            WorkflowStateSwitchCondition(condition="language == 'Java'", state_id="java_path"),
            WorkflowStateSwitchCondition(condition="language == 'Python'", state_id="python_path"),
        ],
        default="end",
    )
))

# loop over an array, collect the results
builder = builder.add_state("summarize", "writer", "Write a line for {{ iter_item }}",
                             WorkflowNextState(state_id="route", iter_key="prs", output_key="lines"))

# retry on failure
builder = builder.add_state("retry_demo", "writer", "Write the release notes", WorkflowNextState(),
                             retry_policy=WorkflowRetryPolicy(initial_interval=1.0, backoff_factor=2.0,
                                                                max_interval=10.0, max_attempts=3))

# pause here for a human to review before continuing
builder = builder.add_state("human_review", "writer", "Assemble the notes", WorkflowNextState(), interrupt_before=True)

builder = builder.with_mode(WorkflowMode.AUTONOMOUS)
```

4. **Publish it**
```python
# Create a new workflow
result = builder.publish(client, project="my-project")

# Or update one that already exists
result = builder.publish(client, project="my-project", workflow_id="workflow-id")
```
This is just a shortcut for rendering the YAML and calling `client.workflows.create_workflow`/
`.update` yourself, so nothing about using those directly changes.

5. **Using `WorkflowBuilder` with `WorkflowCreateRequest`**

If you'd rather build the request yourself instead of publishing right away:
```python
from codemie_sdk.models.workflow import WorkflowCreateRequest

definition = builder.render()
request = WorkflowCreateRequest(
    project="my-project",
    name=definition.name,
    description=definition.description,
    yaml_config=definition.to_yaml_config(),
    mode=definition.mode,
    shared=definition.shared,
    icon_url=definition.icon_url,
)
```

6. **Engine settings**

Workflow-wide settings are optional; an unset setting means the platform default applies.
```python
from codemie_sdk.builders.workflow import WorkflowEngineRetryPolicy, WorkflowPoolConfig

builder = (
    builder.with_max_concurrency(20)
    .with_retry_policy(WorkflowEngineRetryPolicy(max_attempts=3, backoff_factor=2.0))
    .with_pool_config(WorkflowPoolConfig(enabled=True, min_size=2, max_size=10))
)
```

Contract validation settings are written to the YAML as top-level keys: `with_save_validation("warn" | "strict")`, `with_runtime_validation("warn" | "strict")` and `with_require_input_contracts(True)`. A state takes `input_schema`, `save_validation` and `runtime_validation` as keyword arguments of `add_state`. See [Contract keys in `yaml_config`](#workflow-service).

| Setter | Bounds |
|---|---|
| `with_max_concurrency(n)` | 1-100 (the backend runtime clamps it, 5 by default) |
| `with_recursion_limit(n)` | 1-5000 |
| `with_verbose(flag)` | bool |
| `with_type(name)` | free string |
| `with_max_nesting_level(n)` | >= 1 |
| `with_pool_config(WorkflowPoolConfig)` | `min_size` 1-20, `max_size` 1-50, `refill_interval_seconds` >= 5; unset sizes default to 2 and 5 and `min_size` must not exceed `max_size`; the platform also caps pool size per deployment (5 by default) |
| `with_retry_policy(WorkflowEngineRetryPolicy)` | `initial_interval`/`max_interval` in seconds, 0-3600000, `backoff_factor` 1-10, `max_attempts` 1-100 |
| `with_summarization_node(flag)` | bool |
| `with_summarization_limits(messages=, tokens=)` | > 0 |
| `with_max_iteration_key_output_limit(n)` | > 0 |

`WorkflowNextState(override_task=True)` sets `override_task` on a transition. `keep_history` is
intentionally unsupported: it is deprecated, so use `include_in_llm_history`.

#### Workflow Node Types

Every state in a workflow runs one thing: an assistant, a tool, a custom node (such as
transform), or another workflow. The examples below are independent — each builds its own small
workflow.

**Assistant node**

1. **Give it a tool**

Tool names are the ones returned by `client.assistants.get_tools()`.
```python
from codemie_sdk.builders.workflow import (
    WorkflowAssistantTool,
    WorkflowBuilder,
    WorkflowMCPServer,
    WorkflowNextState,
)

builder = (
    WorkflowBuilder("code-helper")
    .add_assistant(
        "helper",
        system_prompt="You answer questions about the project files.",
        tools=[WorkflowAssistantTool(name="_list_directory")],
    )
    .add_state("ask", "helper", "List what is in the project", WorkflowNextState())
)
```

2. **Give it an external tool**

Tools that talk to an outside system need an integration (see [Integration Service](#integration-service)).
Point to it by alias:
```python
builder = (
    WorkflowBuilder("file-reader")
    .add_assistant(
        "reader",
        system_prompt="You read files from the project.",
        tools=[WorkflowAssistantTool(name="_read_file", integration_alias="my-plugin-integration")],
    )
    .add_state("read", "reader", "Read the README", WorkflowNextState())
)
```

3. **Give it an MCP server**
```python
builder = (
    WorkflowBuilder("file-helper")
    .add_assistant(
        "files",
        system_prompt="You manage files in the project folder.",
        mcp_servers=[
            WorkflowMCPServer(
                name="filesystem",
                config={"command": "mcp-server-filesystem", "args": ["/home/codemie"]},
            ),
            # or reuse a server from the MCP catalog
            WorkflowMCPServer(name="github", mcp_config_id="your-catalog-config-id"),
        ],
    )
    .add_state("tidy", "files", "Tidy up the project folder", WorkflowNextState())
)
```

**Tool, custom, transform and sub-workflow nodes**

Tools and custom nodes are declared once and then used by id, the same way an assistant is
registered before a state runs it. Naming follows the workflow YAML, so `tool_id` and
`custom_node_id` in a state point at the `id` you declared.

4. **Tool node** — runs a single tool directly, no LLM in between
```python
builder = (
    WorkflowBuilder("find-sources")
    .add_tool(
        "find_sources",
        "_search_files_by_regex",
        integration_alias="my-plugin-integration",
    )
    .add_tool_state(
        "search",
        "find_sources",
        WorkflowNextState(state_id="end"),
        tool_args={"path": "src", "regex": "[.]py$"},
    )
)
```
A tool that is served by an MCP server takes `mcp_server`:
```python
builder = WorkflowBuilder("run-commands").add_tool(
    "run_command",
    "run_command",
    mcp_server=WorkflowMCPServer(
        name="CLI MCP Server",
        description="Runs shell commands",
        mcp_connect_url="http://codemie-mcp-connect:3000",
        config={"command": "uvx", "args": ["cli-mcp-server"]},
    ),
)
```

5. **Custom node** — a ready-made processing step from the platform. The first argument is your
name for it, the second is the kind of node
```python
builder = (
    WorkflowBuilder("review-summary")
    .add_custom_node(
        "summary",
        "state_processor_node",
        model="gpt-4.1-mini",
        config={
            "state_id": "review",
            "output_template": "{% for item in items %}- {{ item.file_path }}: {{ item.conclusion }}\n{% endfor %}",
        },
    )
    .add_custom_node_state(
        "summarize",
        "summary",
        WorkflowNextState(state_id="end"),
        task="Summarize the review results",
    )
)
```

6. **Transform node** — reshapes data without an LLM. It's a custom node, so you run it with
`add_custom_node_state`
```python
builder = (
    WorkflowBuilder("shape-pr")
    .add_transform_node(
        "shape_pr",
        mappings=[
            {"output_field": "title", "type": "extract", "source_path": "pull_request.title"},
            {
                "output_field": "summary",
                "type": "template",
                "template": "PR #{{ number }} by @{{ pull_request.user.login }}",
            },
            {
                "output_field": "actionable",
                "type": "condition",
                "condition": "action in ['opened', 'reopened']",
                "then_value": True,
                "else_value": False,
            },
        ],
        on_error="fail",
    )
    .add_custom_node_state(
        "shape_event",
        "shape_pr",
        WorkflowNextState(state_id="end", output_key="pr"),
        task="Shape the PR event",
    )
)
```
`WorkflowEndState(output_key="pr")` is shorthand for `WorkflowNextState(state_id="end", output_key="pr")`
and accepts the same settings. Condition and switch targets still take the plain `"end"` id.
Other mapping types are `constant`, `script` and `array_map`. `on_error` can be `fail`, `skip`,
`default` (use together with `default_output`) or `partial`.

7. **Sub-workflow node** — runs another workflow and waits for it
```python
builder = WorkflowBuilder("review-pipeline").add_sub_workflow_state(
    "run_review",
    "your-workflow-id",
    WorkflowNextState(state_id="end"),
)
```
The sub-workflow gets the previous state's output as its input, and its last output becomes this
state's output. The `subWorkflow` feature has to be enabled on your CodeMie instance, and
workflows can only be nested up to a limit.

All of these chain on the same builder, so one workflow can mix assistants, tools, custom
nodes and sub-workflows.

#### Best Practices

1. **Workflow Design**:
- Keep workflows modular and focused
- Use clear, descriptive names for workflows and tasks
- Document workflow purpose and requirements
- Test workflows thoroughly before deployment

2. **Execution Management**:
- Monitor long-running workflows
- Implement proper error handling
- Use pagination for listing executions
- Clean up completed executions regularly

3. **Performance Optimization**:
- Choose appropriate workflow mode (SEQUENTIAL/PARALLEL)
- Manage resource usage in parallel workflows
- Consider task dependencies and ordering
- Use efficient task configurations

4. **Security**:
- Control workflow sharing carefully
- Validate user inputs
- Manage sensitive data appropriately
- Regular audit of workflow access

5. **Maintenance**:
- Regular review of workflow configurations
- Update workflows when dependencies change
- Monitor workflow performance
- Archive or remove unused workflows

#### Error Handling

Implement proper error handling for workflow operations:

```python
try:
    workflow = client.workflows.get("workflow-id")
except ApiError as e:
    if e.status_code == 404:
        print("Workflow not found")
    else:
        print(f"API error: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

#### Workflow Status Monitoring

Monitor workflow execution status:

```python
import time

from codemie_sdk.models.workflow import ExecutionStatus


def monitor_execution(execution_service, execution_id):
    while True:
        execution = execution_service.get(execution_id)
        status = execution.status
        
        if status == ExecutionStatus.SUCCEEDED:
            print("Workflow completed successfully")
            break
        elif status == ExecutionStatus.FAILED:
            print(f"Workflow failed: {execution_id}")
            break
        elif status == ExecutionStatus.ABORTED:
            print("Workflow was aborted")
            break
            
        time.sleep(5)  # Poll every 5 seconds
```

### Conversation Service

The Conversation service provides access to manage user conversations within CodeMie Assistants.

#### Core Methods

1. **Get All Conversations**
```python
# List all conversations for current user
conversations = client.conversations.list()
```

2. **Get Specific Conversation**
```python
# Get Conversation by it's ID
client.conversations.get_conversation("conversation-id")
```

3. **Get Conversation by Assistant ID**
```python
# Get Conversation where Assistant ID is present
client.conversations.list_by_assistant_id("assistant-id")
```

4. **Delete Conversation**
```python
# Delete specific conversation
client.conversations.delete("conversation-id")
```


### File Service

The File service enables file upload and download operations in CodeMie.

#### Core Methods

1. **Bulk Upload Files**
```python
from pathlib import Path

# Upload multiple files
files = [
    Path("/path/to/file1.pdf"),
    Path("/path/to/file2.txt"),
    Path("/path/to/file3.docx")
]

response = client.files.bulk_upload(files)

# Access uploaded file information
for file_info in response.files:
    print(f"Uploaded: {file_info.name}, ID: {file_info.id}")
```

2. **Get File**
```python
# Download file by ID
file_content = client.files.get_file("file-id")

# Save to disk
with open("downloaded_file.pdf", "wb") as f:
    f.write(file_content)
```

### User Service

The User service provides access to user profile and preferences.

#### Core Methods

1. **Get Current User Profile**
```python
# Get current user information
user = client.users.about_me()
print(f"User: {user.name}, Email: {user.email}")
```

2. **Get User Data and Preferences**
```python
# Get user data and preferences
user_data = client.users.get_data()
```

### Task Service

The Task service enables monitoring of background tasks.

#### Core Methods

1. **Get Background Task**
```python
# Get background task status by ID
task = client.tasks.get("task-id")
print(f"Task Status: {task.status}")
print(f"Progress: {task.progress}")
```

### Export Service

The Export service returns the raw export document (a dict) for an assistant, workflow, datasource, integration, skill or category. It raises `requests.HTTPError` on 404/403.

```python
doc = client.export.export("assistant", "assistant-id")
```

### Webhook Service

The Webhook service provides access to trigger available webhooks in CodeMie.

#### Core Methods

1. **Trigger Webhook**
```python
# Trigger assistant/workflow/datasource by its ID
# Data - body of the post method
response = client.webhook.trigger("resource_id", {"key": "value"})
```

2. **Trigger a webhook with a signed delivery**

Pass `raw_body` to send the exact bytes that were signed (a `str` is encoded as UTF-8), and put the signature in `extra_headers`. `raw_body` cannot be combined with `data`.
```python
import hashlib
import hmac

secret = "your-webhook-secret"
body = b'{"action": "opened"}'
signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

response = client.webhook.trigger(
    "resource_id",
    raw_body=body,
    extra_headers={
        "X-Hub-Signature-256": signature,
        "X-GitHub-Event": "pull_request",
    },
)
```

### Vendor Services

The Vendor Services enable integration with cloud providers to access and manage their native AI assistants, workflows, knowledge bases, and guardrails. Currently, only AWS is supported.

#### Vendor Assistant Service

Manage cloud vendor assistants (AWS Bedrock Agents).

**Core Methods:**

1. **Get Assistant Settings**
```python
from codemie_sdk.models.vendor_assistant import VendorType

# Get AWS assistant settings with pagination
settings = client.vendor_assistants.get_assistant_settings(
    vendor=VendorType.AWS,
    page=0,
    per_page=10
)

# Or use string
settings = client.vendor_assistants.get_assistant_settings("aws", page=0, per_page=10)
```

2. **Get Assistants**
```python
# Get assistants for a specific vendor setting
assistants = client.vendor_assistants.get_assistants(
    vendor=VendorType.AWS,
    setting_id="cac90788-39b7-4ffe-8b57-e8b047fa1f6c",
    per_page=8,
    next_token=None  # For pagination
)

# Access assistant data
for assistant in assistants.data:
    print(f"Assistant: {assistant.name}, ID: {assistant.id}")
```

3. **Get Assistant Details**
```python
# Get specific assistant
assistant = client.vendor_assistants.get_assistant(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    assistant_id="assistant-id"
)

# Get assistant versions
versions = client.vendor_assistants.get_assistant_versions(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    assistant_id="assistant-id"
)
```

4. **Get Assistant Aliases**
```python
# Get aliases for an assistant
aliases = client.vendor_assistants.get_assistant_aliases(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    assistant_id="assistant-id"
)
```

5. **Install/Uninstall Assistants**
```python
from codemie_sdk.models.vendor_assistant import VendorAssistantInstallRequest

# Install assistant
install_request = VendorAssistantInstallRequest(
    assistant_id="assistant-id",
    version="1.0",
    project="project-name"
)

response = client.vendor_assistants.install_assistant(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    request=install_request
)

# Uninstall assistant
response = client.vendor_assistants.uninstall_assistant(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    assistant_id="assistant-id"
)
```

#### Vendor Workflow Service

Manage cloud vendor workflows (AWS Step Functions).

**Core Methods:**

1. **Get Workflow Settings**
```python
# Get workflow settings for a vendor
settings = client.vendor_workflows.get_workflow_settings(
    vendor=VendorType.AWS,
    page=0,
    per_page=10
)
```

2. **Get Workflows**
```python
# Get workflows for a specific setting
workflows = client.vendor_workflows.get_workflows(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    per_page=10,
    next_token=None
)
```

3. **Get Workflow Details**
```python
# Get specific workflow
workflow = client.vendor_workflows.get_workflow(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    workflow_id="workflow-id"
)
```

4. **Install/Uninstall Workflows**
```python
from codemie_sdk.models.vendor_workflow import VendorWorkflowInstallRequest

# Install workflow
install_request = VendorWorkflowInstallRequest(
    workflow_id="workflow-id",
    project="project-name"
)

response = client.vendor_workflows.install_workflow(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    request=install_request
)

# Uninstall workflow
response = client.vendor_workflows.uninstall_workflow(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    workflow_id="workflow-id"
)
```

#### Vendor Knowledge Base Service

Manage cloud vendor knowledge bases (AWS Bedrock Knowledge Bases).

**Core Methods:**

1. **Get Knowledge Base Settings**
```python
# Get knowledge base settings for a vendor
settings = client.vendor_knowledgebases.get_knowledgebase_settings(
    vendor=VendorType.AWS,
    page=0,
    per_page=10
)
```

2. **Get Knowledge Bases**
```python
# Get knowledge bases for a specific setting
kbs = client.vendor_knowledgebases.get_knowledgebases(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    per_page=10,
    next_token=None
)
```

3. **Get Knowledge Base Details**
```python
# Get specific knowledge base with details
kb_detail = client.vendor_knowledgebases.get_knowledgebase_detail(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    kb_id="kb-id"
)
```

4. **Install/Uninstall Knowledge Bases**
```python
from codemie_sdk.models.vendor_knowledgebase import VendorKnowledgeBaseInstallRequest

# Install knowledge base
install_request = VendorKnowledgeBaseInstallRequest(
    kb_id="kb-id",
    project="project-name"
)

response = client.vendor_knowledgebases.install_knowledgebase(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    request=install_request
)

# Uninstall knowledge base
response = client.vendor_knowledgebases.uninstall_knowledgebase(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    kb_id="kb-id"
)
```

#### Vendor Guardrail Service

Manage cloud vendor guardrails (AWS Bedrock Guardrails).

**Core Methods:**

1. **Get Guardrail Settings**
```python
# Get guardrail settings for a vendor
settings = client.vendor_guardrails.get_guardrail_settings(
    vendor=VendorType.AWS,
    page=0,
    per_page=10
)

# Check for invalid settings
for setting in settings.data:
    if setting.invalid:
        print(f"Error: {setting.error}")
```

2. **Get Guardrails**
```python
# Get guardrails for a specific setting
guardrails = client.vendor_guardrails.get_guardrails(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    per_page=10,
    next_token=None
)
```

3. **Get Guardrail Details and Versions**
```python
# Get specific guardrail
guardrail = client.vendor_guardrails.get_guardrail(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    guardrail_id="guardrail-id"
)

# Get guardrail versions
versions = client.vendor_guardrails.get_guardrail_versions(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    guardrail_id="guardrail-id"
)
```

4. **Install/Uninstall Guardrails**
```python
from codemie_sdk.models.vendor_guardrail import VendorGuardrailInstallRequest

# Install guardrail
install_request = VendorGuardrailInstallRequest(
    guardrail_id="guardrail-id",
    version="1.0",
    project="project-name"
)

response = client.vendor_guardrails.install_guardrail(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    request=install_request
)

# Uninstall guardrail
response = client.vendor_guardrails.uninstall_guardrail(
    vendor=VendorType.AWS,
    setting_id="setting-id",
    guardrail_id="guardrail-id"
)
```

## Streaming (SSE)

`chat_sse` (assistants) and `create_sse` (workflow executions) send the request with `stream=true` and `stream_format="sse"` and return an `SseStream`. The existing `chat` and `create` calls and their NDJSON bodies are unchanged. The request is sent when you call the method, so a refused start raises there, before any event.

```python
from codemie_sdk.models.assistant import AssistantChatRequest

request = AssistantChatRequest(text="Hello", conversation_id="conversation-id")
with client.assistants.chat_sse("assistant-id", request) as stream:
    for event in stream:  # SseEvent(event, id, data)
        print(event.event, event.data)
```

Unnamed frames have `event="message"` (chat-completion chunks). Named frames keep their name and payload. Unknown event names, including `error`, are yielded as they are. `[DONE]` ends the iteration and is not yielded. The stream closes itself at the end; `close()`, a `with` block or an early `break` also release the connection. A full example is in `examples/sse_streaming.py`.

### Resume

Resume a dropped run with the last id you saw:

```python
last_id = stream.last_event_id
with client.conversations.stream_sse("conversation-id", last_event_id=last_id) as stream:
    ...
with client.workflows.executions("workflow-id").stream_sse(execution_id, last_event_id=last_id) as stream:
    ...
```

`stream.execution_id` is `None` until an event carries `workflow_execution_id`. If the connection drops before that, list the workflow's executions to find the run. Resume is best effort and works against the same server instance only. The SDK never reconnects or polls on its own.

Reconnect events, all yielded:

| Event | Meaning |
|-------|---------|
| `id_not_recognised` | The id is unknown; replay may be incomplete. Iteration continues |
| `replay_unavailable` | The server could not replay buffered events. Iteration continues |
| `nothing_to_replay` | Nothing is buffered. Iteration ends after this event; read the persisted state with `client.conversations.get_conversation(...)` or `client.workflows.executions(...).get(...)` |

### How a stream ended

| `ended_by` | Meaning | `done` |
|------------|---------|--------|
| `None` | Still open | `False` |
| `"done"` | `[DONE]` received | `True` |
| `"nothing_to_replay"` | Resume had nothing to replay | `False` |
| `"eof"` | The body ended without `[DONE]` | `False` |

### Timeout

`timeout` (default `DEFAULT_READ_TIMEOUT`, 45 seconds) is the `requests` timeout: the wait for the connection and between bytes. It is about three keepalives and has not been measured against the idle time of any proxy. A buffering proxy can delay the first events. Pass your own value, or `None` to wait without limit.

### Errors

| Failure | Raised | Catch |
|---------|--------|-------|
| 401 | `SseAuthenticationError` | `SseStreamError`, `ApiError` |
| 403 | `SseForbiddenError` | `SseStreamError`, `ApiError` |
| 404 | `SseNotFoundError` (not a `NotFoundError`) | `SseStreamError`, `ApiError` |
| Other error status, such as 429 | `SseStreamError` with `status_code` | `ApiError` |
| Connection error, timeout, or a cut during iteration | `SseNetworkError` | `CodeMieError` |

Closing a stream only disconnects. To stop the run itself use the existing abort calls (`client.conversations.stop(...)`, the workflow execution `abort(...)`).

## Error Handling

The SDK implements comprehensive error handling. All API calls may raise exceptions for:
- Authentication failures
- Network errors
- Invalid parameters
- Server-side errors

It's recommended to implement try-catch blocks around SDK operations to handle potential exceptions gracefully.

## Authentication

The SDK supports two authentication methods through Keycloak:

1. Username/Password Authentication
2. Client Credentials Authentication

### Required Parameters

You must provide either:

- Username/Password credentials:
  ```python
  {
      "username": "your-username", 
      "password": "your-password",
      "auth_client_id": "client-id",        # Optional, defaults to "codemie-sdk"
      "auth_realm_name": "realm-name",
      "auth_server_url": "keycloak-url",
      "verify_ssl": True                    # Optional, defaults to True
  }
  ```

OR

- Client Credentials:
  ```python
  {
      "auth_client_id": "your-client-id",
      "auth_client_secret": "your-client-secret",
      "auth_realm_name": "realm-name", 
      "auth_server_url": "keycloak-url",
      "verify_ssl": True                    # Optional, defaults to True
  }
  ```

### Usage Examples

1. Username/Password Authentication:
```python
from codemie_sdk import CodeMieClient

client = CodeMieClient(
    codemie_api_domain="https://api.domain.com",
    username="<your-username>",
    password="<your-password>",
    auth_client_id="<your-client-id>",        # Optional
    auth_realm_name="<your-realm>",
    auth_server_url="https://keycloak.domain.com/auth",
    verify_ssl=True                         # Optional
)
```

2. Client Credentials Authentication:
```python
from codemie_sdk.auth import KeycloakCredentials

credentials = KeycloakCredentials(
    server_url="https://keycloak.domain.com/auth",
    realm_name="<your-realm>",
    client_id="<your-client-id>",
    client_secret="<your-client-secret>",
    verify_ssl=True                         # Optional
)

client = CodeMieClient(
    codemie_api_domain="https://api.domain.com",
    credentials=credentials
)
```

## Support

For questions and bug reports, open an issue via GitHub Issues. To report a security vulnerability, follow the policy in [SECURITY.md](../../SECURITY.md).

## Development

### Setup

```bash
# Install dependencies
poetry install

# Or using make
make install
```

### Code Quality

```bash
# Run linter (check and fix)
make ruff

# Or manually
poetry run ruff check --fix
poetry run ruff format
```

### Building Package

```bash
# Build package
poetry build
# Or make build
```

Maintainers publish releases through the release workflow. See [RELEASING.md](../../docs/RELEASING.md).