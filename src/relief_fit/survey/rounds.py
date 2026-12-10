"""Reduce the overlapping windows of one survey round into deduplicated evidence.

A patrol uploads unequal, overlapping windows. The same raw observation can
arrive in several windows; reduction by observation identity keeps it exactly
once while recording every window that carried it. An identity conflict (same
id, different payload) is never overwritten silently: it is reported with the
offending windows and, on the persisting path, rejected.
"""

import hashlib
import json

from .readings import Reading
from .template import identifier, integer
from ..weights import collapse, summarize


def _as_reading(row):
    return row if isinstance(row, Reading) else Reading.read(row)


def reduce_windows(route, windows, raise_on_conflict=True):
    if not isinstance(windows, dict) or not 1 <= len(windows) <= 100:
        raise ValueError('reduction needs 1–100 labelled windows')
    positions = {anchor.name: index for index, anchor in enumerate(route.anchors)}
    unique = {}
    appearances = {}
    conflicts = {}
    per_source = []
    incoming = 0
    for label, rows in windows.items():
        label = identifier(label, 'source window')
        if not isinstance(rows, (list, tuple)) or not rows:
            raise ValueError(f'window {label} must carry readings')
        seen_here = set()
        for raw in rows:
            reading = _as_reading(raw)
            if reading.anchor not in positions:
                raise ValueError(f'{reading.anchor} is outside the route template')
            incoming += 1
            prior = unique.get(reading.id)
            if prior is None:
                unique[reading.id] = reading
                appearances[reading.id] = [label]
            elif prior == reading:
                if label not in appearances[reading.id]:
                    appearances[reading.id].append(label)
            else:
                bucket = conflicts.setdefault(reading.id, [])
                if not bucket:
                    bucket.append(dict(source=appearances[reading.id][0], reading=prior.json()))
                marker = (label, reading.json())
                if marker not in [(item['source'], item['reading']) for item in bucket]:
                    bucket.append(dict(source=label, reading=reading.json()))
            seen_here.add(reading.id)
        per_source.append(dict(source=label, rows=len(rows), distinct=len(seen_here)))
    if conflicts and raise_on_conflict:
        first = sorted(conflicts)[0]
        raise ValueError(f'conflicting observation {first} across survey windows')
    ordered = sorted(unique.values(), key=lambda row: (positions[row.anchor], row.id))
    observations = [row.json() for row in ordered]
    digest = hashlib.sha256(json.dumps(
        observations, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    buckets = collapse(route.anchors, ordered)
    coverage = summarize(buckets)
    zero_counts = {anchor.name: 0 for anchor in route.anchors}
    for row in ordered:
        if row.weight == 0:
            zero_counts[row.anchor] += 1
    anchor_evidence = {}
    for anchor in route.anchors:
        mass = buckets[anchor.name]
        ids = sorted(row.id for row in ordered if row.anchor == anchor.name)
        anchor_evidence[anchor.name] = mass.view() | dict(
            zero_weight=zero_counts[anchor.name], observations=ids,
            windows=sorted({label for row_id in ids for label in appearances[row_id]}))
    duplicates = [dict(id=row_id, anchor=unique[row_id].anchor, sources=appearances[row_id])
                  for row_id in sorted(unique) if len(appearances[row_id]) > 1]
    return dict(route=route.name, sources=list(windows), observations=observations,
                digest=digest, counts=dict(windows=len(windows), rows_in=incoming,
                                          distinct=len(unique), duplicate_rows=len(duplicates)),
                duplicates=duplicates,
                conflicts=[dict(id=row_id, anchor=unique[row_id].anchor, occurrences=conflicts[row_id])
                           for row_id in sorted(conflicts)],
                anchors=anchor_evidence, coverage=coverage, missing=coverage['missing'])


class RoundBook:
    """Persistent, immutable reduced survey rounds keyed per route."""

    def __init__(self, db, desk):
        self.db = db
        self.desk = desk
        db.execute('''CREATE TABLE IF NOT EXISTS rounds (
            route TEXT NOT NULL, label TEXT NOT NULL, content TEXT NOT NULL,
            digest TEXT NOT NULL, PRIMARY KEY(route,label))''')

    def _load(self, route, sources):
        if not isinstance(sources, list) or not 1 <= len(sources) <= 100:
            raise ValueError('sources must list 1–100 windows')
        windows = {}
        for label in sources:
            rows, _ = self.desk.observations(route, identifier(label, 'source window'))
            windows[label] = rows
        return windows

    def check(self, route, sources):
        design = self.desk.route(route)
        return reduce_windows(design, self._load(route, sources), raise_on_conflict=False)

    def save(self, route, name, sources):
        design = self.desk.route(route)
        name = identifier(name, 'survey round')
        report = reduce_windows(design, self._load(route, sources))
        if report['conflicts']:
            raise ValueError(
                f"conflicting observations {sorted(item['id'] for item in report['conflicts'])}")
        with self.db:
            written = self.db.execute(
                'INSERT OR IGNORE INTO rounds VALUES(?,?,?,?)',
                (route, name, json.dumps(report, sort_keys=True, separators=(',', ':')),
                 report['digest'])).rowcount
            saved = self.get(route, name)
            if saved['digest'] != report['digest']:
                raise ValueError('survey round already carries different evidence')
        return saved | dict(created=bool(written))

    def get(self, route, name):
        name = identifier(name, 'survey round')
        row = self.db.execute('SELECT content FROM rounds WHERE route=? AND label=?',
                              (route, name)).fetchone()
        if row is None:
            raise ValueError('unknown survey round')
        return json.loads(row[0])

    def listing(self, route, limit=50):
        self.desk.route(route)
        limit = integer(limit, 'limit', 1, 500)
        rows = self.db.execute(
            'SELECT label,content FROM rounds WHERE route=? ORDER BY label LIMIT ?', (route, limit))
        return [dict(name=label, digest=data['digest'], sources=data['sources'],
                     counts=data['counts'], missing=data['missing'])
                for label, text in rows for data in [json.loads(text)]]
