import pytest

from envgene.crypto.files import is_cred_file


@pytest.mark.parametrize("path, expected", [
    ("/configuration/credentials.yaml", True),   # Matches all criteria
    ("/environments/Credentials/any.yml", True), # Matches TARGET_DIR_REGEX
    ("/configuration/normal.yaml", False),       # Valid extension/parent but no name match
    ("/configuration/credentials.txt", False),    # Invalid extension (.txt)
    ("/wrong_dir/credentials.yaml", False),      # Invalid parent directory structure
])
def test_is_cred_file(path, expected):
    """Parametrized test to hit every conditional branch in is_cred_file."""
    assert is_cred_file(path) == expected