"""Build individual plates from the chosen survey window."""

import hashlib
import json

from ..solver import fabrication_loss, fit, tool_points
from ..survey import identifier, integer
from ..weights import collapse, dispersion, summarize, unsupported_slices
from .collection import canonical


class Candidates:
    def __init__(self,db,desk):
        self.db = db
        self.desk = desk
        db.execute('''CREATE TABLE IF NOT EXISTS candidates (
            name TEXT PRIMARY KEY,route TEXT NOT NULL,piece TEXT NOT NULL,content TEXT NOT NULL)''')

    def preview(self,route,piece,source,step=1):
        design = self.desk.route(route)
        anchors = design.window(piece)
        rows,digest = self.desk.observations(route,source)
        buckets = collapse(anchors,rows)
        view = summarize(buckets)
        baseline = fit(anchors,buckets)
        output = tool_points(baseline,step)
        return dict(route=route,piece=piece,source=source,source_digest=digest,unit=design.cord,step=step,
                    coverage=view,fit=baseline,tool=output,loss=fabrication_loss(buckets,output))

    def preflight(self,route,piece,source,minimum=1,threshold=10):
        design = self.desk.route(route)
        anchors = design.window(piece)
        readings,_ = self.desk.observations(route,source)
        minimum = integer(minimum,'support threshold',1,20000)
        threshold = integer(threshold,'depth threshold',0,5000)
        return dict(route=route,piece=piece, unsupported=unsupported_slices(anchors,readings,minimum),
                    variation=dispersion(anchors,readings,threshold))

    def create(self,name,route,piece,source,step=1):
        name = identifier(name,'candidate name')
        record = self.preview(route,piece,source,step)
        record['digest'] = hashlib.sha256(canonical(record).encode()).hexdigest()
        with self.db:
            written = self.db.execute('INSERT OR IGNORE INTO candidates VALUES(?,?,?,?)',
                                      (name,route,piece,canonical(record))).rowcount
            existing = self.get(name)
            if existing['digest']!=record['digest']:
                raise ValueError('candidate already names another profile')
        return existing | dict(created=bool(written))

    def get(self,name):
        name = identifier(name,'candidate name')
        result = self.db.execute('SELECT content FROM candidates WHERE name=?',(name,)).fetchone()
        if not result:
            raise ValueError('unknown candidate')
        return json.loads(result[0]) | dict(name=name)

    def listing(self,route,piece,limit=50):
        design = self.desk.route(route)
        design.window(piece)
        limit = integer(limit,'limit',1,500)
        rows = self.db.execute('SELECT name,content FROM candidates WHERE route=? AND piece=? ORDER BY name LIMIT ?',
                               (route,piece,limit))
        return [dict(name=name,source=data['source'], digest=data['digest'],loss=data['loss'])
                for name,text in rows for data in [json.loads(text)]]
