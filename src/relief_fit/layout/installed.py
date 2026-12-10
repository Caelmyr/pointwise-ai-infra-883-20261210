"""Track actual placement of engraved plates by work order."""

import json

from ..survey import identifier, integer


class Installed:
    def __init__(self,db,desk):
        self.db = db
        self.desk = desk
        db.executescript('''
            CREATE TABLE IF NOT EXISTS installs (revision INTEGER PRIMARY KEY AUTOINCREMENT,
                route TEXT NOT NULL, piece TEXT NOT NULL, work TEXT NOT NULL UNIQUE, output TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS install_history ON installs(route,piece,revision);
        ''')

    def adopt(self,job):
        route = self.desk.route(job['route'])
        anchors = route.window(job['piece'])
        if job['unit']!=route.cord:
            raise ValueError('depth unit does not match route')
        tool = job['tool']
        grid = [(row['anchor'], row['x']) for row in tool]
        if grid!=[(anchor.name,anchor.x) for anchor in anchors]:
            raise ValueError('tool coordinates do not match piece')
        depths = [integer(point['depth'],'embossing depth',0,10000) for point in tool]
        if depths!=sorted(depths):
            raise ValueError('depths must be nondecreasing')
        name = identifier(job['job'],'work order')
        encoded = json.dumps(job,sort_keys=True,separators=(',',':'))
        self.db.execute('INSERT OR IGNORE INTO installs(route,piece,work,output) VALUES(?,?,?,?)',
                        (route.name,job['piece'],name,encoded))
        revision,previous = self.db.execute('SELECT revision,output FROM installs WHERE work=?',(name,)).fetchone()
        if previous!=encoded:
            raise ValueError('installed work order cannot name different output')
        return dict(route=route.name,piece=job['piece'],revision=revision,job=name)

    def current(self,route,piece):
        self.desk.route(route).window(piece)
        row = self.db.execute('SELECT revision,output FROM installs WHERE route=? AND piece=? ORDER BY revision DESC LIMIT 1',
                              (route,piece)).fetchone()
        return self.unpack(row) if row else None

    @staticmethod
    def unpack(row):
        revision,text = row
        return json.loads(text) | dict(revision=revision)

    def history(self,route,piece,limit=50):
        self.desk.route(route).window(piece)
        limit = integer(limit,'limit',1,500)
        sql = 'SELECT revision,output FROM installs WHERE route=? AND piece=? ORDER BY revision DESC LIMIT ?'
        return [self.unpack(row) for row in self.db.execute(sql,(route,piece,limit))]

    def snapshot(self,route):
        design = self.desk.route(route)
        active = {}
        for name,_,_ in design.pieces:
            active[name] = self.current(route,name)
        return dict(route=route,revision=max((item['revision'] for item in active.values() if item),default=0),pieces=active)
