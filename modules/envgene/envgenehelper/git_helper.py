"""Facade. GitRepoManager moved to envgene.git.repo; do not use in new code."""
import os
from urllib.parse import quote

import requests

from envgene.git.repo import ConflictError, GitContext, GitRepoManager  # noqa: F401
from envgenehelper.errors import IntegrationError
from envgenehelper.http_helper import ApiClient


class GitLabClient:
    def __init__(self, token: str):
        self.token = token
        self.api_url = os.getenv("CI_API_V4_URL").rstrip("/")
        self.http = ApiClient()

    @property
    def headers(self):
        return {"PRIVATE-TOKEN": self.token}

    @staticmethod
    def _project_url_segment(project: str | int) -> str:
        return quote(str(project), safe="")

    def get_pipeline_jobs(self, project, pipeline_id):
        project_segment = self._project_url_segment(project)
        url = f"{self.api_url}/projects/{project_segment}/pipelines/{pipeline_id}/jobs"
        return self.http.get_json(url, headers=self.headers)

    def download_job_artifacts(self, project, job_id, dest_artifacts_path):
        project_segment = self._project_url_segment(project)
        url = f"{self.api_url}/projects/{project_segment}/jobs/{job_id}/artifacts"
        self.http.download_file(url, dest_artifacts_path, headers=self.headers)

    def get_project_variables(self, project):
        project_segment = self._project_url_segment(project)
        url = f"{self.api_url}/projects/{project_segment}/variables"
        return self.http.get_json(url, headers=self.headers)

    def trigger_pipeline(self, project_path: str, ref: str, variables: dict) -> dict:
        project_segment = self._project_url_segment(project_path)
        url = f"{self.api_url}/projects/{project_segment}/pipeline"
        payload = {
            "ref": ref,
            "variables": [{"key": key, "value": value} for key, value in variables.items()],
        }
        try:
            response = requests.post(
                url,
                headers=self.headers,
                json=payload,
                verify=self.http.verify_ssl,
                timeout=30,
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            raise IntegrationError(
                f"Pipeline trigger failed for {project_path}@{ref}: {e}"
            )
