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

"""Drift test: credential key and option enums must match the committed snapshot."""

import copy
import json
from enum import Enum
from pathlib import Path

import pytest

from codemie_sdk.models.integration import CredentialTypes
from codemie_sdk.models.integration_credentials import (
    KEY_ENUMS,
    OPTION_ENUMS,
    RESOURCE_KEYS,
    SECRET_KEYS,
    is_secret_key,
)

SNAPSHOT_PATH = Path(__file__).resolve().parent / "data" / "credential_snapshot.json"

with SNAPSHOT_PATH.open(encoding="utf-8") as _fh:
    SNAPSHOT = json.load(_fh)


def _values(enum_cls: type[Enum]) -> set[str]:
    return {member.value for member in enum_cls}


def _set_diff(label: str, expected: set, actual: set) -> list[str]:
    """Report names present on only one side."""
    problems = []
    if expected - actual:
        problems.append(f"{label}: in snapshot only: {sorted(expected - actual)}")
    if actual - expected:
        problems.append(f"{label}: in enums only: {sorted(actual - expected)}")
    return problems


def compare_registries(snapshot: dict) -> list[str]:
    """Return a list of differences between the registries and a snapshot."""
    problems: list[str] = []
    types = snapshot["types"]

    snap_key_types = {name for name, entry in types.items() if entry.get("keys")}
    problems += _set_diff(
        "key enum types", snap_key_types, {t.value for t in KEY_ENUMS}
    )
    for cred_type, enum_cls in KEY_ENUMS.items():
        if cred_type.value not in types:
            problems.append(f"{cred_type.value}: key enum type missing from snapshot")
            continue
        problems += _set_diff(
            f"{cred_type.value} keys",
            set(types[cred_type.value].get("keys", [])),
            _values(enum_cls),
        )

    snap_selects = {
        (name, key) for name, entry in types.items() for key in entry.get("selects", {})
    }
    problems += _set_diff(
        "option enum selects",
        snap_selects,
        {(t.value, key) for t, key in OPTION_ENUMS},
    )
    for (cred_type, key), enum_cls in OPTION_ENUMS.items():
        select = types.get(cred_type.value, {}).get("selects", {}).get(key)
        if select is not None:
            problems += _set_diff(
                f"{cred_type.value}.{key} options",
                set(select["options"]),
                _values(enum_cls),
            )
    return problems


def test_registries_match_snapshot():
    assert compare_registries(SNAPSHOT) == []


def test_type_name_map_is_explicit_and_valid():
    name_map = SNAPSHOT["type_name_map"]
    assert name_map == {
        "OPEN_API": "OPENAPI",
        "FILE_SYSTEM": "FILESYSTEM",
        "SERVICENOW": "SERVICE_NOW",
        "ENVIRONMENT_VARS": "MCP",
    }
    for target in name_map.values():
        assert target in CredentialTypes.__members__


def test_snapshot_types_are_sdk_values():
    sdk_values = {t.value for t in CredentialTypes}
    assert set(SNAPSHOT["types"]) <= sdk_values


def test_detects_extra_key_on_one_side():
    mutated = copy.deepcopy(SNAPSHOT)
    mutated["types"]["MSExchange"]["keys"].append("brand_new_key")
    assert any("brand_new_key" in p for p in compare_registries(mutated))


def test_detects_removed_option():
    mutated = copy.deepcopy(SNAPSHOT)
    mutated["types"]["MSExchange"]["selects"]["auth_type"]["options"].remove("ntlm")
    assert any("ntlm" in p for p in compare_registries(mutated))


def test_detects_key_enum_type_missing_from_snapshot():
    mutated = copy.deepcopy(SNAPSHOT)
    del mutated["types"]["MSExchange"]
    assert any("missing from snapshot" in p for p in compare_registries(mutated))


def test_detects_extra_type():
    mutated = copy.deepcopy(SNAPSHOT)
    mutated["types"]["Jira"] = {"keys": ["url"]}
    assert any("Jira" in p for p in compare_registries(mutated))


NO_KEY_SET = {
    CredentialTypes.MCP,
    CredentialTypes.GOOGLE_OAUTH,
}


