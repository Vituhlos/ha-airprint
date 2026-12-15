"""Conservative persistent scanner ownership marker (Linux).

The configured directory must already exist, be private, and be on durable
local storage. One stable identifier per physical scanner is required.
No scan data, host credentials or document metadata are stored.
There is intentionally no automatic or remotely accessible reset.
"""
import os
import re
import stat


class JournalError(RuntimeError):
    pass


class RecoveryJournal:
    def __init__(self, directory, device_id):
        if not isinstance(device_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", device_id):
            raise ValueError("Invalid stable scanner identifier")
        self.directory = os.fspath(directory)
        if not os.path.isabs(self.directory):
            raise ValueError("Recovery directory must be absolute")
        self.name = device_id + ".pending"

    def _open(self):
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise JournalError("Recovery directory must be owned by the worker and mode 0700")
            return fd
        except BaseException:
            os.close(fd)
            raise

    @property
    def pending(self):
        try:
            fd = self._open()
            try:
                os.stat(self.name, dir_fd=fd, follow_symlinks=False)
                return True
            except FileNotFoundError:
                return False
            finally:
                os.close(fd)
        except (OSError, JournalError):
            return True

    def begin(self):
        """Exclusive, durable marker before any device command can be sent."""
        fd = self._open()
        try:
            try:
                marker = os.open(self.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 0o600, dir_fd=fd)
            except FileExistsError as exc:
                raise JournalError("Scanner ownership already pending") from exc
            try:
                # The existence of even an empty or damaged marker blocks work.
                os.fsync(marker)
            finally:
                os.close(marker)
            os.fsync(fd)
            return Lease(fd, self.name)
        except BaseException:
            os.close(fd)
            raise


class Lease:
    def __init__(self, fd, name):
        self.fd = fd
        self.name = name
        self.completed = False

    def complete(self):
        """Called only after the trusted backend confirms clean completion."""
        if self.fd is None or self.completed:
            raise JournalError("Lease closed or already completed")
        os.unlink(self.name, dir_fd=self.fd)
        try:
            os.fsync(self.fd)
            self.completed = True
        except OSError:
            # If durability is uncertain, make a best-effort fail-closed marker.
            try:
                marker = os.open(self.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                                 0o600, dir_fd=self.fd)
                os.close(marker)
                os.fsync(self.fd)
            except OSError:
                pass
            raise

    def close(self):
        # Never clear the marker implicitly on error or process exit.
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
