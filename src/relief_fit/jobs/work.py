"""Issue embossing orders and record production and installation separately.

A work order is sealed at issue time against the physical revisions of its
neighbouring plates, the route template and the depth cord. If a neighbour is
revised after sealing, the order becomes ``stale`` and cannot be produced,
downloaded, received or installed: it has to be re-issued under a new name (or
explicitly superseded). Re-issuing the same order name never silently rewrites
the sealed contract.

Fabrication (press), receipt (physical plate arriving at the station) and
installation (the layout data moving to the installed revision) are separate
recorded actions. Orders that belong to a replacement set can only be
installed once every member plate has been received, so a partially replaced
route never exposes a broken tactile seam.
"""

import json

from ..layout import adjacency
from ..survey import identifier, integer
from ..tile import canonical


ISSUED, FABRICATED, RECEIVED, INSTALLED, SUPERSEDED = (
    'issued', 'fabricated', 'received', 'installed', 'superseded')
STATES = {ISSUED, FABRICATED, RECEIVED, INSTALLED, SUPERSEDED}


class Ledger:
    """Append-only ledger of physical plate events."""

    def __init__(self, db):
        self.db = db
        db.execute('''CREATE TABLE IF NOT EXISTS plate_events (
            event INTEGER PRIMARY KEY AUTOINCREMENT, route TEXT NOT NULL,
            piece TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL)''')

    def record(self, route, piece, action, detail):
        with self.db:
            self.db.execute('INSERT INTO plate_events(route,piece,action,detail) VALUES(?,?,?,?)',
                            (route, piece, action, canonical(detail)))
            number = self.db.execute('SELECT last_insert_rowid()').fetchone()[0]
        return dict(event=number, route=route, piece=piece, action=action, detail=detail)

    def history(self, route=None, piece=None, limit=100):
        limit = integer(limit, 'limit', 1, 1000)
        where, args = [], []
        if route is not None:
            where.append('route=?')
            args.append(route)
        if piece is not None:
            where.append('piece=?')
            args.append(piece)
        sql = 'SELECT event,route,piece,action,detail FROM plate_events'
        if where:
            sql += ' WHERE ' + ' AND '.join(where)
        sql += ' ORDER BY event DESC LIMIT ?'
        args.append(limit)
        return [dict(event=event, route=row_route, piece=row_piece, action=action,
                     detail=json.loads(detail))
                for event, row_route, row_piece, action, detail in self.db.execute(sql, args)]


