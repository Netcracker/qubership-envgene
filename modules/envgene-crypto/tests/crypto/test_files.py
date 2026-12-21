from unittest.mock import patch

import pytest

from envgene.crypto.files import is_cred_file


@pytest.mark.parametrize("path, expected", [
    ("/configuration/credentials.yaml", True),   # Matches all criteria
    ("/environments/Credentials/any.yml", True), # Matches TARGET_DIR_REGEX
    ("/environments/cluster/env/effective-set/deployment/ns/app/values/custom-params.yaml", True),
    ("/configuration/normal.yaml", False),       # Valid extension/parent but no name match
    ("/environments/cluster/env/effective-set/deployment-parameters.yaml", False),
    ("/environments/cluster/env/effective-set/runtime/ns/app/parameters.yaml", False),
    ("/configuration/credentials.txt", False),    # Invalid extension (.txt)
    ("/wrong_dir/credentials.yaml", False),      # Invalid parent directory structure
])
def test_is_cred_file(path, expected):
    """Parametrized test to hit every conditional branch in is_cred_file."""
    assert is_cred_file(path) == expected


def test_get_crypt_logs_encryption_state_once(monkeypatch):
    from envgene.crypto import files

    monkeypatch.setattr(files, "get_envgene_config_yaml", lambda: {"crypt": False})
    with patch.object(files.logger, "info") as info_mock:
        assert files.get_crypt() is False
        assert files.get_crypt() is False
    assert info_mock.call_count == 1
    assert "disabled" in info_mock.call_args.args[0]
