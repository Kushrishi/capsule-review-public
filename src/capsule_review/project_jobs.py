"""One cancellable project export and its bounded, privately owned download.

The namespace lock serializes directory creation/recovery/removal. A per-job
OS lock stays open for the worker and the artifact's entire lifetime. Recovery
only removes a marked job after acquiring that same lock; age/PID is not proof.
"""
from __future__ import annotations

from contextlib import contextmanager
import errno
import os
import re
import secrets
import shutil
import stat
import threading
import time

import anyio
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse

from .project_package import ProjectCancelled, export_project

LEASE_SECONDS = 600
TRANSFER_SECONDS = 600
MAX_DOWNLOADS = 2
_GUARD = b"capsule-project-jobs-v1\n"
_OWNER = b"capsule-project-export-v1\n"


class JobError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


class _Busy(Exception):
    pass


def _plain(info):
    # Junctions and other Windows reparse points need not be symbolic links.
    return not (getattr(info, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


class _FileLock:
    """Small stdlib-only exclusive lock; never unlink a live lock's inode."""
    def __init__(self, path, *, create=False):
        flags = os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        if create:
            flags |= os.O_CREAT
        try:
            existing = path.lstat()
        except FileNotFoundError:
            existing = None
        if existing and (not stat.S_ISREG(existing.st_mode) or not _plain(existing)):
            raise ValueError("Project ownership path cannot be a link or special file.")
        self.fd = os.open(path, flags, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(self.fd).st_mode) or not _plain(os.fstat(self.fd)):
                raise ValueError("Project ownership path must be a regular file.")
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(self.fd)
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise _Busy from exc
            raise
        except BaseException:
            os.close(self.fd)
            raise

    def content(self):
        os.lseek(self.fd, 0, os.SEEK_SET)
        return os.read(self.fd, 100)

    def initialize(self, content):
        os.lseek(self.fd, 0, os.SEEK_SET)
        os.write(self.fd, content)
        os.ftruncate(self.fd, len(content))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)  # Releases the OS lock, including after process death.
            self.fd = None


def _identity(info):
    return info.st_dev, info.st_ino


def _owned_directory(folder, owner, expected_identity):
    """Bind cleanup to the original directory and its still-locked marker."""
    try:
        directory = folder.lstat()
        marker = (folder / "owner.lock").lstat()
        return (stat.S_ISDIR(directory.st_mode) and _plain(directory)
                and _identity(directory) == expected_identity
                and stat.S_ISREG(marker.st_mode) and _plain(marker)
                and _identity(marker) == _identity(os.fstat(owner.fd))
                and owner.content() == _OWNER + folder.name.encode() + b"\n")
    except OSError:
        return False


class ProjectJobs:
    def __init__(self, store, operation_lock, *, lease_seconds=LEASE_SECONDS,
                 transfer_seconds=TRANSFER_SECONDS):
        self.store, self.operation_lock = store, operation_lock
        self.root = store.root / ".project-jobs"
        self.lease_seconds, self.transfer_seconds = lease_seconds, transfer_seconds
        self.lock = threading.RLock()
        self.job = None
        self.worker = None
        self.timer = None
        self._threads = []
        self.closing = False
        self.cancelled = threading.Event()

    @contextmanager
    def _namespace(self):
        try:
            existing = self.root.lstat()
        except FileNotFoundError:
            existing = None
        if existing and (not stat.S_ISDIR(existing.st_mode) or not _plain(existing)):
            raise ValueError("Project job directory cannot be a link or special file.")
        self.root.mkdir(mode=0o700, exist_ok=True)
        deadline = time.monotonic() + 2
        while True:
            try:
                guard = _FileLock(self.root / ".guard", create=True)
                break
            except _Busy:
                if time.monotonic() >= deadline:
                    raise JobError(409, "Another application is updating project downloads. Try again.")
                time.sleep(.01)
        try:
            contents = guard.content()
            if not contents:
                guard.initialize(_GUARD)
            elif contents != _GUARD:
                raise ValueError("Project job ownership marker is invalid.")
            yield
        finally:
            guard.close()

    def _recover_locked(self):
        live = 0
        for folder in self.root.iterdir():
            if not re.fullmatch(r"[0-9a-f]{32}", folder.name):
                continue
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode) or not _plain(info):
                continue
            marker = folder / "owner.lock"
            try:
                marker_info = marker.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(marker_info.st_mode) or not _plain(marker_info):
                continue
            identity = _identity(info)
            try:
                owner = _FileLock(marker)
            except _Busy:
                live += 1
                continue
            try:
                owned = _owned_directory(folder, owner, identity)
            finally:
                owner.close()
            # The namespace guard remains locked across close + removal. This
            # also permits Windows to remove the now-closed owner.lock file.
            if owned:
                shutil.rmtree(folder)
        return live

    def startup(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                raise RuntimeError("A project export has not stopped.")
            self.closing = False
            if self.root.exists() or self.root.is_symlink():
                with self._namespace():
                    self._recover_locked()

    def _lookup(self, key):
        if not self.job or self.job["id"] != key:
            raise JobError(404, "Project preparation not found. Check the current project operation.")
        return self.job

    def _cleanup(self, job):
        if job["working"] or job["active_downloads"] or job["owner"] is None:
            return
        with self._namespace():
            owned = _owned_directory(job["folder"], job["owner"], job["folder_identity"])
            job["owner"].close()
            job["owner"] = None
            if owned:
                shutil.rmtree(job["folder"])
            else:
                job.update(state="failed", phase="failed",
                           error="Project storage changed. Unrecognized files were preserved.")

    def _schedule_expiry(self, job, delay):
        # Called under self.lock; retain every live thread for shutdown.
        self._threads = [thread for thread in self._threads if thread.is_alive()]
        self.timer = threading.Timer(delay, self._expire, (job["id"],))
        self.timer.name = "capsule-project-expiry"
        try:
            self.timer.start()
            self._threads.append(self.timer)
        except RuntimeError:
            self.timer = None
            job.update(state="failed", phase="failed",
                       error="The prepared download could not be scheduled. Prepare it again.")
            self._cleanup(job)

    def _expire(self, key):
        with self.lock:
            if not self.job or self.job["id"] != key:
                return
            job = self.job
            if job["state"] == "ready":
                remaining = job["expires"] - time.monotonic()
                if remaining > 0:
                    # A Timer may wake before the monotonic deadline. Reader
                    # releases and superseded callbacks must not add timers.
                    if not self.closing and threading.current_thread() is self.timer:
                        self._schedule_expiry(job, remaining)
                    return
                job.update(state="expired", phase="expired")
            if job["state"] in {"expired", "discarded", "cancelled", "failed"}:
                self._cleanup(job)

    def _snapshot(self, job):
        if job["state"] == "ready" and time.monotonic() >= job["expires"]:
            self._expire(job["id"])
        ready = job["state"] == "ready"
        result = {name: job[name] for name in ("id", "study_id", "state", "phase", "completed",
                  "total", "unit", "active_downloads", "filename", "archive_bytes", "sha256", "error")}
        result.update(
            cancel_allowed=job["state"] == "running" and job["phase"] != "publishing",
            elapsed_seconds=round((job["finished"] or time.monotonic()) - job["started"], 2),
            download_url=f"/api/project-jobs/{job['id']}/download" if ready else None,
            expires_in_seconds=max(0, round(job["expires"] - time.monotonic(), 2))
                               if job["expires"] is not None else None,
        )
        return result

    def snapshot(self, key=None):
        with self.lock:
            if key is not None:
                return self._snapshot(self._lookup(key))
            return {"job": self._snapshot(self.job) if self.job else None}

    def start(self, study_id, queue, format_version=1):
        with self.lock:
            if self.closing:
                raise JobError(409, "The application is closing.")
            if self.job:
                self._snapshot(self.job)
                if self.job["working"] or self.job["active_downloads"] or self.job["state"] == "ready":
                    raise JobError(409, "A project is preparing or ready. Finish or discard it before another export.")
                self._cleanup(self.job)
            if not self.operation_lock.acquire(blocking=False):
                raise JobError(409, "Another project operation is running.")
            self._threads = [thread for thread in self._threads if thread.is_alive()]
            owner = folder = job = None
            try:
                with self._namespace():
                    if self._recover_locked():
                        raise JobError(409, "Another application owns a project export. Finish it in that application.")
                    key = secrets.token_hex(16)
                    folder = self.root / key
                    folder.mkdir(mode=0o700)
                    owner = _FileLock(folder / "owner.lock", create=True)
                    owner.initialize(_OWNER + key.encode() + b"\n")
                self.cancelled = threading.Event()
                job = {"id": key, "study_id": study_id, "state": "running", "phase": "snapshot",
                       "completed": 0, "total": None, "unit": None, "active_downloads": 0,
                       "filename": f"review-{study_id[:8]}.capsule-project.zip", "archive_bytes": None,
                       "sha256": None, "error": None, "started": time.monotonic(), "finished": None,
                       "expires": None, "folder": folder, "folder_identity": _identity(folder.lstat()),
                       "owner": owner, "working": True,
                       "cancel": self.cancelled, "stat": None}
                self.job = job
                self.worker = threading.Thread(target=self._run, args=(job, queue, format_version),
                                               name="capsule-project-export", daemon=False)
                self.worker.start()
                self._threads.append(self.worker)
            except BaseException as exc:
                try:
                    if job is not None:
                        job.update(state="failed", phase="failed", working=False,
                                   finished=time.monotonic(), error="The project worker could not start. Try again.")
                        self.worker = None
                        self._cleanup(job)
                    elif owner:
                        with self._namespace():
                            owner.close()
                        # No media work starts before the complete marker/job.
                        # Preserve any unrecognized initialization path.
                finally:
                    self.operation_lock.release()
                if isinstance(exc, RuntimeError):
                    raise JobError(503, "The project worker could not start. Try again.") from exc
                raise
            return self._snapshot(job)

    def _progress(self, update):
        with self.lock:
            job = self.job
            if job["cancel"].is_set():
                raise ProjectCancelled("Project preparation cancelled. The examination is unchanged.")
            job.update(update)

    def _begin_publication(self):
        with self.lock:
            if self.job["cancel"].is_set():
                raise ProjectCancelled("Project preparation cancelled. The examination is unchanged.")
            self.job.update(phase="publishing", completed=0, total=None, unit=None)

    def _run(self, job, queue, format_version):
        archive = job["folder"] / "review.capsule-project.zip"
        try:
            result = export_project(self.store, job["study_id"], archive, queue=queue, format_version=format_version,
                                    progress=self._progress, cancelled=job["cancel"].is_set,
                                    before_publish=self._begin_publication)
            values = {"state": "ready", "phase": "ready", "archive_bytes": result["archive_bytes"],
                      "sha256": result["sha256"], "stat": archive.stat()}
        except ProjectCancelled as exc:
            values = {"state": "cancelled", "phase": "cancelled", "error": str(exc)}
        except (ValueError, LookupError) as exc:
            values = {"state": "failed", "phase": "failed", "error": str(exc)}
        except OSError:
            values = {"state": "failed", "phase": "failed",
                      "error": "The project could not be prepared. Check workspace files and free space."}
        except Exception:
            values = {"state": "failed", "phase": "failed",
                      "error": "Project preparation stopped unexpectedly. Retry after checking the workspace."}
        finally:
            self.operation_lock.release()
        with self.lock:
            job.update(values, working=False, finished=time.monotonic())
            if job["state"] == "ready" and not self.closing:
                job["expires"] = time.monotonic() + self.lease_seconds
                self._schedule_expiry(job, self.lease_seconds)
            else:
                if job["state"] == "ready":
                    job.update(state="discarded", phase="discarded")
                self._cleanup(job)

    def cancel(self, key):
        with self.lock:
            job = self._lookup(key)
            if job["state"] in {"cancelling", "cancelled"}:
                return self._snapshot(job)
            if job["state"] != "running" or job["phase"] == "publishing":
                raise JobError(409, "Preparation can no longer be cancelled. Check its current state.")
            job["cancel"].set()
            job["state"] = "cancelling"
            return self._snapshot(job)

    def discard(self, key):
        with self.lock:
            job = self._lookup(key)
            if job["working"] or job["active_downloads"]:
                raise JobError(409, "Wait for preparation or the active download to stop before discarding.")
            if self.timer:
                self.timer.cancel()
            job.update(state="discarded", phase="discarded")
            self._cleanup(job)
            return self._snapshot(job)

    def _acquire_reader(self, key):
        with self.lock:
            job = self._lookup(key)
            self._snapshot(job)
            if job["state"] in {"expired", "discarded"}:
                raise JobError(410, "This prepared download has expired or was discarded. Prepare the project again.")
            if self.closing or job["state"] != "ready" or job["active_downloads"] >= MAX_DOWNLOADS:
                raise JobError(409, "The project is not available for another download yet.")
            path = job["folder"] / "review.capsule-project.zip"
            try:
                if not _owned_directory(job["folder"], job["owner"], job["folder_identity"]):
                    raise OSError("Prepared artifact ownership changed")
                current = path.lstat()
                fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
                if not stat.S_ISREG(current.st_mode) or not _plain(current) or any(
                        getattr(current, k) != getattr(job["stat"], k) for k in fields):
                    raise OSError("Prepared artifact changed")
            except OSError as exc:
                job.update(state="failed", phase="failed", error="The prepared project changed. Prepare it again.")
                self._cleanup(job)
                raise JobError(409, job["error"]) from exc
            job["active_downloads"] += 1
            return job

    def _release_reader(self, job):
        with self.lock:
            job["active_downloads"] -= 1
            if self.closing and job["state"] == "ready":
                job.update(state="discarded", phase="discarded")
            self._expire(job["id"])

    def download(self, key):
        with self.lock:
            job = self._lookup(key)
            self._snapshot(job)
            if job["state"] in {"expired", "discarded"}:
                raise JobError(410, "This prepared download has expired or was discarded. Prepare it again.")
            if job["state"] != "ready":
                raise JobError(409, "The project is not ready to download.")
            return ProjectDownload(self, key, job["folder"] / "review.capsule-project.zip",
                                   filename=job["filename"], stat_result=job["stat"])

    def shutdown(self, timeout=4):
        deadline = time.monotonic() + timeout
        with self.lock:
            self.closing = True
            for thread in self._threads:
                if isinstance(thread, threading.Timer):
                    thread.cancel()
            if self.job and self.job["working"] and self.job["phase"] != "publishing":
                self.job["cancel"].set()
                self.job["state"] = "cancelling"
            # Retain even a previous cancelled timer/finishing worker until
            # its actual thread exits; replacement never loses shutdown ownership.
            threads = tuple(self._threads)
        for thread in threads:
            if thread and thread is not threading.current_thread():
                thread.join(max(0, deadline - time.monotonic()))
        with self.lock:
            stopped = all(not thread or not thread.is_alive() for thread in threads)
            if self.job and stopped and not self.job["active_downloads"]:
                if self.job["state"] == "ready":
                    self.job.update(state="discarded", phase="discarded")
                self._cleanup(self.job)
            return stopped and (not self.job or not self.job["active_downloads"])


class ProjectDownload(FileResponse):
    """Own the artifact through HEAD, ranges, errors, disconnect and timeout."""
    def __init__(self, jobs, key, path, **kwargs):
        self.jobs, self.key = jobs, key
        super().__init__(path, media_type="application/zip", **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            job = self.jobs._acquire_reader(self.key)
        except JobError as exc:
            await JSONResponse({"detail": exc.message}, exc.status)(scope, receive, send)
            return
        disconnected = False
        response_started = False
        # The adapter supplies ASGI 2.4 closed-send behavior and is the sole
        # consumer of the original receive. This keeps both Starlette 1.6
        # (no FileResponse listener) and 1.10 (conditional listener) safe.
        # Disable offloaded pathsend: the response must own each file read.
        inner = dict(scope, asgi={**scope.get("asgi", {}), "spec_version": "2.4"},
                     extensions={k: v for k, v in scope.get("extensions", {}).items()
                                 if k != "http.response.pathsend"})

        async def inner_receive():
            await anyio.sleep_forever()  # Never compete for the original receive.

        async def checked_send(message):
            nonlocal disconnected, response_started
            if disconnected:
                raise OSError("Download disconnected")
            if message["type"] == "http.response.start":
                response_started = True
            try:
                await send(message)
            except OSError:
                disconnected = True
                raise

        try:
            with anyio.move_on_after(self.jobs.transfer_seconds) as deadline:
                async with anyio.create_task_group() as group:
                    async def stream():
                        try:
                            await super(ProjectDownload, self).__call__(inner, inner_receive, checked_send)
                        except ClientDisconnect:
                            pass
                        except OSError:
                            if not disconnected:
                                raise
                        finally:
                            group.cancel_scope.cancel()
                    group.start_soon(stream)
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            disconnected = True
                            group.cancel_scope.cancel()
                            break
        finally:
            self.jobs._release_reader(job)
        if deadline.cancel_called and not response_started and not disconnected:
            await JSONResponse({"detail": "Project download timed out. Try again."},
                               504)(scope, receive, send)