def test_every_credential_type_has_key_enum_or_is_listed_without_one():
    covered = set(KEY_ENUMS) | NO_KEY_SET
    assert covered == set(CredentialTypes)
    assert not set(KEY_ENUMS) & NO_KEY_SET


def test_enums_exported_at_top_level():
    import codemie_sdk
    from codemie_sdk.models import integration_credentials as module

    expected = {"KEY_ENUMS", "OPTION_ENUMS", "CredentialTypes", "CredentialValues"}
    expected |= {"SECRET_KEYS", "RESOURCE_KEYS", "ResourceRef", "is_secret_key"}
    expected |= set(enum_cls.__name__ for enum_cls in KEY_ENUMS.values())
    expected |= set(enum_cls.__name__ for enum_cls in OPTION_ENUMS.values())
    defined = {
        name
        for name, obj in vars(module).items()
        if isinstance(obj, type)
        and issubclass(obj, Enum)
        and obj.__module__ == module.__name__
    }
    registered = {c.__name__ for c in KEY_ENUMS.values()} | {
        c.__name__ for c in OPTION_ENUMS.values()
    }
    assert defined == registered
    for name in expected:
        assert hasattr(codemie_sdk, name), name
        assert name in codemie_sdk.__all__, name
    assert codemie_sdk.KEY_ENUMS is module.KEY_ENUMS
    assert codemie_sdk.OPTION_ENUMS is module.OPTION_ENUMS


def test_members_behave_as_plain_strings():
    from codemie_sdk.models.integration_credentials import ExchangeKeys

    assert str(ExchangeKeys.MAILBOX) == "mailbox"
    assert f"{ExchangeKeys.MAILBOX}" == "mailbox"
    assert ExchangeKeys.MAILBOX == "mailbox"


def test_registries_are_read_only():
    with pytest.raises(TypeError):
        KEY_ENUMS[CredentialTypes.JIRA] = None
    with pytest.raises(TypeError):
        OPTION_ENUMS[(CredentialTypes.JIRA, "auth_type")] = None


SECRET_MARKERS = ("secret", "token", "password", "key")


def _is_secret_like(key: str) -> bool:
    if key.endswith("_key_id"):
        return True
    if key.endswith("_id") or key.endswith("_ids"):
        return False
    return any(marker in key for marker in SECRET_MARKERS)


def test_secret_like_keys_are_in_secret_keys():
    missing = {
        f"{cred_type.value}.{member.value}"
        for cred_type, enum_cls in KEY_ENUMS.items()
        for member in enum_cls
        if _is_secret_like(member.value) and member.value not in SECRET_KEYS
    }
    assert missing == set()


def compare_secret_keys(snapshot: dict) -> list[str]:
    """Return differences between SECRET_KEYS and the snapshot.

    ``sensitive`` is the platform's masked list; ``sdk_extra_secret`` holds keys
    the platform stores in clear text but the SDK treats as secret.
    """
    sensitive = snapshot["sensitive"]
    extra = snapshot["sdk_extra_secret"]
    assert sensitive and extra and SECRET_KEYS
    return _set_diff("secret keys", set(sensitive) | set(extra), set(SECRET_KEYS))


def test_secret_keys_match_snapshot():
    assert compare_secret_keys(SNAPSHOT) == []


def test_secret_keys_drift_is_detected():
    added = copy.deepcopy(SNAPSHOT)
    added["sensitive"].append("brand_new_secret")
    assert any("brand_new_secret" in p for p in compare_secret_keys(added))
    removed = copy.deepcopy(SNAPSHOT)
    removed["sensitive"].remove("password")
    assert any("password" in p for p in compare_secret_keys(removed))
    extra = copy.deepcopy(SNAPSHOT)
    extra["sdk_extra_secret"].append("brand_new_extra")
    assert any("brand_new_extra" in p for p in compare_secret_keys(extra))


def test_secret_keys_missing_snapshot_field_raises():
    with pytest.raises(KeyError):
        compare_secret_keys({})


def test_is_secret_key_true_for_listed_keys_on_defining_types():
    for cred_type, enum_cls in KEY_ENUMS.items():
        for member in enum_cls:
            if member.value in SECRET_KEYS:
                assert is_secret_key(cred_type, member.value)
                assert is_secret_key(cred_type, member)


def test_is_secret_key_false_for_defined_unlisted_key():
    assert not is_secret_key(CredentialTypes.JIRA, "url")


