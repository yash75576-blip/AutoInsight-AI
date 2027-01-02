"""Start Python processes at full speed, and make sure that none outlives its parent.

This file loads nothing slow, so the app can start the worker before it loads anything else.
"""

import ctypes
import multiprocessing
import os
import sys
import threading
from ctypes import wintypes

# What Windows calls these, in processthreadsapi.h and winnt.h
PROCESS_SET_INFORMATION = 0x0200
PROCESS_POWER_THROTTLING = 4
EXECUTION_SPEED = 1


def start_process(target, *args) -> multiprocessing.Process:
    """Start a Python process the same way on every system: from nothing."""
    process = multiprocessing.get_context("spawn").Process(target=target, args=args)
    process.start()
    # The parent asks, because the child is busy loading the libraries before it runs our code.
    ask_for_full_speed(process.pid)
    return process


def ask_for_full_speed(pid: int) -> None:
    """Ask Windows not to slow down this process. Other systems need no asking.

    Windows saves power on programs that you cannot see, and the window of the app is usually
    behind the browser. On a laptop with fast and slow cores, we would then get only the slow ones.
    """
    if sys.platform != "win32":
        return
    windows = ctypes.WinDLL("kernel32")
    windows.OpenProcess.restype = wintypes.HANDLE
    process = wintypes.HANDLE(windows.OpenProcess(PROCESS_SET_INFORMATION, False, pid))
    # The version of this request, what we want to decide, and what to slow down: nothing.
    request = (wintypes.ULONG * 3)(1, EXECUTION_SPEED, 0)
    size = ctypes.sizeof(request)
    windows.SetProcessInformation(process, PROCESS_POWER_THROTTLING, request, size)
    windows.CloseHandle(process)


def stop_with_parent() -> None:
    """Call this first in a child process. If the parent dies, even by force, so does the child."""

    def wait() -> None:
        multiprocessing.parent_process().join()
        os._exit(1)

    threading.Thread(target=wait, daemon=True).start()


def run_worker() -> None:
    """How `python -m autoinsight` runs the worker, so that closing the app closes both."""
    stop_with_parent()
    try:
        from autoinsight import worker

        worker.main()
    except KeyboardInterrupt:
        pass  # Ctrl+C while the libraries were still loading
