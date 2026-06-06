from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import json
import webbrowser


@dataclass(slots=True)
class UiRecommendation:
    path: str
    reason: str
    risk_tier: str
    estimated_space: int
    suggested_action: str
    confidence: float


def render_html_report(
    output_path: Path,
    scan_timestamp: str,
    scanned_roots: list[str],
    recommendations: list[UiRecommendation],
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_bytes = sum(item.estimated_space for item in recommendations)
    rows = "\n".join(
        (
            "<tr>"
            f"<td>{escape(item.path)}</td>"
            f"<td>{escape(item.suggested_action)}</td>"
            f"<td>{escape(item.risk_tier)}</td>"
            f"<td>{item.estimated_space:,}</td>"
            f"<td>{item.confidence:.2f}</td>"
            f"<td>{escape(item.reason)}</td>"
            "</tr>"
        )
        for item in recommendations
    )
    root_list = "".join(f"<li>{escape(root)}</li>" for root in scanned_roots)
    html = f"""
<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width,initial-scale=1\" />
  <title>Storage Steward Report</title>
  <style>
    :root {{
      --bg: #f4f1e8;
      --panel: #fff9ef;
      --ink: #1b1a17;
      --accent: #0f766e;
      --muted: #6b665f;
      --line: #d8cfbf;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: Segoe UI, Tahoma, sans-serif; color: var(--ink); background: linear-gradient(135deg, #efe7da 0%, #f4f1e8 100%); }}
    .shell {{ max-width: 1080px; margin: 0 auto; padding: 28px; }}
    .hero {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 20px; box-shadow: 0 12px 24px rgba(27,26,23,0.06); }}
    h1 {{ margin: 0 0 10px; font-size: 30px; }}
    .meta {{ color: var(--muted); margin-bottom: 12px; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 16px; }}
    .kpi {{ background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 12px; }}
    .kpi strong {{ display: block; font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .08em; }}
    .kpi span {{ font-size: 22px; color: var(--accent); }}
    .roots {{ margin-top: 18px; padding-left: 18px; color: var(--muted); }}
    .table-wrap {{ margin-top: 18px; background: #fff; border-radius: 12px; border: 1px solid var(--line); overflow: auto; }}
    table {{ width: 100%; border-collapse: collapse; min-width: 760px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #eee4d4; text-align: left; vertical-align: top; }}
    th {{ background: #faf3e6; color: #4b453d; font-size: 12px; letter-spacing: .06em; text-transform: uppercase; }}
    tr:hover td {{ background: #fffdf8; }}
  </style>
</head>
<body>
  <main class=\"shell\">
    <section class=\"hero\">
      <h1>Local Storage Steward</h1>
      <div class=\"meta\">Generated: {escape(scan_timestamp)}</div>
      <div class=\"kpis\">
        <div class=\"kpi\"><strong>Recommendations</strong><span>{len(recommendations)}</span></div>
        <div class=\"kpi\"><strong>Reclaimable Bytes</strong><span>{total_bytes:,}</span></div>
      </div>
      <ul class=\"roots\">{root_list}</ul>
    </section>
    <section class=\"table-wrap\">
      <table>
        <thead>
          <tr>
            <th>Path</th>
            <th>Action</th>
            <th>Risk</th>
            <th>Bytes</th>
            <th>Confidence</th>
            <th>Reason</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </section>
  </main>
</body>
</html>
""".strip()
    output_path.write_text(html, encoding="utf-8")
    return output_path


def open_html_report(path: Path) -> None:
    webbrowser.open(path.resolve().as_uri())


def show_tk_summary(recommendations: list[UiRecommendation], title: str = "Storage Steward") -> None:
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return

    root = tk.Tk()
    root.title(title)
    root.geometry("980x500")
    frame = ttk.Frame(root, padding=8)
    frame.pack(fill="both", expand=True)

    columns = ("path", "action", "risk", "bytes", "confidence")
    tree = ttk.Treeview(frame, columns=columns, show="headings")
    for name, width in (("path", 520), ("action", 110), ("risk", 90), ("bytes", 110), ("confidence", 90)):
        tree.heading(name, text=name.upper())
        tree.column(name, width=width, anchor="w")

    yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=yscroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    yscroll.grid(row=0, column=1, sticky="ns")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)

    for item in recommendations:
        tree.insert(
            "",
            "end",
            values=(item.path, item.suggested_action, item.risk_tier, f"{item.estimated_space:,}", f"{item.confidence:.2f}"),
        )

    root.mainloop()


def load_recommendations_from_json(path: Path) -> tuple[str, list[str], list[UiRecommendation]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    recommendations = [
        UiRecommendation(
            path=item.get("path", ""),
            reason=item.get("reason", ""),
            risk_tier=item.get("risk_tier", ""),
            estimated_space=int(item.get("estimated_space", 0)),
            suggested_action=item.get("suggested_action", ""),
            confidence=float(item.get("confidence", 0.0)),
        )
        for item in payload.get("recommendations", [])
    ]
    return payload.get("scan_timestamp", datetime.now(timezone.utc).isoformat()), payload.get("scan_roots", []), recommendations
