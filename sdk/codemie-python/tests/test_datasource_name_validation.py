import pytest
from pydantic import ValidationError

from codemie_sdk.models.datasource import (
    FileDataSourceRequest,
    UpdateFileDataSourceRequest,
)


def _file_request(name):
    return FileDataSourceRequest(
        name=name,
        project_name="proj",
        description="d",
    )


@pytest.mark.parametrize(
    "name",
    [
        "my_ds",
        "my-ds",
        "MyDs",
        "Ds_With-Hyphen_And_Digits_42",
        "1st_datasource",
        "autotest-jfa_RQCJPvqsdgfhwtw",
    ],
)
def test_name_accepts_letters_of_either_case_digits_underscore_and_hyphen(name):
    assert _file_request(name).name == name


@pytest.mark.parametrize(
    "name",
    [
        "_leading_underscore",
        "-leading-hyphen",
        "has space",
        "has.dot",
        "has$symbol",
        "",
    ],
)
def test_name_rejects_invalid_start_or_characters(name):
    with pytest.raises(ValidationError, match="Name must contain only letters"):
        _file_request(name)


def test_update_request_shares_the_name_rule():
    request = UpdateFileDataSourceRequest(
        name="Mixed_Case-42",
        project_name="proj",
        description="d",
    )
    assert request.name == "Mixed_Case-42"
    with pytest.raises(ValidationError, match="Name must contain only letters"):
        UpdateFileDataSourceRequest(
            name="-bad",
            project_name="proj",
            description="d",
        )
