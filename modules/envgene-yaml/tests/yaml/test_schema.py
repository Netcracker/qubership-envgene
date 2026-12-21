from pathlib import Path

import pytest

from envgene.yaml.schema import get_schema, get_schema_validator, validate_yaml_by_scheme_or_fail


class TestGetSchema:
    @pytest.mark.unit
    def test_loads_schema_by_exact_filename(self, monkeypatch, tmp_path):
        schema = {"type": "object", "properties": {"name": {"type": "string"}}}
        schema_path = tmp_path / "namespace.schema.json"
        schema_path.write_text('{"type":"object","properties":{"name":{"type":"string"}}}')
        monkeypatch.setenv("JSON_SCHEMAS_DIR", str(tmp_path))

        assert get_schema("namespace.schema.json") == schema

    @pytest.mark.unit
    def test_raises_for_unknown_schema(self, monkeypatch, tmp_path):
        monkeypatch.setenv("JSON_SCHEMAS_DIR", str(tmp_path))

        with pytest.raises(FileNotFoundError):
            get_schema("missing.schema.json")

    @pytest.mark.unit
    def test_rejects_path_like_schema_name(self):
        with pytest.raises(ValueError):
            get_schema("../outside.schema.json")

    @pytest.mark.unit
    def test_loads_repository_schema_from_configured_root(self, monkeypatch):
        schemas_dir = Path(__file__).resolve().parents[4] / "schemas"
        monkeypatch.setenv("JSON_SCHEMAS_DIR", str(schemas_dir))

        assert "save_artifacts" in get_schema("config.schema.json")["properties"]

    @pytest.mark.unit
    def test_validation_by_name_resolves_relative_references(self, monkeypatch, tmp_path):
        schema_path = tmp_path / "root.schema.json"
        schema_path.write_text(
            '{"$schema":"https://json-schema.org/draft/2020-12/schema",'
            '"type":"object","properties":{"name":{"$ref":"definitions/name.schema.json"}}}'
        )
        definition_path = tmp_path / "definitions" / "name.schema.json"
        definition_path.parent.mkdir()
        definition_path.write_text('{"type":"string"}')
        monkeypatch.setenv("JSON_SCHEMAS_DIR", str(tmp_path))

        validate_yaml_by_scheme_or_fail(
            input_yaml_content={"name": "namespace"},
            schema_name="root.schema.json",
        )

        cache_before = get_schema_validator.cache_info()
        with pytest.raises(ValueError, match="Validation failed"):
            validate_yaml_by_scheme_or_fail(
                input_yaml_content={"name": 123},
                schema_name="root.schema.json",
            )
        cache_after = get_schema_validator.cache_info()
        assert cache_after.misses == cache_before.misses
        assert cache_after.hits == cache_before.hits + 1

    def test_cached_names_are_isolated_by_schema_directory(self, tmp_path):
        for directory, schema in [("strings", '{"type":"string"}'), ("numbers", '{"type":"number"}')]:
            target = tmp_path / directory
            target.mkdir()
            (target / "value.schema.json").write_text(schema)

        validate_yaml_by_scheme_or_fail(
            input_yaml_content="value", schema_name="value.schema.json", schemas_dir=tmp_path / "strings",
        )
        with pytest.raises(ValueError, match="Validation failed"):
            validate_yaml_by_scheme_or_fail(
                input_yaml_content="value", schema_name="value.schema.json", schemas_dir=tmp_path / "numbers",
            )
