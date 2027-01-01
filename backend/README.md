# Backend

The Python side of AutoInsight AI. `src/autoinsight/engine` does the calculations and has no
web code in it.

```
uv sync
uv run pytest
uv run ruff check .
```

How each part works: [data](../docs/engine/data.md), [training](../docs/engine/training.md),
[diagnostics](../docs/engine/diagnostics.md) and [saved runs](../docs/engine/runs.md). How often column types
are guessed correctly: [column types](../docs/engine/column-types.md).
