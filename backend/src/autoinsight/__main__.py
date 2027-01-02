"""Start the whole app with one command: the web server, and the worker beside it.

uv run python -m autoinsight
"""

import argparse
import threading
import webbrowser

import uvicorn

from autoinsight import worker
from autoinsight.api.app import create_app
from autoinsight.store.store import default_root


def main() -> None:
    options = argparse.ArgumentParser(prog="autoinsight")
    options.add_argument("--port", type=int, default=8000)
    options.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    chosen = options.parse_args()

    address = f"http://127.0.0.1:{chosen.port}"
    print(f"AutoInsight AI runs at {address}. Your data stays in {default_root()}.")
    print("Press Ctrl+C to stop it.")
    helper = worker.start_process(worker.beside_the_app)
    if not chosen.no_browser:
        opening = threading.Timer(2, webbrowser.open, [address])
        opening.daemon = True
        opening.start()
    try:
        # Only this computer can reach 127.0.0.1.
        uvicorn.run(create_app(), host="127.0.0.1", port=chosen.port, log_level="warning")
    except KeyboardInterrupt:
        pass
    finally:
        helper.terminate()
        helper.join()


if __name__ == "__main__":
    main()
