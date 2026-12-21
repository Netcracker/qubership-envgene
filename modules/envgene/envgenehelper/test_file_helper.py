from .file_helper import find_yaml_in_dirs, getAbsPath, getParentDirName, get_parent_dir_for_dir
import pytest


@pytest.fixture(autouse=True)
def change_test_dir(request, monkeypatch):
    monkeypatch.chdir(request.fspath.dirname+"/../../..")

#CONST
get_parent_dir_for_dir_test_data = [
    (getAbsPath('../../../test_data/test_environments'), getAbsPath("../../../test_data")),
    (getAbsPath('../../../test_data/test_environments/index.html'), getAbsPath("../../../test_data/test_environments")),
]

@pytest.mark.parametrize("test_dir, expected_dir", get_parent_dir_for_dir_test_data)
def test_get_parent_dir_for_dir(test_dir, expected_dir):
    assert get_parent_dir_for_dir(test_dir) == expected_dir, f"Calculated parent dir does not match expected: {expected_dir}"

#CONST
getParentDirName_test_data = [
    (getAbsPath('../../../test_data/test_environments'), getAbsPath("../../..")),
    (getAbsPath('../../../test_data/test_environments/index.html'), getAbsPath("../../../test_data")),
]
@pytest.mark.parametrize("test_dir, expected_dir", getParentDirName_test_data)
def test_getParentDirName(test_dir, expected_dir):
    assert getParentDirName(test_dir) == expected_dir, f"Calculated parent dir does not match expected: {expected_dir}"


def test_find_yaml_in_dirs_returns_root_file_before_env_file(tmp_path):
    root_dir = tmp_path / "root"
    env_dir = tmp_path / "env"
    (root_dir).mkdir()
    (env_dir).mkdir()
    (root_dir / "app.yml").write_text("root")
    (env_dir / "app.yml").write_text("env")

    assert find_yaml_in_dirs("app", [root_dir, env_dir]) == root_dir / "app.yml"


def test_find_yaml_in_dirs_falls_back_to_next_dir(tmp_path):
    root_dir = tmp_path / "root"
    env_dir = tmp_path / "env"
    root_dir.mkdir()
    env_dir.mkdir()
    (env_dir / "app.yml").write_text("env")

    assert find_yaml_in_dirs("app", [root_dir, env_dir]) == env_dir / "app.yml"


def test_find_yaml_in_dirs_accepts_yaml_extension(tmp_path):
    (tmp_path / "app.yaml").write_text("content")

    assert find_yaml_in_dirs("app", [tmp_path]) == tmp_path / "app.yaml"


def test_find_yaml_in_dirs_prefers_yml_over_yaml_in_same_dir(tmp_path):
    (tmp_path / "app.yml").write_text("yml")
    (tmp_path / "app.yaml").write_text("yaml")

    assert find_yaml_in_dirs("app", [tmp_path]) == tmp_path / "app.yml"


def test_find_yaml_in_dirs_error_names_file_and_searched_dirs(tmp_path):
    root_dir = tmp_path / "root"
    env_dir = tmp_path / "env"

    with pytest.raises(FileNotFoundError) as excinfo:
        find_yaml_in_dirs("app", [root_dir, env_dir])

    message = str(excinfo.value)
    assert "app.yml" in message
    assert str(root_dir) in message
    assert str(env_dir) in message
    assert message.index(str(root_dir)) < message.index(str(env_dir))
