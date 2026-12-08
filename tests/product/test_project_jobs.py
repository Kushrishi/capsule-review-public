"""Generated-only export lifecycle, ownership and ASGI transport boundaries."""
import errno
import hashlib
import multiprocessing as mp
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
from types import SimpleNamespace

import anyio
import httpx
import pytest

from capsule_review import project_jobs, project_package
from capsule_review.project_jobs import JobError, ProjectJobs
from capsule_review.project_package import ProjectCancelled
from capsule_review.store import Store
from tests.product.test_project_api import normalized_snapshot, seed_project, workspace_identity


def wait_for(check, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.01)
    raise AssertionError("Generated export did not reach its expected state")


def started(client, headers, study_id, queue=None):
    response = client.post(f"/api/studies/{study_id}/project-jobs", headers=headers, json={"queue": queue})
    assert response.status_code == 202, response.text
    return response.json()["id"]


def state(client, key, expected):
    def checked():
        response = client.get(f"/api/project-jobs/{key}")
        assert response.status_code == 200, response.text
        value = response.json()
        return value if value["state"] == expected else None
    return wait_for(checked)


@pytest.mark.parametrize("phase", ["writing", "hashing", "verifying"])
def test_real_progress_cancel_cleanup_and_retry(app, client, headers, study, monkeypatch, phase):
    original = workspace_identity(app.state.store)
    entered, release = threading.Event(), threading.Event()
    real_export = project_jobs.export_project

    def gated(*args, progress, cancelled, **kwargs):
        def report(update):
            progress(update)
            if update["phase"] == phase and update["completed"] > 0 and not entered.is_set():
                entered.set()
                while not release.wait(.01):
                    if cancelled():
                        raise ProjectCancelled("Generated cancellation barrier")
        return real_export(*args, progress=report, cancelled=cancelled, **kwargs)

    monkeypatch.setattr(project_jobs, "export_project", gated)
    key = started(client, headers, study["id"])
    try:
        assert entered.wait(5)
        current = client.get(f"/api/project-jobs/{key}").json()
        assert current["phase"] == phase and current["completed"] > 0
        assert current["completed"] <= current["total"]
        assert current["unit"] == ("bytes" if phase == "hashing" else "images")
        assert current["cancel_allowed"] and current["download_url"] is None
        folder = app.state.project_jobs.job["folder"]
        assert client.post(f"/api/project-jobs/{key}/cancel", headers=headers).status_code == 202
        assert state(client, key, "cancelled")["download_url"] is None
        assert client.post(f"/api/project-jobs/{key}/cancel", headers=headers).status_code == 202
        assert not folder.exists()
        assert workspace_identity(app.state.store) == original
    finally:
        release.set()
    monkeypatch.setattr(project_jobs, "export_project", real_export)
    next_key = started(client, headers, study["id"])
    assert state(client, next_key, "ready")["archive_bytes"] > 0
    assert client.post(f"/api/project-jobs/{key}/cancel", headers=headers).status_code == 404


@pytest.mark.parametrize("winner", ["cancel", "publication"])
def test_cancellation_and_publication_have_one_boundary(app, client, headers, study, monkeypatch, winner):
    original = workspace_identity(app.state.store)
    entered, release = threading.Event(), threading.Event()
    real_export = project_jobs.export_project

    def gated(*args, before_publish, **kwargs):
        def boundary():
            if winner == "publication":
                before_publish()
            entered.set()
            assert release.wait(5)
            if winner == "cancel":
                before_publish()
        return real_export(*args, before_publish=boundary, **kwargs)

    monkeypatch.setattr(project_jobs, "export_project", gated)
    key = started(client, headers, study["id"])
    try:
        assert entered.wait(5)
        response = client.post(f"/api/project-jobs/{key}/cancel", headers=headers)
        assert response.status_code == (202 if winner == "cancel" else 409)
        if winner == "publication":
            snapshot = client.get(f"/api/project-jobs/{key}").json()
            assert snapshot["phase"] == "publishing" and not snapshot["cancel_allowed"]
    finally:
        release.set()
    done = state(client, key, "cancelled" if winner == "cancel" else "ready")
    assert bool(done["download_url"]) == (winner == "publication")
    assert workspace_identity(app.state.store) == original


