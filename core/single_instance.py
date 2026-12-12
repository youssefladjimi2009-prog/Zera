"""Single-instance IPC for the Zera desktop application.

The primary process owns a per-user local socket for its entire lifetime.
Secondary launches request that the primary window be restored and then exit.
A failed listen is not proof of a stale socket: probe the endpoint before
removing it, otherwise a secondary launch can unlink the live primary endpoint.
"""

from __future__ import annotations

import ctypes
import hashlib
import sys
import time
from pathlib import Path

from core import qt as _qt_binding  # noqa: F401

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance(QObject):
    show_requested = pyqtSignal()

    def __init__(
        self,
        app_id: str = "jarvis-desktop",
        *,
        include_working_directory: bool = True,
    ) -> None:
        super().__init__()
        identity_parts = [app_id, str(Path(sys.executable).resolve())]
        if include_working_directory:
            identity_parts.append(str(Path.cwd().resolve()))
        identity = ":".join(identity_parts)
        digest = hashlib.sha256(identity.casefold().encode("utf-8")).hexdigest()[:24]
        prefix = "zera" if app_id.casefold().startswith("zera") else "jarvis"
        self.server_name = f"{prefix}-{digest}"
        self.server = None
        self._mutex_handle = None
        self._kernel32 = None

        # Windows named pipes can accept multiple QLocalServer instances with
        # the same name. A per-user-session mutex is the actual single-instance
        # lock; the local server carries the show-window request.
        if sys.platform == "win32":
            self._claim_windows_mutex()
            if not self.is_primary:
                return

        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._accept_connections)

        self.is_primary = self.server.listen(self.server_name)
        if self.is_primary:
            return

        # Another process may already own this endpoint. Never remove it until
        # a client probe confirms that no server is listening there.
        if self._primary_is_reachable(timeout_ms=500):
            return

        # The endpoint is stale (for example, after a forced process kill).
        QLocalServer.removeServer(self.server_name)
        self.is_primary = self.server.listen(self.server_name)

        # Close the race where another process claims the endpoint between
        # the probe/removal and our second listen attempt.
        if not self.is_primary and self._primary_is_reachable(timeout_ms=500):
            return

    def _claim_windows_mutex(self) -> None:
        """Use a named mutex to serialize Windows launches before IPC starts."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
        create_mutex.restype = ctypes.c_void_p
        ctypes.set_last_error(0)
        handle = create_mutex(None, False, f"Local\\{self.server_name}")
        if not handle:
            error = ctypes.get_last_error()
            raise OSError(error, "Could not create Zera's single-instance mutex")
        self._kernel32 = kernel32
        self._mutex_handle = handle
        self.is_primary = ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS

    def _primary_is_reachable(self, timeout_ms: int) -> bool:
        probe = QLocalSocket()
        probe.connectToServer(self.server_name)
        connected = probe.waitForConnected(timeout_ms)
        probe.abort()
        return connected

    def notify_primary(self, timeout_ms: int = 1200) -> bool:
        deadline = time.monotonic() + max(1, timeout_ms) / 1000
        while True:
            remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
            socket = QLocalSocket()
            socket.connectToServer(self.server_name)
            if socket.waitForConnected(min(250, remaining_ms)):
                socket.write(b"SHOW\n")
                if socket.waitForBytesWritten(min(500, remaining_ms)):
                    socket.disconnectFromServer()
                    return True
                socket.abort()
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _accept_connections(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket is None:
                continue
            socket.readyRead.connect(lambda s=socket: self._read_request(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                self._read_request(socket)

    def _read_request(self, socket: QLocalSocket) -> None:
        payload = bytes(socket.readAll()).decode("utf-8", errors="ignore")
        if payload.strip() == "SHOW":
            self.show_requested.emit()
        socket.disconnectFromServer()

    def close(self) -> None:
        if self.server is not None:
            self.server.close()
            if self.is_primary:
                QLocalServer.removeServer(self.server_name)
            self.server = None
        if self._mutex_handle is not None:
            try:
                close_handle = self._kernel32.CloseHandle
                close_handle.argtypes = (ctypes.c_void_p,)
                close_handle.restype = ctypes.c_int
                close_handle(self._mutex_handle)
            finally:
                self._mutex_handle = None
