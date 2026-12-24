import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "service" / "src")]


def test_uploads_are_found_after_the_project_moves(tmp_path, monkeypatch):
    from app import models

    monkeypatch.setattr(models, "UPLOAD_DIR", tmp_path)
    (tmp_path / "abc_report.pdf").write_bytes(b"1234")
    old_folder = tmp_path / "old" / "uploads"
    assert models.IngestedFile(stored_path=str(old_folder / "abc_report.pdf")).size == 4
    assert models.IngestedFile(stored_path=str(old_folder / "gone.pdf")).size is None
