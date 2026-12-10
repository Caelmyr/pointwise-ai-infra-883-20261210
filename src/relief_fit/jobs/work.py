"""Issue embossing orders and record production and installation separately."""

import json

from ..layout import adjacency
from ..survey import identifier, integer
from ..tile import canonical


class Shop:
    def __init__(self,db,candidates,layout):
        self.db = db
        self.candidates = candidates
        self.layout = layout
        db.execute('''CREATE TABLE IF NOT EXISTS work_orders (name TEXT PRIMARY KEY,
          route TEXT NOT NULL, piece TEXT NOT NULL, state TEXT NOT NULL, content TEXT NOT NULL)''')

    def issue(self,name,candidate):
        name = identifier(name,'work order')
        profile = self.candidates.get(candidate)
        data = {key:profile[key] for key in ('route','piece','unit','step','tool','loss','digest')}
        data.update(job=name,candidate=candidate)
        with self.db:
            self.db.execute('UPDATE routes SET template=template WHERE name=?',(data['route'],))
            data['observed_join'] = adjacency(self.layout,data)['adjacent']
            size = self.db.execute('INSERT OR IGNORE INTO work_orders VALUES(?,?,?,?,?)',
                                   (name,data['route'],data['piece'],'issued',canonical(data))).rowcount
            saved = self.get(name)
            if saved['candidate']!=candidate:
                raise ValueError('order already names a different candidate')
        return saved | dict(created=bool(size))

    def get(self,name):
        name = identifier(name,'work order')
        saved = self.db.execute('SELECT state,content FROM work_orders WHERE name=?',(name,)).fetchone()
        if saved is None:
            raise ValueError('work order is unknown')
        return json.loads(saved[1]) | dict(state=saved[0])

    def produce(self,name):
        with self.db:
            self.db.execute('UPDATE work_orders SET state=state WHERE name=?',(name,))
            current = self.get(name)
            if current['state']=='issued':
                self.db.execute("UPDATE work_orders SET state='fabricated' WHERE name=?",(name,))
            return self.get(name)

    def install(self,name):
        with self.db:
            self.db.execute('UPDATE work_orders SET state=state WHERE name=?',(name,))
            state = self.get(name)
            if state.pop('state')=='issued':
                raise ValueError('fabricate order before installation')
            output = self.layout.adopt(state)
            self.db.execute("UPDATE work_orders SET state='installed' WHERE name=?",(name,))
        return output

    def listing(self,route,limit=50,state=None):
        self.layout.desk.route(route)
        limit = integer(limit,'limit',1,500)
        filter_sql,args = '',(route,)
        if state is not None:
            if state not in ('issued','fabricated','installed'):
                raise ValueError('unknown order state')
            filter_sql,args = ' AND state=?',(route,state)
        rows = self.db.execute('SELECT name,piece,state FROM work_orders WHERE route=?'+filter_sql+' ORDER BY name LIMIT ?',(*args,limit))
        return [dict(name=name,piece=piece,state=state) for name,piece,state in rows]
