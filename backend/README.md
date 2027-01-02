# Backend

The Python side of AutoInsight AI. `src/autoinsight/engine` does the calculations and has no
web code in it. The rest of `src/autoinsight` is the app around it.

```
uv sync
uv run pytest
uv run ruff check .
uv run python -m autoinsight
```

How each part works:

- Engine: [data](../docs/engine/data.md), [training](../docs/engine/training.md),
  [diagnostics](../docs/engine/diagnostics.md) and [saved runs](../docs/engine/runs.md). How often
  column types are guessed correctly: [column types](../docs/engine/column-types.md).
- App: [server and storage](../docs/app/server.md) and [worker](../docs/app/worker.md).
