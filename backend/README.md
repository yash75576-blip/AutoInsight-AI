# Backend

The Python side of AutoInsight AI. `src/autoinsight/engine` does the calculations and has no
web code in it.

```
uv sync
uv run pytest
uv run ruff check .
```

How the data engine works: [docs/engine/data.md](../docs/engine/data.md).
