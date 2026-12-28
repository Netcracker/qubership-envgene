import pytest

from envgene.common.params import split_multi_value_param


@pytest.mark.parametrize(
    "value, expected",
    [
        ("env01", ["env01"]),
        ("env01,env02", ["env01", "env02"]),
        ("env01;env02", ["env01", "env02"]),
        ("env01 env02", ["env01", "env02"]),
        ("env01\nenv02", ["env01", "env02"]),
        ("env01\\nenv02", ["env01", "env02"]),
        (" env01 env02 ", ["env01", "env02"]),
        ("app1:1.0", ["app1:1.0"]),
        ("app1:1.0;app2:2.0", ["app1:1.0", "app2:2.0"]),
        ("app1:1.0;app2:2.0", ["app1:1.0", "app2:2.0"]),
        ("app1:1.0;app2:2.0", ["app1:1.0", "app2:2.0"]),
        ("app1:1.0;app2:2.0", ["app1:1.0", "app2:2.0"]),
        ("", []),
        ("   ", []),
    ],
)
def test_split_multi_value_param_valid(value, expected):
    assert split_multi_value_param(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "env01, env02",
        "env01; env02",
        "env01\nenv02 env03",
        "env01,env02;env03",
        "env01\\nenv02 env03",
        "env01\\nenv02,env03",
        "env01\\nenv02;env03",
        "env01,\nenv02",
    ],
)
def test_split_multi_value_param_invalid(value):
    with pytest.raises(ValueError, match=r"use only ONE delimiter type"):
        split_multi_value_param(value)
