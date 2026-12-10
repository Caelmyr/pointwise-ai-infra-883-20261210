"""Build individual plates from a survey window or a reduced survey round."""

import hashlib
import json

from ..solver import fabrication_loss, fit, fit_losses, tool_points
from ..survey import Reading, identifier, integer
from ..weights import collapse, dispersion, summarize, unsupported_slices
from .collection import canonical


class Candidates:
    def __init__(self, db, desk, rounds=None):
        self.db = db
        self.desk = desk
        self.rounds = rounds
        db.execute('''CREATE TABLE IF NOT EXISTS candidates (
            name TEXT PRIMARY KEY,route TEXT NOT NULL,piece TEXT NOT NULL,content TEXT NOT NULL)''')

    def _evidence(self, route, anchors, source=None, round_name=None):
        if (source is None) == (round_name is None):
            raise ValueError('name exactly one of source or survey round')
        if round_name is not None:
            record = self.rounds.get(route, round_name)
            rows = [Reading.read(item) for item in record['observations']
                    if item['anchor'] in {anchor.name for anchor in anchors}]
            provenance = dict(round=round_name, evidence_digest=record['digest'],
                              duplicates=record['duplicates'],
                              counts=record['counts'], missing=record['missing'],
                              anchors={name: record['anchors'][name] for name in
                                       (anchor.name for anchor in anchors)})
            return rows, record['digest'], provenance
        rows, digest = self.desk.observations(route, source)
        return rows, digest, None

    def _build(self, route, piece, source, round_name, step, anchors):
        design = self.desk.route(route)
        rows, digest, provenance = self._evidence(route, anchors, source, round_name)
        buckets = collapse(anchors, rows)
        view = summarize(buckets)
        baseline = fit(anchors, buckets)
        output = tool_points(baseline, step)
        record = dict(route=route, piece=piece,
                      source=source if source is not None else f'round:{round_name}',
                      source_digest=digest, unit=design.cord, step=step,
                      coverage=view, fit=baseline, tool=output,
                      loss=fabrication_loss(buckets, output),
                      ideal_loss=fit_losses(baseline, buckets))
        if provenance is not None:
            record['round'] = round_name
            record['evidence'] = provenance
        return record

    def preview(self, route, piece, source=None, step=1, round_name=None):
        design = self.desk.route(route)
        anchors = design.window(piece)
        return self._build(route, piece, source, round_name, step, anchors)

    def preview_route(self, route, step=1, source=None, round_name=None):
        design = self.desk.route(route)
        record = self._build(route, '__route__', source, round_name, step, design.anchors)
        record['piece'] = '__route__'
        record['route_fit'] = True
        return record

    def preflight(self, route, piece, source=None, minimum=1, threshold=10, round_name=None):
        design = self.desk.route(route)
        anchors = design.window(piece)
        readings, _ = self._evidence(route, anchors, source, round_name)[:2]
        minimum = integer(minimum, 'support threshold', 1, 20000)
        threshold = integer(threshold, 'depth threshold', 0, 5000)
        return dict(route=route, piece=piece, unsupported=unsupported_slices(anchors, readings, minimum),
                    variation=dispersion(anchors, readings, threshold))

    def create(self, name, route, piece, source=None, step=1, round_name=None):
        name = identifier(name, 'candidate name')
        record = self.preview(route, piece, source, step, round_name)
        record['digest'] = hashlib.sha256(canonical(record).encode()).hexdigest()
        with self.db:
            written = self.db.execute('INSERT OR IGNORE INTO candidates VALUES(?,?,?,?)',
                                      (name, route, piece, canonical(record))).rowcount
            existing = self.get(name)
            if existing['digest'] != record['digest']:
                raise ValueError('candidate already names another profile')
        return existing | dict(created=bool(written))

    def get(self, name):
        name = identifier(name, 'candidate name')
        result = self.db.execute('SELECT content FROM candidates WHERE name=?', (name,)).fetchone()
        if not result:
            raise ValueError('unknown candidate')
        return json.loads(result[0]) | dict(name=name)

    def listing(self, route, piece, limit=50):
        design = self.desk.route(route)
        design.window(piece)
        limit = integer(limit, 'limit', 1, 500)
        rows = self.db.execute('SELECT name,content FROM candidates WHERE route=? AND piece=? ORDER BY name LIMIT ?',
                               (route, piece, limit))
        return [dict(name=name, source=data['source'], digest=data['digest'], loss=data['loss'])
                for name, text in rows for data in [json.loads(text)]]
