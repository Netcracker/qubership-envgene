"""Measure one run of the Effective Set artifact step against a local mock registry.

Runs `effective_set.dd_downloading.download_dd_and_chart_artifacts` - resolve and download the deployment
descriptor of every application, then download and unpack its chart - against a Nexus-like registry served
from this process, where every request waits `--latency` seconds. The entry point and its arguments are the
same before and after a rewrite of the resolver, so `compare.py` runs this script on the base and on the head
of a change. Prints one JSON object: wall time, requests and connections the registry received.

The registry has five repositories (snapshot, staging, release, snapshot group, release group); each DD is in
the release repository and the release group, as in a typical Nexus.
"""
import argparse
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

REPOSITORIES = {
    "target_snapshot": "snap",
    "target_staging": "stag",
    "target_release": "rel",
    "snapshot_group": "snapg",
    "release_group": "relg",
}
DD_REPOSITORIES = ("rel", "relg")
HELM_GROUP = "helm-group"
GROUP_ID = "com.example.perf"


def chart_archive(size_kb: int) -> bytes:
    """A chart archive of about `size_kb` KB: random bytes do not compress."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in (("chart/Chart.yaml", b"name: chart\nversion: 1.0.0\n"),
                           ("chart/files/blob", os.urandom(size_kb * 1024))):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class Registry:
    def __init__(self, latency: float, chart: bytes, tls_dir: str | None):
        self.latency = latency
        self.chart = chart
        self.requests = 0
        self.connections = 0
        self._lock = threading.Lock()
        self._tls = None
        if tls_dir:
            import ssl
            self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self._tls.load_cert_chain(f"{tls_dir}/cert.pem", f"{tls_dir}/key.pem")
        registry = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                # The TLS handshake runs here, in the thread of the connection. A listening socket wrapped in TLS
                # would run every handshake in accept(), one after another, and charge the client that opens more
                # connections for the server, not for itself.
                if registry._tls:
                    self.request = registry._tls.wrap_socket(self.request, server_side=True)
                super().setup()
                with registry._lock:
                    registry.connections += 1

            def _answer(self, with_body: bool):
                with registry._lock:
                    registry.requests += 1
                time.sleep(registry.latency)
                status, body = registry.route(self.path)
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if with_body:
                    self.wfile.write(body)

            def do_HEAD(self):
                self._answer(False)

            def do_GET(self):
                self._answer(True)

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            request_queue_size = 1024
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        scheme = "https" if self._tls else "http"
        self.base = f"{scheme}://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def route(self, path: str) -> tuple[int, bytes]:
        path = path.split("?", 1)[0]
        if path == "/service/rest/v1/status":
            return 200, b""
        if path.startswith("/service/rest/v1/search"):
            return 200, b'{"items": [], "continuationToken": null}'
        if path.endswith(".tgz") and f"/repository/{HELM_GROUP}/" in path:
            return 200, self.chart
        if path.endswith(".json") and any(f"/repository/{repo}/" in path for repo in DD_REPOSITORIES):
            return 200, json.dumps({"charts": [{"helm_chart_name": path.rsplit("/", 1)[-1].rsplit("-", 1)[0],
                                                "helm_chart_version": "1.0.0"}]}).encode()
        return 404, b""

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def make_tls_dir() -> str:
    tls_dir = tempfile.mkdtemp(prefix="perf-tls-")
    try:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-keyout", f"{tls_dir}/key.pem", "-out", f"{tls_dir}/cert.pem", "-subj", "/CN=127.0.0.1",
                        "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
    except BaseException:
        shutil.rmtree(tls_dir, ignore_errors=True)
        raise
    return tls_dir


def application_model():
    try:
        from envgene.instance.registry_models import Application
    except ImportError:  # before the resolver moved to envgene.instance
        from artifact_searcher.utils.models import Application
    return Application


def applications(base: str, sizes: list[int]) -> list:
    application = application_model()
    apps = []
    for registry_index, size in enumerate(sizes):
        registry = {
            "credentials_id": "",
            "name": f"perf-registry-{registry_index}",
            "maven_config": {"full_repository_url": "", "repository_domain_name": f"{base}/repository/",
                             **REPOSITORIES},
            "helm_app_config": {"helm_group_repo_name": HELM_GROUP},
        }
        for app_index in range(size):
            name = f"perf-r{registry_index}-app{app_index}"
            apps.append(application.model_validate({"name": name, "artifact_id": name, "group_id": GROUP_ID,
                                                    "registry": registry}))
    return apps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registries", default="13,4,6,23,4",
                        help="applications per registry, comma-separated (default: 50 in 5 registries)")
    parser.add_argument("--latency", type=float, default=0.05, help="seconds every registry request waits")
    parser.add_argument("--chart-kb", type=int, default=1024, help="size of each chart archive in KB")
    parser.add_argument("--tls", action="store_true", help="serve HTTPS with a self-signed certificate")
    args = parser.parse_args()
    sizes = [int(size) for size in args.registries.split(",") if size]

    # Every run downloads and unpacks all charts (about 100 MB with the defaults): the files go when the run ends.
    temp_dirs = []
    registry = None
    try:
        tls_dir = make_tls_dir() if args.tls else None
        if tls_dir:
            temp_dirs.append(tls_dir)
            os.environ["REQUESTS_CA_BUNDLE"] = os.environ["SSL_CERT_FILE"] = f"{tls_dir}/cert.pem"
        registry = Registry(args.latency, chart_archive(args.chart_kb), tls_dir)

        from effective_set import dd_downloading
        from envgene.core.enums import ArtifactCoordinateSource
        logging.disable(logging.WARNING)

        apps = applications(registry.base, sizes)
        by_name = {app.name: app for app in apps}
        app_versions = [f"{app.name}:1.0.0" for app in apps]
        work_dir = tempfile.mkdtemp(prefix="perf-artifacts-")
        temp_dirs.append(work_dir)
        with patch.object(dd_downloading, "get_cred_config", return_value={}), \
                patch.object(dd_downloading, "get_appdef_for_app",
                             side_effect=lambda appver, plugins, ctx=None: by_name[appver.split(":")[0]]), \
                patch.object(dd_downloading, "get_app_artifacts_dir", return_value=work_dir):
            started = time.perf_counter()
            dd_downloading.download_dd_and_chart_artifacts(app_versions, {}, ArtifactCoordinateSource.AUTO)
            seconds = time.perf_counter() - started
    finally:
        if registry:
            registry.stop()
        for temp_dir in temp_dirs:
            shutil.rmtree(temp_dir, ignore_errors=True)
    json.dump({"seconds": round(seconds, 3), "requests": registry.requests, "connections": registry.connections,
               "setup": f"{len(apps)} apps in {len(sizes)} registries, {args.latency * 1000:.0f} ms, "
                        f"{args.chart_kb} KB charts{', TLS' if args.tls else ''}"}, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
