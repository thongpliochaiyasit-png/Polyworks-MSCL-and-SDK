"""One running copy only: a second start (e.g. from the PolyWorks macro) asks the first window to come to
the front instead of starting a second monitoring engine on the same folders."""
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance:
    def __init__(self, name: str):
        self.name = name
        self.server: QLocalServer | None = None

    def notify_running(self, message: str) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self.name)
        if not sock.waitForConnected(500):
            return False
        sock.write(message.encode("utf-8"))
        sock.flush()
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        return True

    def listen(self, on_message) -> None:
        QLocalServer.removeServer(self.name)          # stale socket after a crash
        self.server = QLocalServer()
        self.server.listen(self.name)

        def accept():
            while self.server.hasPendingConnections():
                s = self.server.nextPendingConnection()

                def read(s=s):
                    on_message(bytes(s.readAll()).decode("utf-8", "ignore").strip() or "floor")
                s.readyRead.connect(read)
        self.server.newConnection.connect(accept)
