import pytest

from autoinsight.engine.loading import load_csv


@pytest.fixture
def load(tmp_path):
    """Write text or bytes to a CSV file and load it."""

    def _load(content: str | bytes, name: str = "data.csv"):
        path = tmp_path / name
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return load_csv(path, tmp_path / "datasets")

    return _load
