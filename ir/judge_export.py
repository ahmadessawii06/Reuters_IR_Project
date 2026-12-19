"""Add article text to a judgments CSV so it can be graded in Excel or Sheets.

Usage:  python -m ir.judge_export train     (or: test)

The grade column is kept. Extra columns are added after it and are ignored by
ir.evaluate when it reads the grades.
"""
import csv
import json
import sys

from .config import OUT

EXTRA = ['dateline', 'extracted_places', 'geopoint', 'text']


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('train', 'test'):
        raise SystemExit('Usage: python -m ir.judge_export train|test')
    stage = sys.argv[1]
    articles = json.loads((OUT / f'{stage}_pool_articles.json').read_text(encoding='utf-8'))
    path = OUT / f'{stage}_judgments.csv'
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    fields = [k for k in rows[0].keys() if k not in EXTRA] + EXTRA

    for row in rows:
        a = articles[row['query_id']][row['doc_id']]
        refs = sorted({g['text'] for g in a.get('georeferences') or []})
        point = a.get('geopoint')
        row['dateline'] = a.get('dateline') or ''
        row['extracted_places'] = '; '.join(refs[:8])
        row['geopoint'] = f"{point['lat']:.1f},{point['lon']:.1f}" if point else ''
        row['text'] = (a.get('content') or '')[:700]

    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f'{len(rows)} rows written to {path}')


if __name__ == '__main__':
    main()
