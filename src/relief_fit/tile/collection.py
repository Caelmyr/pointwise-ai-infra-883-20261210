"""Survey intake with immutable source windows and validated identities per window."""

import hashlib
import json

from ..survey import Reading, Route, csv_read, identifier, integer, pass_summary, read_batch
from ..weights import overlap


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'))


class Desk:
    def __init__(self,db):
        self.db = db
        db.executescript('''
            CREATE TABLE IF NOT EXISTS routes (name TEXT PRIMARY KEY, template TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sources (route TEXT NOT NULL, label TEXT NOT NULL, rows TEXT NOT NULL,
              digest TEXT NOT NULL, PRIMARY KEY(route,label));
        ''')

    def register(self,data):
        route = Route.read(data)
        with self.db:
            count = self.db.execute('INSERT OR IGNORE INTO routes VALUES(?,?)',(route.name,canonical(route.json()))).rowcount
            if self.route(route.name)!=route:
                raise ValueError('route name already carries a different template')
        return route.json() | dict(created=bool(count))

    def route(self,name):
        name = identifier(name,'route')
        row = self.db.execute('SELECT template FROM routes WHERE name=?',(name,)).fetchone()
        if row is None:
            raise ValueError('unknown route')
        return Route.read(json.loads(row[0]))

    def survey(self,route,source,rows):
        route_data = self.route(route)
        source = identifier(source,'source window')
        distinct = {}
        for measurement in read_batch(route_data,rows):
            earlier = distinct.setdefault(measurement.id,measurement)
            if earlier!=measurement:
                raise ValueError(f'conflicting observation {measurement.id} in window')
        readings = [row.json() for _,row in sorted(distinct.items())]
        text = canonical(readings)
        digest = hashlib.sha256(text.encode()).hexdigest()
        with self.db:
            count = self.db.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?,?)',(route,source,text,digest)).rowcount
            current = self.describe(route,source)
            if current['fingerprint']!=digest:
                raise ValueError('source window already has different observations')
        return current | dict(created=bool(count))

    def survey_csv(self,route,source,text):
        return self.survey(route,source,csv_read(text))

    def observations(self,route,source):
        row = self.db.execute('SELECT rows,digest FROM sources WHERE route=? AND label=?',(route,source)).fetchone()
        if row is None:
            raise ValueError('unknown source window')
        return [Reading.read(data) for data in json.loads(row[0])],row[1]

    def describe(self,route,source):
        rows,digest = self.observations(route,source)
        return dict(route=route,source=source,count=len(rows),fingerprint=digest,passes=pass_summary(rows))

    def compare(self,route,first,second):
        a,_ = self.observations(route,first)
        b,_ = self.observations(route,second)
        return overlap(a,b)

    def listing(self,route,limit=50):
        self.route(route)
        limit = integer(limit,'limit',1,500)
        return [self.describe(route,name) for (name,) in self.db.execute(
            'SELECT label FROM sources WHERE route=? ORDER BY label LIMIT ?',(route,limit))]