@pytest.mark.parametrize("failure", ["verification", "publication", "space"])
def test_failed_preparation_never_exposes_or_leaks_an_archive(app, client, headers, study, monkeypatch, failure):
    original = workspace_identity(app.state.store)

    def failed(*args, **kwargs):
        if failure == "verification":
            raise ValueError("Generated invalid archive")
        raise OSError(errno.ENOSPC, "Generated unavailable space")

    if failure == "publication":
        monkeypatch.setattr(project_package.os, "link", failed)
    else:
        monkeypatch.setattr(project_package, "inspect_project" if failure == "verification" else "_require_space", failed)
    key = started(client, headers, study["id"])
    result = state(client, key, "failed")
    assert result["download_url"] is None and result["error"]
    assert not app.state.project_jobs.job["folder"].exists()
    assert workspace_identity(app.state.store) == original
    assert client.get(f"/api/project-jobs/{key}/download").status_code == 409


def test_complete_state_download_is_immutable_and_supports_head_ranges_retry(app, client, headers, tmp_path):
    study, headers, queue = seed_project(client, app.state.store)
    before = normalized_snapshot(app.state.store, study["id"])
    key = started(client, headers, study["id"], queue)
    ready = state(client, key, "ready")
    url = ready["download_url"]
    assert headers["X-Review-Token"] not in url and "?" not in url
    assert client.get("/api/project-jobs").json()["job"]["id"] == key
    first = client.get(url)
    assert first.status_code == 200
    assert len(first.content) == ready["archive_bytes"]
    assert hashlib.sha256(first.content).hexdigest() == ready["sha256"]
    head = client.head(url)
    assert head.status_code == 200 and not head.content
    assert head.headers["etag"] == first.headers["etag"]
    assert client.get(url, headers={"Range": "bytes=0-31"}).content == first.content[:32]
    assert client.get(url, headers={"Range": "bytes=-16"}).content == first.content[-16:]
    fallback = client.get(url, headers={"Range": "bytes=0-15", "If-Range": '"different"'})
    assert fallback.status_code == 200 and fallback.content == first.content
    assert client.get(url, headers={"Range": "bytes=999999999-"}).status_code == 416
    assert client.get(url, headers={"Range": "broken"}).status_code == 400
    assert client.get(url).content == first.content
    assert client.get(f"/api/project-jobs/{key}").json()["active_downloads"] == 0
    archive = tmp_path / "generated.zip"
    archive.write_bytes(first.content)
    target = Store(tmp_path / "restored")
    restored = project_package.import_project(target, archive, ready["sha256"])
    assert normalized_snapshot(target, restored["study"]["id"]) == before
    assert normalized_snapshot(app.state.store, study["id"]) == before


def test_unattended_expiry_does_not_need_status_polling(app, client, headers, study):
    jobs = app.state.project_jobs
    jobs.lease_seconds = .35
    key = started(client, headers, study["id"])
    ready = state(client, key, "ready")
    folder = jobs.job["folder"]
    assert folder.exists()
    # No HTTP or manager snapshot calls until the directory is already gone.
    wait_for(lambda: not folder.exists(), timeout=3)
    assert client.get(f"/api/project-jobs/{key}").json()["state"] == "expired"
    assert client.get(ready["download_url"]).status_code == 410


