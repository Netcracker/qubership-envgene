import pytest
from cProfile import Profile

from build_env.appregdef_render import write_app_reg_defs
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail

RENDERED_DEFS = {
    "AppDefs": {
        "file": {
            "name": "file",
            "registryName": "registry",
            "artifactId": "artifact",
            "groupId": "group",
            "supportParallelDeploy": False,
            "deployParameters": {},
            "technicalConfigurationParameters": {},
        }
    },
    "RegDefs": {
        "file": {
            "name": "file",
            "credentialsId": "credentials",
            "mavenConfig": {
                "releaseGroup": "release",
                "repositoryDomainName": "repository",
                "snapshotGroup": "snapshot",
                "targetRelease": "release",
                "targetSnapshot": "snapshot",
                "targetStaging": "staging",
            },
            "dockerConfig": {
                "groupName": "group",
                "groupUri": "group",
                "releaseRepoName": "release",
                "releaseUri": "release",
                "snapshotRepoName": "snapshot",
                "snapshotUri": "snapshot",
                "stagingRepoName": "staging",
                "stagingUri": "staging",
            },
        }
    },
}


class TestWriteAppRegDefs:

    @pytest.fixture(autouse=True)
    def setup_dirs(self, tmp_path):
        self.base_dir = tmp_path / "base"
        self.env_dir = tmp_path / "env"

    def test_invalid_placement_mode(self):
        with pytest.raises(ValueError, match="Unknown 'app_reg_defs_placement'"):
            write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "invalid")

    def test_placement_mode_is_case_insensitive(self):
        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "ENV")

        assert not (self.base_dir / "appdefs").exists()
        assert (self.env_dir / "AppDefs" / "file.yml").exists()

    def test_root_mode_moves_to_root_only(self):
        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "root")

        assert (self.base_dir / "appdefs" / "file.yml").exists()
        assert (self.base_dir / "regdefs" / "file.yml").exists()
        assert not (self.env_dir / "AppDefs").exists()
        assert not (self.env_dir / "RegDefs").exists()

    def test_dual_mode_moves_to_root_and_copies_to_env(self):
        profile = Profile()
        profile.runcall(write_app_reg_defs, self.base_dir, RENDERED_DEFS, self.env_dir, "dual")

        calls = {entry.code: entry.callcount for entry in profile.getstats()}
        assert calls[validate_yaml_by_scheme_or_fail.__code__] == 2
        assert (self.base_dir / "appdefs" / "file.yml").exists()
        assert (self.base_dir / "regdefs" / "file.yml").exists()
        assert (self.env_dir / "AppDefs" / "file.yml").exists()
        assert (self.env_dir / "RegDefs" / "file.yml").exists()
        assert (self.base_dir / "appdefs" / "file.yml").read_bytes() == (self.env_dir / "AppDefs" / "file.yml").read_bytes()
        assert (self.base_dir / "regdefs" / "file.yml").read_bytes() == (self.env_dir / "RegDefs" / "file.yml").read_bytes()

    def test_preserves_existing_files(self):
        stale = self.base_dir / "appdefs"
        stale.mkdir(parents=True)
        (stale / "old.yaml").write_text("stale")

        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "root")

        assert (stale / "old.yaml").exists()
        assert (stale / "file.yml").exists()

    def test_not_preserves_existing_files_on_env(self):
        stale = self.env_dir / "AppDefs"
        stale.mkdir(parents=True)
        (stale / "old.yaml").write_text("stale")

        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "dual")

        assert not (stale / "old.yaml").exists()
        assert (stale / "file.yml").exists()

    def test_root_mode_removes_env_dirs(self):
        stale = self.env_dir / "RegDefs"
        stale.mkdir(parents=True)
        (stale / "old.yaml").write_text("stale")

        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "root")

        assert not stale.exists()

    def test_env_mode_writes_to_env_only(self):
        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "env")

        assert (self.env_dir / "AppDefs" / "file.yml").exists()
        assert (self.env_dir / "RegDefs" / "file.yml").exists()
        assert not (self.base_dir / "appdefs").exists()
        assert not (self.base_dir / "regdefs").exists()

    def test_env_mode_removes_whole_root_dirs(self):
        other_env_def = self.base_dir / "appdefs" / "other-env-app.yml"
        other_env_def.parent.mkdir(parents=True)
        other_env_def.write_text("stale")
        (self.base_dir / "appdefs" / "file.yml").write_text("stale")
        other_regdef = self.base_dir / "regdefs" / "other-env-registry.yml"
        other_regdef.parent.mkdir(parents=True)
        other_regdef.write_text("stale")

        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "env")

        assert not (self.base_dir / "appdefs").exists()
        assert not (self.base_dir / "regdefs").exists()
        assert (self.env_dir / "AppDefs" / "file.yml").exists()
        assert (self.env_dir / "RegDefs" / "file.yml").exists()

    def test_dual_mode_preserves_root_files_and_rebuilds_env_dir(self):
        root_file = self.base_dir / "appdefs" / "root-only.yml"
        root_file.parent.mkdir(parents=True)
        root_file.write_text("root")
        stale = self.env_dir / "AppDefs"
        stale.mkdir(parents=True)
        (stale / "old.yaml").write_text("stale")

        write_app_reg_defs(self.base_dir, RENDERED_DEFS, self.env_dir, "dual")

        assert root_file.exists()
        assert not (stale / "old.yaml").exists()
        assert (stale / "file.yml").exists()

    def test_repeated_run_is_idempotent_in_every_mode(self, tmp_path):
        for mode in ("root", "env", "dual"):
            base_dir = tmp_path / mode / "base"
            env_dir = tmp_path / mode / "env"

            write_app_reg_defs(base_dir, RENDERED_DEFS, env_dir, mode)
            first_run = sorted(str(path.relative_to(tmp_path / mode)) for path in (tmp_path / mode).rglob("*"))
            write_app_reg_defs(base_dir, RENDERED_DEFS, env_dir, mode)
            second_run = sorted(str(path.relative_to(tmp_path / mode)) for path in (tmp_path / mode).rglob("*"))

            assert second_run == first_run

    def test_root_mode_keeps_rendering_of_last_environment_for_a_shared_definition(self, tmp_path):
        env_a = tmp_path / "env-a"
        env_b = tmp_path / "env-b"
        rendered_for_a = {"AppDefs": {"common-app": {**RENDERED_DEFS["AppDefs"]["file"], "name": "common-app",
                                                       "artifactId": "artifact-a"}}, "RegDefs": {}}
        rendered_for_b = {"AppDefs": {"common-app": {**RENDERED_DEFS["AppDefs"]["file"], "name": "common-app",
                                                       "artifactId": "artifact-b"}}, "RegDefs": {}}

        write_app_reg_defs(self.base_dir, rendered_for_a, env_a, "root")
        assert "artifact-a" in (self.base_dir / "appdefs" / "common-app.yml").read_text()

        write_app_reg_defs(self.base_dir, rendered_for_b, env_b, "root")
        assert "artifact-b" in (self.base_dir / "appdefs" / "common-app.yml").read_text()
        assert not (env_a / "AppDefs").exists()
        assert not (env_b / "AppDefs").exists()
