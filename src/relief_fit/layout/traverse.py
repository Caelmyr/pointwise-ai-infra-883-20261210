"""Trace a finger path across actual plates and report geometric discontinuities."""

from ..survey import integer
from .joins import inspect_join


def traverse(layout,route,first,last):
    first,last = integer(first,'first position'),integer(last,'last position')
    if last<first:
        raise ValueError('traverse direction follows increasing positions')
    design = layout.desk.route(route)
    if first<design.anchors[0].x or last>design.anchors[-1].x:
        raise ValueError('traverse outside route')
    states = layout.snapshot(route)['pieces']
    visited, blockers = [],[]
    previous = None
    for key,start,stop in design.pieces:
        left,right = design.anchors[start].x,design.anchors[stop].x
        if left>last or right<first:
            continue
        current = states[key]
        visited.append(dict(piece=key,from_x=max(first,left),to_x=min(last,right),installed=current is not None))
        if current is None:
            blockers.append(dict(reason='uninstalled',piece=key,x=max(first,left)))
        if previous is not None and current is not None:
            detail = inspect_join(previous,current)
            if detail['status']!='level':
                blockers.append(dict(reason=detail['status'],detail=detail,x=left))
        previous = current
    return dict(route=route,from_x=first,to_x=last,visited=visited,passable=not blockers,blockers=blockers)
