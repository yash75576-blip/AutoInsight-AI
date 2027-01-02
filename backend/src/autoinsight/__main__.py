"""Start the whole app with one command: the web server, and the worker beside it.

uv run python -m autoinsight
"""

import argparse
import os
import signal
import socket
import threading
import time
import webbrowser

from autoinsight.processes import ask_for_full_speed, run_worker, start_process


def main() -> None:
    options = argparse.ArgumentParser(prog="autoinsight")
    options.add_argument("--port", type=int, default=8000)
    options.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    chosen = options.parse_args()

    print("Starting AutoInsight AI. This can take half a minute.", flush=True)
    ask_for_full_speed(os.getpid())
    # Loading the scientific libraries is the slow part, and the worker and the server both need
    # them. So start the worker first, and load them here at the same time. They are not at the top
    # of this file, so that the message above is on the screen while the user waits.
    helper = start_process(run_worker)
    try:
        import uvicorn

        from autoinsight.api.app import create_app
        from autoinsight.store.store import default_root

        threading.Thread(
            target=say_when_ready, args=(chosen.port, not chosen.no_browser), daemon=True
        ).start()
        print(f"Your data stays in {default_root()}.", flush=True)
        # Only this computer can reach 127.0.0.1.
        uvicorn.run(create_app(), host="127.0.0.1", port=chosen.port, log_level="warning")
    except KeyboardInterrupt:
        pass
    finally:
        # A second Ctrl+C must not interrupt the closing.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        helper.terminate()
        helper.join()


def say_when_ready(port: int, open_browser: bool) -> None:
    """Wait until the server answers. A browser that opens earlier only shows an error."""
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.2)
    address = f"http://127.0.0.1:{port}"
    print(f"Ready at {address}. Keep this window open, and press Ctrl+C to stop.", flush=True)
    if open_browser:
        webbrowser.open(address)


if __name__ == "__main__":
    main()
