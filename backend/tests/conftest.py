import pytest

from backend import quality


@pytest.fixture(autouse=True)
def isolated_data_dirs(tmp_path, monkeypatch):
    """Tests must never touch the real snapshots / quarantine / quality log."""
    for name in ("QUAR", "SNAP", "DERIVED"):
        d = tmp_path / name.lower()
        d.mkdir()
        monkeypatch.setattr(quality, name, d)
