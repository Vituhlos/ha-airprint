"""Experimental subprocess boundary for scanner capture.

Only trusted, statically configured commands. No shell, no request-supplied
command line, no inherited Supervisor token, no output files. This is a
lifecycle boundary, not a privilege sandbox. No real device is wired in.
"""
import math
import os
import selectors
import signal
import subprocess
import threading
import time

from .recovery import JournalError

MAX_IMAGE = 32 * 1024 * 1024
DIAGNOSTIC_LIMIT = 4096
DIAGNOSTIC_CODES = frozenset({
    "connect", "handshake", "xml", "capability", "session", "parameters",
    "start", "status", "dimensions", "image", "abort", "cleanup",
    "decode", "output", "complete", "unknown",
})


class WorkerError(RuntimeError):
    pass


class RecoveryRequired(WorkerError):
    pass


class ProcessCapture:
    def __init__(self, command, *, timeout=45, grace=1, max_bytes=MAX_IMAGE, journal=None, diagnostic=None):
        if not isinstance(command, (list, tuple)) or not command or any(
                not isinstance(arg, str) or not arg or "\x00" in arg for arg in command):
            raise ValueError("Invalid trusted command")
        if not os.path.isabs(command[0]):
            raise ValueError("Executable must be an absolute path")
        if not math.isfinite(timeout) or not 0 < timeout <= 180:
            raise ValueError("Invalid worker deadline")
        if not math.isfinite(grace) or not 0 <= grace <= 5:
            raise ValueError("Invalid termination grace")
        if type(max_bytes) is not int or not 4 <= max_bytes <= MAX_IMAGE:
            raise ValueError("Invalid worker output limit")
        self.command = tuple(command)
        self.timeout = timeout
        self.grace = grace
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._uncertain = threading.Event()
        self.journal = journal
        self.diagnostic = diagnostic
        self.last_diagnostic = None

    @property
    def requires_recovery(self):
        return self._uncertain.is_set() or (
            self.journal is not None and not self._lock.locked() and self.journal.pending
        )

    @staticmethod
    def _signal_group(process, sig):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass

    def _stop(self, process):
        # The child has its own process group. Never signal CUPS or the parent.
        self._signal_group(process, signal.SIGTERM)
        try:
            process.wait(timeout=self.grace)
        except subprocess.TimeoutExpired:
            pass
        # A descendant may still hold the pipe even after the leader exits.
        self._signal_group(process, signal.SIGKILL)
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired as exc:
            raise RecoveryRequired("Worker could not be reaped") from exc

    def __call__(self, cancel):
        if not self._lock.acquire(blocking=False):
            raise WorkerError("Scanner process already active")
        process = None
        lease = None
        diagnostic_data = bytearray()
        self.last_diagnostic = None
        try:
            if self.requires_recovery:
                raise RecoveryRequired("Previous scanner session is uncertain")
            if cancel.is_set():
                raise WorkerError("Cancelled before process start")
            if self.journal is not None:
                try:
                    lease = self.journal.begin()
                except (OSError, JournalError) as exc:
                    self._uncertain.set()
                    raise RecoveryRequired("Persistent scanner ownership unavailable") from exc
            deadline = time.monotonic() + self.timeout
            # Explicitly avoid inheriting service credentials or PYTHONPATH.
            process = subprocess.Popen(
                self.command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE if self.diagnostic else subprocess.DEVNULL, start_new_session=True, close_fds=True,
                env={"PATH":"/usr/bin:/bin", "LANG":"C.UTF-8",
                     "PYTHONDONTWRITEBYTECODE":"1", "PYTHONUNBUFFERED":"1"},
            )
            output = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ, "image")
                if process.stderr is not None:
                    selector.register(process.stderr, selectors.EVENT_READ, "diagnostic")
                while True:
                    if cancel.is_set():
                        raise WorkerError("Scanner process cancelled")
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise WorkerError("Scanner process deadline exceeded")
                    if not selector.get_map():
                        if process.poll() is not None:
                            break
                        cancel.wait(min(0.05, remaining))
                        continue
                    for key, _ in selector.select(min(0.05, remaining)):
                        chunk = os.read(key.fd, 4096 if key.data == "diagnostic"
                                        else min(65536, self.max_bytes + 1 - len(output)))
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        if key.data == "diagnostic":
                            # Keep a rolling tail so late failures survive long scans.
                            diagnostic_data.extend(chunk)
                            if len(diagnostic_data)>DIAGNOSTIC_LIMIT:
                                del diagnostic_data[:-DIAGNOSTIC_LIMIT]
                            continue
                        output.extend(chunk)
                        if len(output) > self.max_bytes:
                            raise WorkerError("Scanner process output exceeds limit")
            if cancel.is_set():
                raise WorkerError("Scanner process cancelled")
            if process.returncode != 0:
                raise WorkerError("Scanner process failed")
            if not output.startswith(bytes.fromhex("ffd8")) or not output.endswith(bytes.fromhex("ffd9")):
                raise WorkerError("Scanner process returned invalid JPEG framing")
            if lease is not None:
                # The trusted worker's exit contract must include remote cleanup.
                lease.complete()
            return bytes(output)
        except BaseException:
            if lease is not None:
                self._uncertain.set()
            if process is not None:
                # A child exit does not prove a physical CHMP session closed.
                # Fail closed; there is deliberately no automatic reset.
                self._uncertain.set()
                self._stop(process)
            raise
        finally:
            if process is not None:
                process.stdout.close()
                if process.stderr is not None:
                    process.stderr.close()
                if self.diagnostic is not None:
                    for line in diagnostic_data.decode("ascii",errors="replace").splitlines():
                        if line.startswith("PBAS_STAGE "):
                            code = line[11:]
                            if code.startswith("failed_") and code[7:] in DIAGNOSTIC_CODES:
                                self.last_diagnostic = code
                            elif code in DIAGNOSTIC_CODES and not (self.last_diagnostic or "").startswith("failed_"):
                                self.last_diagnostic = code
                    if self.last_diagnostic is not None:
                        try:
                            self.diagnostic(self.last_diagnostic)
                        except Exception:
                            pass
            if lease is not None:
                lease.close()
            self._lock.release()
