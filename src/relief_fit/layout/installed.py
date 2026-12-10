"""Track actual placement of engraved plates by work order."""

import hashlib
import json

from ..survey import identifier, integer
from ..tile import canonical


class Installed:
    def __init__(self, db, desk):
        self.db = db
        self.desk = desk
        db.executescript('''
            CREATE TABLE IF NOT EXISTS installs (revision INTEGER PRIMARY KEY AUTOINCREMENT,
                route TEXT NOT NULL, piece TEXT NOT NULL, work TEXT NOT NULL UNIQUE, output TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS install_history ON installs(route,piece,revision);
            CREATE TABLE IF NOT EXISTS retirements (route TEXT NOT NULL, piece TEXT NOT NULL,
                revision INTEGER NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(route,piece,revision));
        ''')

    def template_digest(self, route):
        row = self.db.execute('SELECT template FROM routes WHERE name=?', (route,)).fetchone()
        if row is None:
            raise ValueError('unknown route')
        return hashlib.sha256(row[0].encode()).hexdigest()

    def adopt(self, job):
        route = self.desk.route(job['route'])
        anchors = route.window(job['piece'])
        if job['unit'] != route.cord:
            raise ValueError('depth unit does not match route')
        tool = job['tool']
        grid = [(row['anchor'], row['x']) for row in tool]
        if grid != [(anchor.name, anchor.x) for anchor in anchors]:
            raise ValueError('tool coordinates do not match piece')
        depths = [integer(point['depth'], 'embossing depth', 0, 10000) for point in tool]
        if depths != sorted(depths):
            raise ValueError('depths must be nondecreasing')
        name = identifier(job['job'], 'work order')
        encoded = json.dumps(job, sort_keys=True, separators=(',', ':'))
        prior = self.current(route.name, job['piece'])
        self.db.execute('INSERT OR IGNORE INTO installs(route,piece,work,output) VALUES(?,?,?,?)',
                        (route.name, job['piece'], name, encoded))
        revision, previous = self.db.execute(
            'SELECT revision,output FROM installs WHERE work=?', (name,)).fetchone()
        if previous != encoded:
            raise ValueError('installed work order cannot name different output')
        self.db.execute('DELETE FROM retirements WHERE route=? AND piece=? AND revision=?',
                        (route.name, job['piece'], revision))
        result = dict(route=route.name, piece=job['piece'], revision=revision, job=name)
        if prior is not None and revision > prior['revision']:
            result['superseded_revision'] = prior['revision']
        return result

    def retire(self, route, piece, reason):
        current = self.current(route, piece)
        if current is None:
            raise ValueError('piece has no installed revision to retire')
        reason = identifier(str(reason), 'reason')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO retirements VALUES(?,?,?,?)',
                            (route, piece, current['revision'], reason))
        return dict(route=route, piece=piece, revision=current['revision'], reason=reason,
                    active=False)

    def is_retired(self, route, piece, revision):
        row = self.db.execute('SELECT 1 FROM retirements WHERE route=? AND piece=? AND revision=?',
                              (route, piece, revision)).fetchone()
        return row is not None

    def current(self, route, piece):
        self.desk.route(route).window(piece)
        row = self.db.execute(
            'SELECT revision,output FROM installs WHERE route=? AND piece=? ORDER BY revision DESC LIMIT 1',
            (route, piece)).fetchone()
        if row is None or self.is_retired(route, piece, row[0]):
            return None
        return self.unpack(row)

    def previous_revision(self, route, piece, revision):
        row = self.db.execute(
            'SELECT revision FROM installs WHERE route=? AND piece=? AND revision<? '
            'ORDER BY revision DESC LIMIT 1', (route, piece, revision)).fetchone()
        return row[0] if row else None

    @staticmethod
    def unpack(row):
        revision, text = row
        return json.loads(text) | dict(revision=revision)

    def history(self, route, piece, limit=50):
        self.desk.route(route).window(piece)
        limit = integer(limit, 'limit', 1, 500)
        sql = 'SELECT revision,output FROM installs WHERE route=? AND piece=? ORDER BY revision DESC LIMIT ?'
        output = []
        for row in self.db.execute(sql, (route, piece, limit)):
            entry = self.unpack(row)
            entry['retired'] = self.is_retired(route, piece, entry['revision'])
            output.append(entry)
        return output

    def snapshot(self, route):
        design = self.desk.route(route)
        active = {}
        for name, _, _ in design.pieces:
            active[name] = self.current(route, name)
        return dict(route=route, revision=max((item['revision'] for item in active.values() if item), default=0),
                    pieces=active)
