"""Builds the files to attach on Kaggle: report (PDF), figures (PNG and SVG), measured runs, Writeup and reproduction guide.

usage: python docs/ple_submission/build_package.py --out <folder>
Every score and token count is read from runs.tsv. The states of the official checks are read from checks.json.
Needs Chrome or Edge to print the PDF and the PNG files; no network.
"""
import argparse
import csv
import datetime
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import figures

HERE = pathlib.Path(__file__).resolve().parent
BROWSERS = (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "google-chrome", "chromium", "chromium-browser", "microsoft-edge")
FIGURES = ("fig1_architecture", "fig2_score_vs_cost", "fig3_failures", "fig4_tokens")


def browser():
    found = next((b for b in BROWSERS if os.path.exists(b) or shutil.which(b)), None)
    return found or sys.exit("Chrome or Edge is needed to print the report")


def render(program, page, *options):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run([program, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}", *options,
                        page.as_uri()], check=True, timeout=60, capture_output=True)


def runs_table(runs):
    head = ("Task", "Harness", "Score", "Minutes", "Input", "Cached", "Output", "Main failure")
    rows = ["<tr>" + "".join(f'<th{" class=n" if 1 < n < 7 else ""}>{h}</th>' for n, h in enumerate(head)) + "</tr>"]
    for r in runs:
        cells = [html.escape(r["task"]), f'<code>{html.escape(r["commit"])}</code>', r["score"], f'{int(r["seconds"]) / 60:.0f}']
        cells += [f"{int(r[k]):,}" for k in ("tokens_in", "tokens_cached", "tokens_out")] + [html.escape(r["failure"] or "none noted")]
        rows.append("<tr>" + "".join(f'<td{" class=n" if 1 < n < 7 else ""}>{c}</td>' for n, c in enumerate(cells)) + "</tr>")
    return "<table>" + "".join(rows) + "</table>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    out = pathlib.Path(ap.parse_args().out).resolve()
    (out / "figures").mkdir(parents=True, exist_ok=True)
    runs = figures.load()
    checks = json.loads((HERE / "checks.json").read_text(encoding="utf-8"))
    drawn = {"fig1_architecture": figures.architecture(), "fig2_score_vs_cost": figures.score_vs_cost(runs),
             "fig3_failures": figures.failures(runs), "fig4_tokens": figures.tokens_by_kind(runs)}
    program = browser()

    best = max(float(r["score"]) for r in runs)
    tasks = len({r["task"] for r in runs})
    status = (f"{len(runs)} runs on {tasks} of {figures.DEV_TASKS} development tasks were measured with the official evaluator. "
              + ("All of them scored 0.0." if best == 0 else f"The best score is {best:g}."))
    note = "All measured runs scored 0.0, so more tokens have not bought any score." if best == 0 else "One point per measured run."
    page = (HERE / "report.html").read_text(encoding="utf-8")
    for key, value in {"DATE": f"{datetime.date.today():%d %B %Y}", "HARNESS": checks["harness"], "STATUS": status, "RUNS": runs_table(runs),
                       "FIG2NOTE": note, "KITCHECK": html.escape(checks["kit_check"]), "ARTIFACTS": html.escape(checks["kit_artifacts"]),
                       "FIG1": drawn["fig1_architecture"], "FIG2": drawn["fig2_score_vs_cost"], "FIG3": drawn["fig3_failures"],
                       "FIG4": drawn["fig4_tokens"]}.items():
        page = page.replace("{{" + key + "}}", value)
    if "{{" in page:
        sys.exit("a field of report.html was not filled in")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "report.html").write_text(page, encoding="utf-8")
        render(program, tmp / "report.html", "--no-pdf-header-footer", f"--print-to-pdf={out / 'HORUS_Technical_Report.pdf'}")
        for name in FIGURES:
            svg = drawn[name]
            (HERE / f"{name}.svg").write_text(svg, encoding="utf-8", newline="\n")
            (out / "figures" / f"{name}.svg").write_text(svg, encoding="utf-8", newline="\n")
            width, height = map(int, re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups())
            sheet = tmp / f"{name}.html"
            sheet.write_text(f'<body style="margin:0;overflow:hidden">{svg.replace("<svg ", f"<svg width={width} height={height} ", 1)}</body>',
                             encoding="utf-8")
            render(program, sheet, "--force-device-scale-factor=2", f"--window-size={width},{height}",
                   f"--screenshot={out / 'figures' / (name + '.png')}")
    with open(out / "measured_runs.csv", "w", encoding="utf-8", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(runs[0]))
        table.writeheader()
        table.writerows(runs)
    for name in ("WRITEUP.md", "REPRODUCE.md"):
        shutil.copyfile(HERE / name, out / name)
    missing = [p for p in [out / "HORUS_Technical_Report.pdf"] + [out / "figures" / f"{n}.png" for n in FIGURES] if not p.exists()]
    if missing:
        sys.exit(f"not created: {missing}")
    words = len((HERE / "WRITEUP.md").read_text(encoding="utf-8").split())
    print(f"package in {out}; Writeup {words} words" + (" - OVER THE LIMIT OF 2,000" if words > 2000 else ""))


if __name__ == "__main__":
    main()
