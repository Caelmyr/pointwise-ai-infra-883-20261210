"""Measure fabrication seams against the map that is actually installed."""

from math import hypot


def inspect_join(left,right):
    if not left or not right:
        return dict(status='missing-piece',jump=None,left=left['piece'] if left else None,
                    right=right['piece'] if right else None)
    last,first = left['tool'][-1],right['tool'][0]
    if (last['anchor'],last['x'],left['unit'])!=(first['anchor'],first['x'],right['unit']):
        return dict(status='grid-mismatch',jump=None,left=left['piece'],right=right['piece'])
    step = first['depth']-last['depth']
    return dict(status='level' if not step else 'step',left=left['piece'],right=right['piece'],
                anchor=last['anchor'],x=last['x'],left_depth=last['depth'],right_depth=first['depth'],jump=step)


def seams(layout,route):
    snapshot = layout.snapshot(route)
    parts = list(snapshot['pieces'].items())
    rows = []
    for (left_name,left),(right_name,right) in zip(parts,parts[1:]):
        status = inspect_join(left,right)
        rows.append(status | dict(left=left_name,right=right_name))
    return dict(route=route,revision=snapshot['revision'],seams=rows,
                maximum_step=max((abs(row['jump']) for row in rows if row['jump'] is not None),default=0))


def adjacency(layout,candidate):
    design = layout.desk.route(candidate['route'])
    sides = design.neighbors(candidate['piece'])
    report = {}
    for side,name in sides.items():
        if name is None:
            report[side] = dict(status='edge',jump=None)
            continue
        old = layout.current(candidate['route'],name)
        if side=='left':
            status = inspect_join(old,candidate)
        else:
            status = inspect_join(candidate,old)
        report[side] = status | dict(neighbor=name,revision=old['revision'] if old else None)
    return dict(piece=candidate['piece'],route=candidate['route'],adjacent=report)


def surface(layout,route):
    snapshot = layout.snapshot(route)
    measurements = []
    for key,state in snapshot['pieces'].items():
        if not state:
            measurements.append(dict(piece=key,installed=False))
            continue
        points = state['tool']
        runs = []
        for first,last in zip(points,points[1:]):
            span = last['x']-first['x']
            rise = last['depth']-first['depth']
            runs.append(dict(first=first['anchor'],last=last['anchor'],span=span,rise=rise,
                             surface_mm=hypot(span,rise/10)))
        measurements.append(dict(piece=key,installed=True,revision=state['revision'],segments=runs,
                                 surface_mm=sum(row['surface_mm'] for row in runs)))
    return dict(route=route,pieces=measurements)


def changes(layout,route,piece,compare_to):
    history = layout.history(route,piece,500)
    if not history:
        raise ValueError('piece is not installed')
    live = history[0]
    before = next((entry for entry in history if entry['revision']==compare_to),None)
    if not before:
        raise ValueError('previous installation revision unknown')
    differences = [dict(anchor=row['anchor'],x=row['x'],depth_delta=row['depth']-old['depth'])
                   for row,old in zip(live['tool'],before['tool']) if row['depth']!=old['depth']]
    return dict(route=route,piece=piece,from_revision=compare_to,to_revision=live['revision'],changes=differences)