class Shop:
    def __init__(self, db, candidates, layout, ledger=None, plans=None):
        self.db = db
        self.candidates = candidates
        self.layout = layout
        self.ledger = ledger or Ledger(db)
        self.plans = plans
        db.execute('''CREATE TABLE IF NOT EXISTS work_orders (name TEXT PRIMARY KEY,
          route TEXT NOT NULL, piece TEXT NOT NULL, state TEXT NOT NULL, content TEXT NOT NULL)''')

    def issue(self, name, candidate):
        name = identifier(name, 'work order')
        profile = self.candidates.get(candidate)
        data = {key: profile[key] for key in ('route', 'piece', 'unit', 'step', 'tool', 'loss', 'digest')}
        data.update(job=name, candidate=candidate)
        if profile.get('plan'):
            data['plan'] = profile['plan']
            data['mode'] = profile.get('mode', 'local')
        with self.db:
            existing_row = self.db.execute(
                'SELECT content FROM work_orders WHERE name=?', (name,)).fetchone()
            if existing_row is not None:
                saved = self.get(name)
                if saved['candidate'] != candidate:
                    raise ValueError('order already names a different candidate')
                return saved | dict(created=False)
            design = self.layout.desk.route(data['route'])
            join_report = adjacency(self.layout, data)
            seal = join_report['adjacent']
            data['observed_join'] = seal
            data['seal'] = dict(
                template_digest=self.layout.template_digest(data['route']),
                unit=design.cord,
                neighbors={side: None if view['status'] == 'edge' else dict(
                    piece=view.get('neighbor'), revision=view.get('revision'),
                    status=view['status'],
                    depth=view.get('left_depth') if side == 'left' else view.get('right_depth'))
                    for side, view in seal.items()})
            self.db.execute('UPDATE routes SET template=template WHERE name=?', (data['route'],))
            size = self.db.execute('INSERT OR IGNORE INTO work_orders VALUES(?,?,?,?,?)',
                                   (name, data['route'], data['piece'], ISSUED, canonical(data))).rowcount
        receipt = self.get(name) | dict(created=bool(size))
        if size:
            self.ledger.record(data['route'], data['piece'], 'issued',
                               dict(job=name, candidate=candidate, seal=data['seal']))
        return receipt

    def get(self, name):
        name = identifier(name, 'work order')
        saved = self.db.execute('SELECT state,content FROM work_orders WHERE name=?', (name,)).fetchone()
        if saved is None:
            raise ValueError('work order is unknown')
        return json.loads(saved[1]) | dict(state=saved[0])

    def seal_status(self, name):
        order = self.get(name)
        seal = order.get('seal')
        if seal is None:
            return dict(job=name, stale=False, state=order['state'], changed=[])
        changed = []
        if self.layout.template_digest(order['route']) != seal['template_digest']:
            changed.append(dict(kind='template', sealed=seal['template_digest'],
                                current=self.layout.template_digest(order['route'])))
        for side, view in seal['neighbors'].items():
            if view is None or view['status'] == 'missing-piece':
                continue
            current = self.layout.current(order['route'], view['piece'])
            current_rev = current['revision'] if current else None
            if current_rev != view['revision']:
                changed.append(dict(kind='neighbour', side=side, piece=view['piece'],
                                    sealed_revision=view['revision'], current_revision=current_rev))
        return dict(job=name, stale=bool(changed), state=order['state'], changed=changed,
                    seal=seal)

    def _guard(self, name, action):
        status = self.seal_status(name)
        if status['stale']:
            raise ValueError(
                f"work order {name} is stale after neighbour/template change {status['changed']}; "
                're-issue or supersede before ' + action)
        return status

    def produce(self, name):
        self._guard(name, 'fabrication')
        with self.db:
            current = self.get(name)
            if current['state'] == ISSUED:
                self.db.execute("UPDATE work_orders SET state=? WHERE name=?", (FABRICATED, name))
            state = self.get(name)['state']
        if state == FABRICATED:
            order = self.get(name)
            self.ledger.record(order['route'], order['piece'], 'fabricated',
                               dict(job=name, points=len(order['tool'])))
        return self.get(name)

    def receive(self, name):
        """Record that the physical pressed plate has arrived (not installed)."""
        status = self._guard(name, 'receipt')
        if status['state'] == ISSUED:
            raise ValueError('fabricate order before receiving the plate')
        with self.db:
            if status['state'] == FABRICATED:
                self.db.execute("UPDATE work_orders SET state=? WHERE name=?", (RECEIVED, name))
            order = self.get(name)
            state = order['state']
        if state == RECEIVED:
            self.ledger.record(order['route'], order['piece'], 'received',
                               dict(job=name, candidate=order['candidate']))
        return self.get(name)

    def _plan_members(self, plan):
        members = []
        for piece in plan['replaceable']:
            rows = self.db.execute(
                'SELECT name,state FROM work_orders WHERE route=? AND piece=? AND state != ? '
                "AND json_extract(content,'$.plan')=? ORDER BY name",
                (plan['route'], piece, SUPERSEDED, plan['plan'])).fetchall()
            members.append(dict(piece=piece, orders=[dict(name=name, state=state) for name, state in rows]))
        return members

    def install_plan(self, plan_name):
        """Adopt a fully received replacement set in one physical transaction."""
        plan_name = identifier(plan_name, 'replacement plan')
        plan = self.plans.get(plan_name)
        replaceable = set(plan['replaceable'])
        members = self._plan_members(plan)
        waiting, unknown, chosen = [], [], []
        for member in members:
            active = [row for row in member['orders'] if row['state'] != INSTALLED]
            if not member['orders']:
                unknown.append(member['piece'])
            elif not active:
                chosen.append(next(row['name'] for row in member['orders']
                                   if row['state'] == INSTALLED))
            elif len(active) == 1 and active[0]['state'] == RECEIVED:
                chosen.append(active[0]['name'])
            else:
                waiting.append(member['piece'])
        if unknown or waiting:
            raise ValueError(
                f'replacement set {plan_name} cannot be installed; '
                f'waiting={waiting}, unissued={unknown}')
        # Neighbour revisions inside the set are expected to move; anything
        # sealed against an external change (or a changed template) is rejected.
        for name in chosen:
            status = self.seal_status(name)
            external = [change for change in status['changed']
                        if change['kind'] == 'template'
                        or change.get('piece') not in replaceable]
            if external:
                raise ValueError(
                    f'order {name} was sealed against a neighbour/template change outside '
                    f'replacement set {plan_name}: {external}; supersede and re-issue')
        receipts = []
        with self.db:
            for name in chosen:
                order = self.get(name)
                if order['state'] == INSTALLED:
                    continue
                order.pop('state', None)
                output = self.layout.adopt(order)
                previous = self.layout.previous_revision(order['route'], order['piece'], output['revision'])
                self.db.execute("UPDATE work_orders SET state=? WHERE name=?", (INSTALLED, name))
                self.db.execute(
                    "UPDATE work_orders SET state=? WHERE route=? AND piece=? AND name != ?",
                    (SUPERSEDED, order['route'], order['piece'], name))
                receipts.append(output | (dict(superseded_revision=previous) if previous is not None else {}))
        for receipt, name in zip(receipts, chosen):
            self.ledger.record(receipt['route'], receipt['piece'], 'installed',
                               dict(job=name, revision=receipt['revision'], plan=plan_name))
        return dict(plan=plan_name, installed=receipts, seams=self._plan_seams_after(plan))

    def _plan_seams_after(self, plan):
        from ..layout import seams
        return seams(self.layout, plan['route'])['seams']

    def install(self, name):
        self._guard(name, 'installation')
        with self.db:
            order = self.get(name)
            state = order.pop('state')
            if state == SUPERSEDED:
                raise ValueError(
                    f'work order {name} is superseded; it can be read for history but never '
                    'reinstalled as the current plate')
            if state == INSTALLED:
                existing = self.layout.current(order['route'], order['piece'])
                if existing is not None and existing['job'] == name:
                    return dict(route=order['route'], piece=order['piece'],
                                revision=existing['revision'], job=name)
                raise ValueError(
                    f'work order {name} was displaced by a newer installation; '
                    'the install history retains its revision')
            if order.get('plan'):
                raise ValueError(
                    f"order {name} belongs to replacement set {order['plan']}; "
                    'install the complete set after every plate is received')
            if state == ISSUED:
                raise ValueError('fabricate order before installation')
            output = self.layout.adopt(order)
            previous = self.layout.previous_revision(order['route'], order['piece'], output['revision'])
            self.db.execute("UPDATE work_orders SET state=? WHERE name=?", (INSTALLED, name))
            self.db.execute(
                "UPDATE work_orders SET state=? WHERE route=? AND piece=? AND name != ?",
                (SUPERSEDED, order['route'], order['piece'], name))
        detail = dict(job=name, revision=output['revision'])
        if previous is not None:
            detail['superseded_revision'] = previous
        self.ledger.record(order['route'], order['piece'], 'installed', detail)
        return output

    def supersede(self, name, reason):
        name = identifier(name, 'work order')
        reason = identifier(str(reason), 'reason')
        with self.db:
            order = self.get(name)
            if order['state'] == INSTALLED:
                raise ValueError('installed orders stay in the installation history')
            if order['state'] == SUPERSEDED:
                return self.get(name)
            self.db.execute("UPDATE work_orders SET state=? WHERE name=?", (SUPERSEDED, name))
        self.ledger.record(order['route'], order['piece'], 'superseded',
                           dict(job=name, reason=reason))
        return self.get(name)

    def listing(self, route, limit=50, state=None):
        self.layout.desk.route(route)
        limit = integer(limit, 'limit', 1, 500)
        filter_sql, args = '', (route,)
        if state is not None:
            if state not in STATES:
                raise ValueError('unknown order state')
            filter_sql, args = ' AND state=?', (route, state)
        rows = self.db.execute('SELECT name,piece,state FROM work_orders WHERE route=?' + filter_sql
                               + ' ORDER BY name LIMIT ?', (*args, limit))
        return [dict(name=name, piece=piece, state=state) for name, piece, state in rows]
