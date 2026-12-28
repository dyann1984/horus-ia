"""The three Writeup figures and one for the technical report, as SVG. Figures 2 to 4 are drawn only from measured runs in runs.tsv.

usage: python docs/ple_submission/figures.py
runs.tsv columns: commit, task, score, status, seconds, tokens in, cached, out, main failure (the campaign ledger plus the
failure class assigned by a person after reading the run). Tasks that were not run are counted as not run, never as zero.
"""
import collections
import csv
import html
import pathlib

HERE = pathlib.Path(__file__).parent
DEV_TASKS = 29
INK, SOFT, LINE, BLUE, GREY = "#1d2733", "#5b6776", "#c9d1da", "#257de0", "#e9edf2"


def svg(width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="Helvetica,Arial,sans-serif">'
            f'<rect width="{width}" height="{height}" fill="#fff"/>{"".join(body)}</svg>\n')


def text(x, y, s, size=14, color=INK, anchor="start", weight="normal"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">'
            f'{html.escape(str(s))}</text>')


def box(x, y, w, h, title, lines, fill="#fff"):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{INK}"/>',
           text(x + w / 2, y + 24, title, 15, anchor="middle", weight="bold")]
    return out + [text(x + w / 2, y + 45 + 18 * n, s, 12, SOFT, "middle") for n, s in enumerate(lines)]


def arrow(x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" stroke-width="1.5" marker-end="url(#a)"/>'


def architecture():
    b = ['<defs><marker id="a" markerWidth="9" markerHeight="9" refX="8" refY="4" orient="auto">'
         f'<path d="M0,0 L8,4 L0,8 z" fill="{INK}"/></marker></defs>', text(30, 34, "HORUS: one task, from brief to checked files", 20, weight="bold")]
    stages = (("Triage", ["roles, tier, required files", "no model call"]), ("Planner / dossier", ["reads documents once,", "keeps facts + source"]),
              ("Worker", ["computes, writes files", "all tools"]), ("Delivery gate", ["opens every required file", "no model call"]),
              ("Reviewer", ["fresh conversation", "read-only tools"]))
    for n, (title, lines) in enumerate(stages):
        b += box(30 + n * 188, 60, 158, 88, title, lines, GREY if "no model call" in lines else "#fff")
        if n:
            b.append(arrow(30 + n * 188 - 30, 104, 30 + n * 188 - 2, 104))
    b += ['<path d="M673,148 v26 h-188 v-24" fill="none" stroke="#1d2733" stroke-width="1.5" marker-end="url(#a)"/>',
          text(579, 190, "missing or broken file: back to work, at most 3 rounds", 12, SOFT, "middle")]
    low = (("Guard", ["blocks filler, restores", "valid files, rebuilds ZIP"]),
           ("Document readers", ["PDF, Word, Excel, DXF", "as text"]),
           ("PTAH + AEGIS", ["unit-checked calculators,", "six verification gates"]),
           ("THOTH", ["finds and quotes passages", "of the task's documents"]),
           ("Token governor", ["fits requests to limits,", "150k tokens per task"]))
    b.append(text(30, 226, "Deterministic code around the model (no inference)", 14, weight="bold"))
    for n, (title, lines) in enumerate(low):
        b += box(30 + n * 188, 240, 158, 88, title, lines, GREY)
    return svg(1000, 350, b)


def load():
    with open(HERE / "runs.tsv", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def score_vs_cost(runs):
    x0, y0, w, h = 80, 60, 640, 300
    top = 50_000 * (1 + (max(int(r["tokens_in"]) + int(r["tokens_out"]) for r in runs) + 5_000) // 50_000)
    b = [text(30, 34, "Dev score against tokens, one point per measured run", 18, weight="bold")]
    for v in (0, 0.25, 0.5, 0.75, 1):
        y = y0 + h * (1 - v)
        b += [f'<line x1="{x0}" y1="{y}" x2="{x0 + w}" y2="{y}" stroke="{LINE}"/>', text(x0 - 10, y + 5, v, 12, SOFT, "end")]
    for n in range(0, top + 1, 50_000):
        b.append(text(x0 + w * n / top, y0 + h + 22, f"{n // 1000}k", 12, SOFT, "middle"))
    for n, r in enumerate(sorted(runs, key=lambda r: int(r["tokens_in"]) + int(r["tokens_out"]))):
        tokens = int(r["tokens_in"]) + int(r["tokens_out"])
        x, y = x0 + w * tokens / top, y0 + h * (1 - float(r["score"]))
        lift = 17 * (n % 4)
        b += [f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y - 10 - lift:.1f}" stroke="{SOFT}"/>',
              f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{BLUE}" stroke="#fff" stroke-width="2"/>',
              text(x, y - 14 - lift, f'{r["task"]} ({r["commit"]})', 11, INK, "end" if x > x0 + w * 0.6 else "start")]
    b.append(text(x0 + w / 2, y0 + h + 46, "input + output tokens of the run", 13, SOFT, "middle"))
    return svg(760, 420, b)


def tokens_by_kind(runs):
    kinds = (("new input", BLUE), ("input from cache", "#f47230"), ("output", "#00b894"))
    rows = [(r, (int(r["tokens_in"]) - int(r["tokens_cached"]), int(r["tokens_cached"]), int(r["tokens_out"]))) for r in runs]
    top = max(sum(v) for _, v in rows)
    b = [text(30, 34, "Tokens of each measured run", 18, weight="bold")]
    for n, (name, color) in enumerate(kinds):
        b += [f'<rect x="{30 + n * 150}" y="50" width="12" height="12" rx="2" fill="{color}"/>', text(48 + n * 150, 61, name, 13)]
    for n, (r, values) in enumerate(rows):
        y, x = 86 + n * 52, 30.0
        b.append(text(30, y + 10, f'{r["task"]} ({r["commit"]}), score {r["score"]}', 13))
        for value, (_, color) in zip(values, kinds):
            width = value / top * 610
            b.append(f'<rect x="{x:.1f}" y="{y + 16}" width="{max(1.0, width - 2):.1f}" height="16" rx="2" fill="{color}"/>')
            x += width
        b.append(text(x + 8, y + 29, f"{sum(values):,}", 13))
    return svg(760, 96 + 52 * len(rows), b)


def failures(runs):
    last = {r["task"]: r for r in runs}  # the latest run of each task
    counts = collections.Counter(r["failure"] or "no failure noted" for r in last.values())
    rows = counts.most_common() + [("not run", DEV_TASKS - len(last))]
    b = [text(30, 34, f"Main failure on the {DEV_TASKS} dev tasks (latest run of each)", 18, weight="bold")]
    for n, (name, count) in enumerate(rows):
        y = 60 + n * 44
        b += [text(30, y + 20, name, 13), f'<rect x="330" y="{y}" width="{max(2, count / DEV_TASKS * 360):.0f}" height="28" rx="3" '
              f'fill="{LINE if name == "not run" else BLUE}"/>', text(340 + count / DEV_TASKS * 360, y + 20, count, 13)]
    return svg(760, 80 + 44 * len(rows), b)


if __name__ == "__main__":
    data = load()
    for name, content in (("fig1_architecture", architecture()), ("fig2_score_vs_cost", score_vs_cost(data)),
                          ("fig3_failures", failures(data)), ("fig4_tokens", tokens_by_kind(data))):
        (HERE / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")
        print(name)