@pytest.fixture
def controlled_expiry(monkeypatch):
    """Real timer threads, deterministic wake-ups and only the manager's clock."""
    clock = SimpleNamespace(now=1000.)
    monkeypatch.setattr(project_jobs, "time", SimpleNamespace(
        monotonic=lambda: clock.now, sleep=time.sleep))
    timers = []

    class ControlledTimer(threading.Timer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.trigger = threading.Event()
            timers.append(self)

        def run(self):
            try:
                while not self.trigger.wait(.01):
                    if self.finished.is_set():
                        return
                if not self.finished.is_set():
                    self.function(*self.args, **self.kwargs)
            finally:
                self.finished.set()

    monkeypatch.setattr(threading, "Timer", ControlledTimer)
    return clock, timers


def fire_expiry(timer):
    timer.trigger.set()
    timer.join(3)
    assert not timer.is_alive(), "Controlled expiry callback did not finish"


@pytest.mark.parametrize("active_reader", [False, True])
def test_early_timer_rearms_original_deadline_without_polling(
        app, client, headers, study, controlled_expiry, active_reader):
    clock, timers = controlled_expiry
    jobs = app.state.project_jobs
    original = workspace_identity(app.state.store)
    key = started(client, headers, study["id"])
    state(client, key, "ready")
    job, first = jobs.job, jobs.timer
    deadline, folder = job["expires"], job["folder"]
    held = jobs._acquire_reader(key) if active_reader else None
    try:
        # Ordinary early reader completion must not create extra expiry timers.
        for _ in range(3):
            jobs._release_reader(jobs._acquire_reader(key))
        assert timers == [first] and jobs.timer is first
        clock.now = deadline - .25
        fire_expiry(first)
        assert len(timers) == 2 and jobs.timer is timers[1]
        assert timers[1].interval == .25 and job["expires"] == deadline
        assert job["state"] == "ready" and folder.exists()
        clock.now = deadline - .125
        fire_expiry(timers[1])
        assert len(timers) == 3 and timers[2].interval == .125
        assert first not in jobs._threads and timers[2] in jobs._threads
        assert job["expires"] == deadline
        # No snapshot/HTTP call drives expiry or cleanup at the real deadline.
        clock.now = deadline
        fire_expiry(timers[2])
        assert job["state"] == "expired" and job["expires"] == deadline
        assert folder.exists() is active_reader
        with pytest.raises(JobError) as rejected:
            jobs._acquire_reader(key)
        assert rejected.value.status == 410
    finally:
        if held is not None:
            jobs._release_reader(held)
    assert not folder.exists()
    assert workspace_identity(app.state.store) == original


@pytest.mark.parametrize("active_reader", [False, True])
def test_early_timer_rearm_start_failure_revokes_download_safely(
        app, client, headers, study, monkeypatch, controlled_expiry, active_reader):
    clock, timers = controlled_expiry
    jobs = app.state.project_jobs
    key = started(client, headers, study["id"])
    state(client, key, "ready")
    job, first = jobs.job, jobs.timer
    deadline, folder = job["expires"], job["folder"]
    held = jobs._acquire_reader(key) if active_reader else None
    original_start = threading.Thread.start

    def fail_rearm(thread):
        if thread.name == "capsule-project-expiry":
            raise RuntimeError("Generated replacement timer startup failure")
        return original_start(thread)

    try:
        with monkeypatch.context() as scoped:
            scoped.setattr(threading.Thread, "start", fail_rearm)
            clock.now = deadline - .25
            fire_expiry(first)
        assert job["state"] == "failed" and job["expires"] == deadline
        assert jobs.timer is None and timers[1] not in jobs._threads
        assert folder.exists() is active_reader
        with pytest.raises(JobError) as rejected:
            jobs._acquire_reader(key)
        assert rejected.value.status == 409
    finally:
        if held is not None:
            jobs._release_reader(held)
    assert not folder.exists()
    next_key = started(client, headers, study["id"])
    assert state(client, next_key, "ready")["download_url"]
    assert jobs.shutdown(), "An unstarted replacement timer must never be joined"


@pytest.mark.parametrize("action", ["shutdown", "replacement"])
def test_inflight_early_callback_respects_shutdown_or_replacement(
        app, client, headers, study, monkeypatch, controlled_expiry, action):
    clock, timers = controlled_expiry
    jobs = app.state.project_jobs
    entered, release, stopped = threading.Event(), threading.Event(), threading.Event()
    real_expire = jobs._expire

    def gated_expire(key):
        entered.set()
        assert release.wait(5)
        real_expire(key)

    monkeypatch.setattr(jobs, "_expire", gated_expire)
    key = started(client, headers, study["id"])
    state(client, key, "ready")
    first, folder = jobs.timer, jobs.job["folder"]
    clock.now = jobs.job["expires"] - .25
    first.trigger.set()
    assert entered.wait(3)
    shutdown_thread = None
    try:
        if action == "shutdown":
            def close():
                assert jobs.shutdown()
                stopped.set()
            shutdown_thread = threading.Thread(target=close)
            shutdown_thread.start()
            wait_for(lambda: jobs.closing)
            assert first in jobs._threads and not stopped.is_set()
        else:
            jobs.discard(key)
            next_key = jobs.start(study["id"], None)["id"]
            state(client, next_key, "ready")
            assert first in jobs._threads and first.is_alive()
        release.set()
        first.join(3)
        assert not first.is_alive()
        if shutdown_thread:
            shutdown_thread.join(3)
            assert stopped.is_set() and len(timers) == 1
        else:
            assert len(timers) == 2 and jobs.timer is timers[1]
            assert jobs.job["id"] == next_key and jobs.job["state"] == "ready"
        assert not folder.exists()
    finally:
        release.set()
        if shutdown_thread:
            shutdown_thread.join(3)


def test_expiry_revokes_new_readers_but_keeps_an_active_artifact(app, client, headers, study):
    jobs = app.state.project_jobs
    jobs.lease_seconds = .35
    key = started(client, headers, study["id"])
    ready = state(client, key, "ready")
    held = jobs._acquire_reader(key)
    folder = held["folder"]
    try:
        assert client.post(f"/api/project-jobs/{key}/discard", headers=headers).status_code == 409
        wait_for(lambda: jobs.job["state"] == "expired", timeout=3)
        assert folder.exists()
        assert client.get(ready["download_url"]).status_code == 410
    finally:
        jobs._release_reader(held)
    assert not folder.exists()


def test_reader_limit_does_not_consume_the_prepared_artifact(app, client, headers, study):
    jobs = app.state.project_jobs
    key = started(client, headers, study["id"])
    ready = state(client, key, "ready")
    first = jobs._acquire_reader(key)
    second = jobs._acquire_reader(key)
    try:
        assert client.get(ready["download_url"]).status_code == 409
        assert jobs.snapshot(key)["active_downloads"] == 2
    finally:
        jobs._release_reader(first)
        jobs._release_reader(second)
    assert client.get(ready["download_url"]).status_code == 200
    assert jobs.snapshot(key)["active_downloads"] == 0


@pytest.mark.parametrize("stop", ["disconnect", "send_error", "timeout"])
@pytest.mark.parametrize("asgi_version", ["2.0", "2.4"])
def test_asgi_reader_release_with_single_receive_and_no_offload(app, client, headers, study, stop, asgi_version, monkeypatch):
    jobs = app.state.project_jobs
    key = started(client, headers, study["id"])
    state(client, key, "ready")
    messages = []

    async def transfer():
        body = anyio.Event()
        receiving = False

        async def receive():
            nonlocal receiving
            assert not receiving, "Only one task may read the original receive"
            receiving = True
            try:
                if stop == "disconnect":
                    await body.wait()
                    return {"type": "http.disconnect"}
                await anyio.sleep_forever()
            finally:
                receiving = False

        async def send(message):
            messages.append(message["type"])
            assert message["type"] != "http.response.pathsend"
            if message["type"] == "http.response.body" and message.get("body"):
                body.set()
                if stop == "send_error":
                    raise OSError("Generated closed transport")
                await anyio.sleep_forever()

        await jobs.download(key)({"type": "http", "method": "GET", "headers": [],
                                 "asgi": {"version": "3.0", "spec_version": asgi_version},
                                 "extensions": {"http.response.pathsend": {}}}, receive, send)

    # Shorten only the fault-injected transfer, not the ordinary HTTP retry.
    with monkeypatch.context() as scoped:
        scoped.setattr(jobs, "transfer_seconds", .5)
        anyio.run(transfer)
    assert messages.count("http.response.start") == 1
    assert "http.response.body" in messages
    result = client.get(f"/api/project-jobs/{key}").json()
    assert result["state"] == "ready" and result["active_downloads"] == 0
    assert client.get(result["download_url"]).status_code == 200


def test_download_deadline_before_headers_is_retryable(app, client, headers, study, monkeypatch):
    jobs = app.state.project_jobs
    key = started(client, headers, study["id"])
    ready = state(client, key, "ready")

    async def blocked_response(self, scope, receive, send):
        await anyio.sleep_forever()

    with monkeypatch.context() as scoped:
        scoped.setattr(jobs, "transfer_seconds", .08)
        scoped.setattr(project_jobs.FileResponse, "__call__", blocked_response)
        response = client.get(ready["download_url"])
        assert response.status_code == 504
        assert response.json()["detail"] == "Project download timed out. Try again."

    result = client.get(f"/api/project-jobs/{key}").json()
    assert result["state"] == "ready" and result["active_downloads"] == 0
    retry = client.get(result["download_url"])
    assert retry.status_code == 200
    assert hashlib.sha256(retry.content).hexdigest() == ready["sha256"]
    assert jobs.snapshot(key)["active_downloads"] == 0


def test_worker_and_expiry_start_failures_are_recoverable(app, client, headers, study, monkeypatch):
    original_start = threading.Thread.start

    def fail_worker(thread):
        if thread.name == "capsule-project-export":
            raise RuntimeError("Generated thread startup failure")
        return original_start(thread)

    with monkeypatch.context() as scoped:
        scoped.setattr(threading.Thread, "start", fail_worker)
        response = client.post(f"/api/studies/{study['id']}/project-jobs", headers=headers, json={})
        assert response.status_code == 503
    assert app.state.project_jobs.snapshot()["job"]["state"] == "failed"

    def fail_expiry(thread):
        if thread.name == "capsule-project-expiry":
            raise RuntimeError("Generated timer startup failure")
        return original_start(thread)

    with monkeypatch.context() as scoped:
        scoped.setattr(threading.Thread, "start", fail_expiry)
        key = started(client, headers, study["id"])
        assert state(client, key, "failed")["download_url"] is None
        assert not app.state.project_jobs.job["folder"].exists()
    key = started(client, headers, study["id"])
    assert state(client, key, "ready")["download_url"]


def test_worker_start_and_cleanup_failure_do_not_leak_project_operation_lock(app, client, headers, study, monkeypatch):
    original_start = threading.Thread.start

    def fail_worker(thread):
        if thread.name == "capsule-project-export":
            raise RuntimeError("Generated thread startup failure")
        return original_start(thread)

    def fail_cleanup(*args, **kwargs):
        raise PermissionError("Generated cleanup permission failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(threading.Thread, "start", fail_worker)
        scoped.setattr(project_jobs.shutil, "rmtree", fail_cleanup)
        response = client.post(f"/api/studies/{study['id']}/project-jobs", headers=headers, json={})
        assert response.status_code == 422
    # Once permissions recover, the ordinary endpoint can recover marked
    # staging and start another job; a leaked operation lock would return 409.
    key = started(client, headers, study["id"])
    assert state(client, key, "ready")["download_url"]


@pytest.mark.parametrize("action", ["discard", "download"])
def test_replaced_job_directory_is_preserved(app, client, headers, study, tmp_path, action):
    key = started(client, headers, study["id"])
    state(client, key, "ready")
    folder = app.state.project_jobs.job["folder"]
    moved = tmp_path / "moved-original"
    try:
        folder.rename(moved)
    except PermissionError:
        if os.name != "nt":
            raise
        # Some Windows filesystems deny renaming a directory with an open
        # owner lock. That prevents replacement before our identity check.
        assert folder.is_dir() and not moved.exists()
        assert client.get(f"/api/project-jobs/{key}/download").status_code == 200
        return
    folder.mkdir()
    sentinel = folder / "unmarked-neighbor.txt"
    sentinel.write_text("Preserve this unrelated replacement")
    if action == "discard":
        response = client.post(f"/api/project-jobs/{key}/discard", headers=headers)
        assert response.status_code == 200
    else:
        # Even the exact archive inode cannot grant ownership of its replacement
        # parent directory. Do not serve or remove that unmarked neighbor.
        os.link(moved / "review.capsule-project.zip", folder / "review.capsule-project.zip")
        response = client.get(f"/api/project-jobs/{key}/download")
        assert response.status_code == 409
    assert client.get(f"/api/project-jobs/{key}").json()["state"] == "failed"
    assert sentinel.read_text() == "Preserve this unrelated replacement"
    assert (moved / "review.capsule-project.zip").exists()


def _active_export_process(root, study_id, connection):
    jobs = ProjectJobs(Store(Path(root)), threading.Lock())
    jobs.startup()
    real_export = project_jobs.export_project

    def gated(*args, progress, cancelled, **kwargs):
        def report(update):
            progress(update)
            if update["phase"] == "writing" and update["completed"] == 1:
                connection.send(str(jobs.job["folder"]))
                while True:
                    time.sleep(.05)
        return real_export(*args, progress=report, cancelled=cancelled, **kwargs)

    project_jobs.export_project = gated
    jobs.start(study_id, None)
    threading.Event().wait()


def test_live_owner_and_killed_active_export_recovery_preserve_neighbors(app, client, headers, study):
    original = workspace_identity(app.state.store)
    context = mp.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(target=_active_export_process,
                              args=(str(app.state.store.root), study["id"], child))
    process.start()
    child.close()
    other = ProjectJobs(app.state.store, threading.Lock())
    try:
        assert parent.poll(10)
        folder = Path(parent.recv())
        unmarked = other.root / ("b" * 32)
        unmarked.mkdir()
        (unmarked / "sentinel").write_text("Keep")
        other.startup()
        assert folder.exists(), "Recovery must not delete a live owner's files"
        with pytest.raises(JobError) as busy:
            other.start(study["id"], None)
        assert busy.value.status == 409
        process.kill()
        process.join(5)
        assert not process.is_alive()
        other.startup()
        assert not folder.exists()
        assert (unmarked / "sentinel").read_text() == "Keep"
        assert workspace_identity(app.state.store) == original
        key = started(client, headers, study["id"])
        assert state(client, key, "ready")["download_url"]
    finally:
        if process.is_alive():
            process.kill()
        process.join(5)
        parent.close()
        other.shutdown()


@pytest.mark.skipif(os.name != "nt", reason="Windows junction/reparse-point qualification")
def test_windows_junction_namespace_and_job_neighbor_are_preserved(app, client, headers, study, tmp_path):
    jobs = app.state.project_jobs
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sentinel").write_text("Keep outside files")
    junction = jobs.root
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    try:
        with pytest.raises(ValueError, match="link"):
            jobs.startup()
        assert (outside / "sentinel").exists()
    finally:
        os.rmdir(junction)
    jobs.root.mkdir()
    junction = jobs.root / ("c" * 32)
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    try:
        jobs.startup()
        assert (outside / "sentinel").read_text() == "Keep outside files"
    finally:
        os.rmdir(junction)


def test_symlink_owner_and_unmarked_directory_are_not_recovered(app, tmp_path):
    jobs = app.state.project_jobs
    jobs.root.mkdir()
    key = "d" * 32
    folder = jobs.root / key
    folder.mkdir()
    outside = tmp_path / "outside-marker"
    outside.write_bytes(project_jobs._OWNER + key.encode() + b"\n")
    try:
        (folder / "owner.lock").symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"Host does not permit a generated symlink: {exc}")
    sentinel = folder / "sentinel"
    sentinel.write_text("Keep")
    jobs.startup()
    assert sentinel.read_text() == "Keep" and outside.exists()


def _desktop_with_export_barrier(connection, root, ticket, entered, released):
    from capsule_review.desktop import _serve
    real_export = project_jobs.export_project

    def gated(*args, progress, cancelled, **kwargs):
        def report(update):
            progress(update)
            if update["phase"] == "writing" and update["completed"] == 1:
                Path(entered).write_text("Worker is writing")
                while not Path(released).exists():
                    time.sleep(.01)
                if cancelled():
                    raise ProjectCancelled("Generated shutdown barrier")
        return real_export(*args, progress=report, cancelled=cancelled, **kwargs)

    project_jobs.export_project = gated
    _serve(connection, root, ticket)


def test_desktop_retains_workspace_lock_until_export_thread_stops(app, study, tmp_path):
    filelock = pytest.importorskip("filelock")
    pytest.importorskip("platformdirs")
    context = mp.get_context("spawn")
    parent, child = context.Pipe()
    entered, released = tmp_path / "entered", tmp_path / "released"
    ticket = secrets.token_urlsafe(32)
    process = context.Process(target=_desktop_with_export_barrier, args=(
        child, str(app.state.store.root), ticket, str(entered), str(released)))
    process.start()
    child.close()
    try:
        assert parent.poll(10)
        kind, port = parent.recv()
        assert kind == "ready"
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False) as client:
            assert client.get(f"/desktop-session?ticket={ticket}").status_code == 303
            headers = {"X-Review-Token": client.get("/api/config").json()["token"]}
            started(client, headers, study["id"])
            wait_for(entered.exists)
            parent.close()  # Request actual desktop-supervisor shutdown by EOF.
            wait_for(lambda: client.get("/api/project-jobs").json()["job"]["state"] == "cancelling")
            with pytest.raises(filelock.Timeout):
                with filelock.FileLock(app.state.store.root / ".desktop.lock", timeout=0):
                    pass
            released.write_text("Allow cancellation to finish")
        process.join(8)
        assert not process.is_alive() and process.exitcode == 0
        with filelock.FileLock(app.state.store.root / ".desktop.lock", timeout=0):
            pass
        assert not [p for p in (app.state.store.root / ".project-jobs").iterdir() if p.is_dir()]
    finally:
        released.write_text("Release on test failure")
        parent.close()
        if process.is_alive():
            process.kill()
        process.join(5)
