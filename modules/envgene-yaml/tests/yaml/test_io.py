import threading

import pytest
from ruyaml import CommentedMap

from envgene.yaml.comments import remove_all_comments
from envgene.yaml.io import openYaml, readYaml, write_yaml_file


class TestRemoveAllComments:
    @pytest.mark.unit
    def test_written_file_has_no_comments(self, tmp_path):
        path = tmp_path / "credentials.yml"
        path.write_text(
            '# provenance comment\n'
            '# tenant prod\n'
            'token-a:\n'
            '  type: "secret"\n'
            '  data:\n'
            '    secret: "envgeneNullValue" # FillMe\n'
        )

        loaded = openYaml(path)
        remove_all_comments(loaded)
        write_yaml_file(path, loaded)

        assert 'token-a:' in path.read_text()
        assert '#' not in path.read_text()

    @pytest.mark.unit
    def test_ignores_plain_values(self):
        data = CommentedMap({'a': 1})
        remove_all_comments(data['a'])
        remove_all_comments(data)

        assert data == {'a': 1}


class TestWriteYamlFile:
    @pytest.mark.unit
    def test_keeps_comments(self, tmp_path):
        path = tmp_path / "nested" / "namespace.yml"
        data = readYaml("name: ns  # comment\n")

        write_yaml_file(path, data)

        assert path.read_text() == "name: ns  # comment\n"


class TestYamlThreadSafety:
    @pytest.mark.unit
    def test_concurrent_load_and_dump(self):
        errors = []
        results = []

        def worker(index: int) -> None:
            try:
                data = readYaml(f"key_{index}: value_{index}\n")
                assert data[f"key_{index}"] == f"value_{index}"
                results.append(index)
            except Exception as exc:
                errors.append((index, exc))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert not errors, f"Concurrent YAML operations raised errors: {errors}"
        assert len(results) == 20