def test_is_secret_key_true_for_undefined_key_and_untyped_types():
    assert is_secret_key(CredentialTypes.JIRA, "not_a_jira_key")
    assert is_secret_key(CredentialTypes.MCP, "anything")
    assert is_secret_key(CredentialTypes.GOOGLE_OAUTH, "anything")


def test_is_secret_key_member_and_string_agree():
    from codemie_sdk.models.integration_credentials import WebhookKeys

    for name in (
        "gitlab_webhook_token",
        "github_webhook_secret",
        "secure_header_value",
    ):
        member = WebhookKeys(name)
        assert is_secret_key(CredentialTypes.WEBHOOK, member) is True
        assert is_secret_key(CredentialTypes.WEBHOOK, name) is True


def compare_resource_keys(snapshot: dict) -> list[str]:
    """Return differences between RESOURCE_KEYS and the snapshot."""
    snap = snapshot["resource_keys"]
    assert snap and RESOURCE_KEYS
    actual = {t.value: sorted(keys) for t, keys in RESOURCE_KEYS.items()}
    problems = _set_diff("resource types", set(snap), set(actual))
    for name in set(snap) & set(actual):
        problems += _set_diff(
            f"{name} resource keys", set(snap[name]), set(actual[name])
        )
    return problems


def test_resource_keys_match_snapshot():
    assert compare_resource_keys(SNAPSHOT) == []


def test_resource_keys_drift_is_detected():
    added = copy.deepcopy(SNAPSHOT)
    added["resource_keys"]["Webhook"].append("extra_key")
    assert any("extra_key" in p for p in compare_resource_keys(added))
    removed = copy.deepcopy(SNAPSHOT)
    removed["resource_keys"]["MSTeams"].remove("assistant_ids")
    assert any("assistant_ids" in p for p in compare_resource_keys(removed))


def test_resource_keys_missing_snapshot_field_raises():
    with pytest.raises(KeyError):
        compare_resource_keys({})


def test_resource_keys_other_types_absent_and_read_only():
    assert CredentialTypes.GIT not in RESOURCE_KEYS
    with pytest.raises(TypeError):
        RESOURCE_KEYS[CredentialTypes.GIT] = frozenset()


def test_keys_match_stored_names():
    from codemie_sdk.models.integration_credentials import (
        AwsKeys,
        ElasticKeys,
        GcpKeys,
        GitAuthTypeOptions,
        TelegramKeys,
    )

    assert AwsKeys.SECRET_ACCESS_KEY == "aws_secret_access_key"
    assert GcpKeys.GCP_API_KEY == "gcp_api_key"
    assert TelegramKeys.TOKEN == "token"
    assert {"API_KEY_ID", "API_KEY"} <= set(ElasticKeys.__members__)
    assert ElasticKeys.API_KEY_ID == "elastic_api_key_id"
    assert GitAuthTypeOptions("oauth") is GitAuthTypeOptions.OAUTH


def test_keys_match_form_stored_names():
    from codemie_sdk.models.integration_credentials import (
        AzureKeys,
        ConfluenceKeys,
        JiraKeys,
        KubernetesKeys,
        OpenApiKeys,
        SqlKeys,
    )

    assert JiraKeys.CLOUD == "is_cloud"
    assert ConfluenceKeys.CLOUD == "is_cloud"
    assert KubernetesKeys.URL == "kubernetes_url"
    assert KubernetesKeys.TOKEN == "kubernetes_token"
    assert AzureKeys.CLIENT_SECRET == "azure_client_secret"
    assert OpenApiKeys.SPEC == "openapi_spec"
    assert OpenApiKeys.API_KEY == "openapi_api_key"
    assert SqlKeys.HOST == "url"


def test_secret_and_resource_names_exported_at_top_level():
    import codemie_sdk
    from codemie_sdk.models import integration as integration_module
    from codemie_sdk.models import integration_credentials as module

    for name, owner in (
        ("SECRET_KEYS", module),
        ("RESOURCE_KEYS", module),
        ("is_secret_key", module),
        ("ResourceRef", integration_module),
    ):
        assert getattr(codemie_sdk, name) is getattr(owner, name), name
        assert name in codemie_sdk.__all__, name
