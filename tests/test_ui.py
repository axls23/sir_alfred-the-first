from __future__ import annotations

from pathlib import Path

from local_storage_steward.ui import UiRecommendation, render_html_report


def test_render_html_report_creates_file(tmp_path: Path):
    output = tmp_path / "report.html"
    recommendations = [
        UiRecommendation(
            path=str(tmp_path / "cache.tmp"),
            reason="path or suffix indicates cache",
            risk_tier="safe",
            estimated_space=123,
            suggested_action="ask",
            confidence=0.9,
        )
    ]

    path = render_html_report(
        output_path=output,
        scan_timestamp="2026-06-06T00:00:00",
        scanned_roots=[str(tmp_path)],
        recommendations=recommendations,
    )

    assert path.exists()
    body = path.read_text(encoding="utf-8")
    assert "Storage Steward Report" in body
    assert "cache.tmp" in body
