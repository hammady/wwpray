"""Turns the coverage results under coverage/ into what GitHub shows: a markdown
table (for the run summary and the pull request comment) and SVG badges.

Usage: coverage_report.py [coverage dir] [component...]

Uses only the standard library, so that nothing is sent to an outside service.
"""
import json
import sys
from pathlib import Path

PYTHON = ['scraper', 'notifier', 'subscriber', 'forwarder', 'alerts']
JAVASCRIPT = {'generator': 'generator', 'svelte': 'site'}


def read_results(root, components):
    """Returns {component: (lines covered, lines, branches covered, branches, {file: lines %})}."""
    results = {}
    for name in (n for n in PYTHON if n in components):
        report = json.loads((root / name / 'coverage.json').read_text())
        totals = report['totals']
        results[name] = (
            totals['covered_lines'], totals['num_statements'],
            totals['covered_branches'], totals['num_branches'],
            {path: percent(data['summary']['covered_lines'], data['summary']['num_statements'])
             for path, data in report['files'].items()})
    for folder, name in ((f, n) for f, n in JAVASCRIPT.items() if n in components):
        report = json.loads((root / folder / 'coverage-summary.json').read_text())
        total = report.pop('total')
        results[name] = (
            total['lines']['covered'], total['lines']['total'],
            total['branches']['covered'], total['branches']['total'],
            {path.split('/generator/', 1)[-1]: data['lines']['pct'] for path, data in report.items()})
    return results


def percent(covered, total):
    return 100.0 * covered / total if total else 100.0


def markdown(results):
    rows = [(name, *values[:4]) for name, values in results.items()]
    lines = [f"## Test coverage: {', '.join(results)}", '',
             '| Component | Lines | Branches |', '| --- | --- | --- |']
    lines += [f'| {name} | {percent(a, b):.1f}% ({a}/{b}) | {percent(c, d):.1f}% ({c}/{d}) |'
              for name, a, b, c, d in rows]
    lines += ['', '<details><summary>Lines covered per file</summary>', '', '| File | Lines |', '| --- | --- |']
    for name, values in results.items():
        lines += [f'| {name}: `{path}` | {pct:.1f}% |' for path, pct in sorted(values[4].items())]
    # the blank line ends the HTML block, so that markdown after it is rendered
    lines += ['', '</details>', '', '']
    return '\n'.join(lines)


def badge(label, value):
    color = '#2ea44f' if value >= 90 else '#bf8700' if value >= 75 else '#cf222e'
    text = f'{int(value)}%'
    left, right = 7 * len(label) + 12, 7 * len(text) + 12
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{left + right}" height="20" role="img" '
        f'aria-label="{label}: {text}">'
        f'<rect width="{left}" height="20" fill="#555"/>'
        f'<rect x="{left}" width="{right}" height="20" fill="{color}"/>'
        '<g fill="#fff" text-anchor="middle" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{left / 2}" y="14">{label}</text>'
        f'<text x="{left + right / 2}" y="14">{text}</text></g></svg>\n')


def main(coverage_dir, components):
    root = Path(coverage_dir)
    results = read_results(root, components or PYTHON + list(JAVASCRIPT.values()))
    (root / 'summary.md').write_text(markdown(results))
    (root / 'badges').mkdir(exist_ok=True)
    for name, values in results.items():
        (root / 'badges' / f'{name}.svg').write_text(badge(name, percent(values[0], values[1])))
    print(markdown(results))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'coverage', sys.argv[2:])
