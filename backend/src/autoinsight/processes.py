"""Start Python processes, and make sure that none outlives its parent.

This file loads nothing slow, so the app can start the worker before it loads anything else.
"""

import multiprocessing
import os
import threading


def start_process(target, *args) -> multiprocessing.Process:
    """Start a Python process the same way on every system: from nothing."""
    process = multiprocessing.get_context("spawn").Process(target=target, args=args)
    process.start()
    return process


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
