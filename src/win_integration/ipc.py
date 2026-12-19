from __future__ import annotations

import json

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

IPC_SERVER_NAME = "AllInOneConverter_IPC_v1"


def send_files_to_existing_instance(
    paths: list[str],
    server_name: str = IPC_SERVER_NAME,
    timeout_ms: int = 800,
) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(timeout_ms):
        return False

    payload = json.dumps({"paths": paths}, ensure_ascii=False) + "\n"
    socket.write(payload.encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return True


class SingleInstanceServer(QObject):
    files_received = Signal(list)

    def __init__(self, server_name: str = IPC_SERVER_NAME, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.server_name = server_name
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)

    def start(self) -> bool:
        # Remove stale socket left behind by an abnormal crash
        QLocalServer.removeServer(self.server_name)
        return self._server.listen(self.server_name)

    def close(self) -> None:
        self._server.close()

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            socket.readyRead.connect(lambda s=socket: self._read_socket(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable() > 0:
                self._read_socket(socket)

    def _read_socket(self, socket: QLocalSocket) -> None:
        raw = bytes(socket.readAll()).decode("utf-8", errors="replace")
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                paths = data.get("paths", [])
                if isinstance(paths, list):
                    self.files_received.emit([str(p) for p in paths])
            except json.JSONDecodeError:
                pass
