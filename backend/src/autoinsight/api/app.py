"""Build the web app.

uv run uvicorn autoinsight.api.app:create_app --factory --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from autoinsight.api import datasets, runs
from autoinsight.api.errors import Problem, not_found
from autoinsight.engine.errors import DatasetError
from autoinsight.store.store import Store, default_root

PAGES = Path(__file__).parents[4] / "frontend" / "dist"  # made by `npm run build`


def create_app(root: Path | str | None = None, pages: Path = PAGES) -> FastAPI:
    store = Store(root or default_root())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.prepare()
        yield
        store.close()

    app = FastAPI(title="AutoInsight AI", lifespan=lifespan)
    app.state.store = store
    # There is no sign-in, because the app only answers this computer. Without this check, another
    # website could point its own address at this computer and read the data through the browser.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(DatasetError)
    def bad_data(_: Request, error: DatasetError) -> JSONResponse:
        return JSONResponse({"code": error.code, "message": error.message}, 422)

    @app.exception_handler(Problem)
    def problem(_: Request, error: Problem) -> JSONResponse:
        return JSONResponse({"code": error.code, "message": error.message}, error.status)

    @app.get("/api/health")
    def health() -> dict:
        with store.session() as db:
            return {"status": "ok", "worker": store.worker_is_alive(db)}

    app.include_router(datasets.router, prefix="/api")
    app.include_router(runs.router, prefix="/api")

    if (pages / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=pages / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        """React decides what to show, so every other address returns the same page."""
        if path.startswith("api/"):
            raise not_found("address")
        if not (pages / "index.html").exists():
            return PlainTextResponse(
                "The pages are not built yet. In the frontend folder, run: npm ci, then "
                "npm run build. Then start the app again.",
                503,
            )
        return FileResponse(pages / "index.html")

    return app
