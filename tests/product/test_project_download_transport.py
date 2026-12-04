"""Real loopback transfer interruption, using generated nonmedical images.

TestClient did not stream responses on older supported Starlette releases.
These checks leave an actual TCP response unfinished while the producer still
owns a reader; a small fully buffered response cannot satisfy that assertion.
"""

from contextlib import contextmanager
import hashlib
import io
import random
import socket
import threading
import time

import httpx
from PIL import Image
import pytest
import uvicorn

from capsule_review.app import create_app
from capsule_review.importer import import_sources
from tests.product.test_project_api import normalized_snapshot


def wait_until(check, timeout=8):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = check()
        if last:
            return last
        time.sleep(0.02)
    raise AssertionError(f"Loopback condition did not complete within {timeout}s: {last!r}")


@contextmanager
def loopback(app):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="error", lifespan="on",
        timeout_graceful_shutdown=2,
    ))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        wait_until(lambda: server.started)
        yield port
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()
        assert not thread.is_alive(), "Export ownership prevented a bounded server shutdown"


def generated_study(app):
    # About 27 MiB of incompressible RGB pixels, far below the 512-MiB v1 cap.
    # The deliberately small socket receive window prevents an EOF-before-close
    # false pass even on fast loopback connections.
    rng = random.Random(20261203)
    sources = []
    for index in range(16):
        output = io.BytesIO()
        Image.frombytes("RGB", (768, 768), rng.randbytes(768 * 768 * 3)).save(output, "PNG")
        sources.append((f"generated_{index:04d}.png", output.getvalue()))
    return import_sources(app.state.store, sources, title="Generated TCP transfer fixture",
                          source="Deterministic random RGB pixels; no medical data", synthetic=True)


@pytest.mark.parametrize("stop", ["client_disconnect", "transfer_deadline"])
def test_real_transfer_releases_reader_without_losing_review(tmp_path, stop):
    app = create_app(tmp_path / "workspace")
    study = generated_study(app)
    before = normalized_snapshot(app.state.store, study["id"])
    if stop == "transfer_deadline":
        app.state.project_jobs.transfer_seconds = 2
        app.state.project_jobs.lease_seconds = 4

    with loopback(app) as port, httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
        headers = {"X-Review-Token": client.get("/api/config").json()["token"]}
        started = client.post(f"/api/studies/{study['id']}/project-jobs", headers=headers, json={})
        assert started.status_code == 202, started.text
        job_id = started.json()["id"]
        status_url = f"/api/project-jobs/{job_id}"

        def status():
            response = client.get(status_url, timeout=1)
            assert response.status_code == 200, response.text
            return response.json()

        ready = wait_until(lambda: (value if (value := status())["state"] == "ready" else None), timeout=30)
        assert ready["archive_bytes"] > 16 * 1024 * 1024
        download_url = ready["download_url"]
        assert download_url.startswith("/api/project-jobs/")
        assert headers["X-Review-Token"] not in download_url

        connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        connection.settimeout(5)
        connection.connect(("127.0.0.1", port))
        response_file = None
        try:
            connection.sendall((f"GET {download_url} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                                "Connection: close\r\n\r\n").encode("ascii"))
            response_file = connection.makefile("rb")
            assert response_file.readline().startswith(b"HTTP/1.1 200")
            response_headers = {}
            while (line := response_file.readline()) != b"\r\n":
                assert line
                key, value = line.decode("latin1").split(":", 1)
                response_headers[key.lower()] = value.strip()
            assert int(response_headers["content-length"]) == ready["archive_bytes"]
            wait_until(lambda: status()["active_downloads"] == 1, timeout=2)
            # We have read only headers, and the producer is observably active.
            # Closing now exercises a real unfinished transfer, not a buffered ZIP.
            if stop == "client_disconnect":
                response_file.close()
                response_file = None
                connection.close()
            wait_until(lambda: status()["active_downloads"] == 0, timeout=4)
        finally:
            if response_file is not None:
                response_file.close()
            connection.close()

        if stop == "client_disconnect":
            assert status()["state"] == "ready"
            probe = client.head(download_url)
            assert probe.status_code == 200
            assert not probe.content
            assert int(probe.headers["content-length"]) == ready["archive_bytes"]
            partial = client.get(download_url, headers={"Range": "bytes=0-65535"})
            assert partial.status_code == 206
            assert len(partial.content) == 65536
            assert partial.headers["etag"] == probe.headers["etag"]
            digest = hashlib.sha256()
            delivered = 0
            prefix = bytearray()
            with client.stream("GET", download_url) as retry:
                assert retry.status_code == 200
                assert retry.headers["etag"] == probe.headers["etag"]
                for block in retry.iter_bytes(256 * 1024):
                    digest.update(block)
                    delivered += len(block)
                    if len(prefix) < 65536:
                        prefix.extend(block[:65536 - len(prefix)])
            assert delivered == ready["archive_bytes"]
            assert digest.hexdigest() == ready["sha256"]
            assert bytes(prefix) == partial.content
            wait_until(lambda: status()["active_downloads"] == 0)
            discarded = client.post(status_url + "/discard", headers=headers)
            assert discarded.status_code == 200, discarded.text
            assert status()["state"] == "discarded"
        else:
            # Polling must not renew the original lease. A separate job test
            # verifies unattended cleanup without making any status request.
            wait_until(lambda: status()["state"] == "expired", timeout=4)
        assert client.get(download_url).status_code == 410
        assert normalized_snapshot(app.state.store, study["id"]) == before
