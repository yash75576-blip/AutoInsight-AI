import ctypes
import os
import socket
import sys
import threading
import time
from ctypes import wintypes

import pytest

from autoinsight import __main__ as start
from autoinsight.processes import PROCESS_POWER_THROTTLING, ask_for_full_speed, start_process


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


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows slows down hidden programs")
def test_windows_does_not_slow_down_the_app_or_the_processes_it_starts():
    ask_for_full_speed(os.getpid())
    child = start_process(time.sleep, 30)
    try:
        # We decide about the speed (1), and nothing is slowed down (0).
        assert speed_request(os.getpid()) == (1, 0)
        assert speed_request(child.pid) == (1, 0)
    finally:
        child.kill()
        child.join()


def speed_request(pid: int) -> tuple[int, int]:
    """Read back what Windows has noted for a process."""
    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    windows.OpenProcess.restype = wintypes.HANDLE
    query_information = 0x0400
    process = wintypes.HANDLE(windows.OpenProcess(query_information, False, pid))
    noted = (wintypes.ULONG * 3)(1)
    size = ctypes.sizeof(noted)
    answered = windows.GetProcessInformation(process, PROCESS_POWER_THROTTLING, noted, size)
    error = ctypes.get_last_error()
    windows.CloseHandle(process)
    assert answered, ctypes.WinError(error)
    return noted[1], noted[2]
