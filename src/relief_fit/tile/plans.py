"""Replacement plans turn one reduced survey round into piece-level decisions.

Each plan keeps both evidence views for every piece:

* ``local`` – the historical per-plate fit using only the piece's own anchors;
* ``coordinated`` – a single isotonic fit over the whole route, sliced per
  piece. Coordinated slices always share one depth at a boundary anchor, so a
  complete coordinated replacement rebuilds a touch-continuous seam.

The plan compares each coordinated profile with the plate physically installed
and records whether the current revision can be retained or must be reprinted.
"""

import hashlib
import json

from ..probes.timing import exact_reference
from ..survey import identifier, integer
from .collection import canonical


def tool_depths(points):
    return [row['depth'] for row in points]


def slice_tool(route_tool, anchors):
    wanted = {(row.name, row.x) for row in anchors}
    return [row for row in route_tool if (row['anchor'], row['x']) in wanted]


class Plans:
    def __init__(self, db, candidates, layout):
        self.db = db
        self.candidates = candidates
        self.layout = layout
        db.execute('''CREATE TABLE IF NOT EXISTS plans (
            name TEXT PRIMARY KEY, route TEXT NOT NULL, content TEXT NOT NULL)''')

    def _persist_candidate(self, name, record):
        record = dict(record)
        record['name'] = name
        record['digest'] = hashlib.sha256(canonical(record).encode()).hexdigest()
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO candidates VALUES(?,?,?,?)',
                            (name, record['route'], record['piece'], canonical(record)))
            saved = self.candidates.get(name)
            if saved['digest'] != record['digest']:
                raise ValueError('plan candidate name already carries another profile')
        return record

    def build(self, name, route, round_name, step=1):
        name = identifier(name, 'replacement plan')
        step = integer(step, 'tool step', 1, 5000)
        design = self.layout.desk.route(route)
        reduced = self.candidates.rounds.get(route, round_name)
        coordinated = self.candidates.preview_route(route, step=step, round_name=round_name)
        pieces = []
        for key, first, last in design.pieces:
            anchors = design.anchors[first:last + 1]
            local = self.candidates.preview(route, key, step=step, round_name=round_name)
            coord_tool = slice_tool(coordinated['tool'], anchors)
            current = self.layout.current(route, key)
            coord_depths, local_depths = tool_depths(coord_tool), tool_depths(local['tool'])
            if current is None:
                disposition = 'new'
                revision = None
            elif tool_depths(current['tool']) == coord_depths:
                disposition = 'retain'
                revision = current['revision']
            else:
                disposition = 'reprint'
                revision = current['revision']
            coord_record = self._persist_candidate(
                f'{name}-{key}', local | dict(tool=coord_tool, plan=name, mode='coordinated',
                                               loss=coordinated['loss'],
                                               fit=dict(points=coord_tool,
                                                        pools=coordinated['fit']['pools'],
                                                        loss=coordinated['fit']['loss'])))
            local_record = self._persist_candidate(
                f'{name}-{key}-local', local | dict(plan=name, mode='local'))
            pieces.append(dict(piece=key, first=anchors[0].name, last=anchors[-1].name,
                               disposition=disposition, installed_revision=revision,
                               coordinated_candidate=coord_record['name'],
                               local_candidate=local_record['name'],
                               coordinated_depths=coord_depths, local_depths=local_depths,
                               local_loss=local['loss'],
                               needs_reprint=disposition != 'retain'))
        seams = self._planned_seams(design, pieces)
        reference = None
        if len(design.anchors) <= 12 and not reduced['missing']:
            from ..weights import Mass
            buckets = {anchor.name: Mass(
                reduced['anchors'][anchor.name]['rows'],
                reduced['anchors'][anchor.name]['weight'],
                reduced['anchors'][anchor.name]['total'],
                reduced['anchors'][anchor.name]['squares'],
                reduced['anchors'][anchor.name]['minimum'],
                reduced['anchors'][anchor.name]['maximum']) for anchor in design.anchors}
            reference = exact_reference(design.anchors, buckets)
        record = dict(plan=name, route=route, round=round_name, step=step,
                      evidence_digest=reduced['digest'], counts=reduced['counts'],
                      duplicates=reduced['duplicates'],
                      route_fit=dict(loss=coordinated['fit']['loss'],
                                     depths=[row['depth'] for row in coordinated['fit']['points']]),
                      exact_reference=reference, pieces=pieces, seams=seams,
                      replaceable=[row['piece'] for row in pieces if row['needs_reprint']],
                      retained=[row['piece'] for row in pieces if not row['needs_reprint']])
        with self.db:
            written = self.db.execute('INSERT OR IGNORE INTO plans VALUES(?,?,?)',
                                      (name, route, canonical(record))).rowcount
            saved = self.get(name)
            if canonical(saved) != canonical(record):
                raise ValueError('plan name already carries different decisions')
        return saved | dict(created=bool(written))

    @staticmethod
    def _planned_seams(design, pieces):
        by_name = {row['piece']: row for row in pieces}
        seams = []
        for (left_name, _, boundary), (right_name, _, _) in zip(design.pieces, design.pieces[1:]):
            left, right = by_name[left_name], by_name[right_name]
            anchor = design.anchors[boundary].name
            coord_jump = right['coordinated_depths'][0] - left['coordinated_depths'][-1]
            local_jump = right['local_depths'][0] - left['local_depths'][-1]
            seams.append(dict(left=left_name, right=right_name, anchor=anchor,
                              coordinated=dict(jump=coord_jump,
                                               left_depth=left['coordinated_depths'][-1],
                                               right_depth=right['coordinated_depths'][0],
                                               continuous=coord_jump == 0),
                              local=dict(jump=local_jump,
                                         left_depth=left['local_depths'][-1],
                                         right_depth=right['local_depths'][0],
                                         continuous=local_jump == 0)))
        return seams

    def get(self, name):
        name = identifier(name, 'replacement plan')
        row = self.db.execute('SELECT content FROM plans WHERE name=?', (name,)).fetchone()
        if row is None:
            raise ValueError('unknown replacement plan')
        return json.loads(row[0])

    def listing(self, route, limit=50):
        self.layout.desk.route(route)
        limit = integer(limit, 'limit', 1, 500)
        rows = self.db.execute('SELECT name,content FROM plans WHERE route=? ORDER BY name LIMIT ?',
                               (route, limit))
        return [dict(name=name, round=data['round'], replaceable=data['replaceable'],
                     retained=data['retained'], evidence_digest=data['evidence_digest'])
                for name, text in rows for data in [json.loads(text)]]
