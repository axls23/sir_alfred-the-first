from __future__ import annotations

from pathlib import Path

from local_storage_steward.cli import build_engine, run


class Args:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def test_run_scans_explicit_root_and_reports(tmp_path: Path, capsys):
    target = tmp_path / "scan-root"
    target.mkdir()
    cache_file = target / "cache.tmp"
    cache_file.write_text("hello", encoding="utf-8")

    args = Args(
        root=[str(target)],
        quarantine_root=str(tmp_path / "quarantine"),
        min_bytes=1,
        apply=False,
    )

    result = run(args)
    output = capsys.readouterr().out

    assert result.scanned_roots == [target]
    assert result.recommendations
    assert "Recommendations:" in output
