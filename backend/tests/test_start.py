import socket
import threading
import time

from autoinsight import __main__ as start


def test_the_browser_waits_until_the_server_answers(monkeypatch):
    opened = []
    monkeypatch.setattr(start.webbrowser, "open", opened.append)
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))  # any free port, but nothing answers on it yet
        port = server.getsockname()[1]
        waiting = threading.Thread(target=start.say_when_ready, args=(port, True), daemon=True)
        waiting.start()
        time.sleep(0.5)
        assert opened == []
        server.listen()
        waiting.join(10)
    assert opened == [f"http://127.0.0.1:{port}"]
