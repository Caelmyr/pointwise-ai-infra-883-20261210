"""Inspect and compare exact profiles and their fabrication grids."""

from fractions import Fraction

from ..survey import integer
from ..weights import pair


def snapped(value,step):
    low = value//step
    remainder = value-low*step
    return (low+int(2*remainder>=step))*step


def tool_points(fitted,step):
    step = integer(step,'tool step',1,5000)
    rows = []
    for point in fitted['points']:
        depth = Fraction(*point['depth'])
        device = snapped(depth,step)
        rows.append(dict(anchor=point['anchor'],x=point['x'],depth=device,delta=pair(device-depth)))
    return rows


def interpolate(points,x):
    x = integer(x,'position')
    if not points or not points[0]['x']<=x<=points[-1]['x']:
        raise ValueError('position outside profile')
    for row in points:
        if row['x']==x:
            return pair(Fraction(*row['depth']))
    for first,last in zip(points,points[1:]):
        if first['x']<x<last['x']:
            shade = Fraction(x-first['x'],last['x']-first['x'])
            left,right = Fraction(*first['depth']),Fraction(*last['depth'])
            return pair(left+(right-left)*shade)
    raise ValueError('profile grid is invalid')


def compare_profiles(before,after):
    old = {(row['anchor'],row['x']):row for row in before['points']}
    new = {(row['anchor'],row['x']):row for row in after['points']}
    if old.keys()!=new.keys():
        raise ValueError('profiles have different grids')
    changes = []
    for anchor,position in sorted(old,key=lambda key:key[1]):
        a,b = old[anchor,position],new[anchor,position]
        start,end = Fraction(*a['depth']),Fraction(*b['depth'])
        if start!=end:
            changes.append(dict(anchor=anchor,x=position,first=pair(start),second=pair(end),delta=pair(end-start)))
    difference = Fraction(*after['loss'])-Fraction(*before['loss'])
    return dict(changed=changes,loss_delta=pair(difference))


def slopes(fitted):
    rows = []
    for first,last in zip(fitted['points'],fitted['points'][1:]):
        change = Fraction(*last['depth'])-Fraction(*first['depth'])
        span = last['x']-first['x']
        rows.append(dict(first=first['anchor'],last=last['anchor'],span=span,slope=pair(change/span),flat=not change))
    return rows


def fabrication_loss(buckets, points):
    loss = Fraction()
    maximum = Fraction()
    for row in points:
        depth = row['depth']
        data = buckets[row['anchor']]
        loss += data.loss(depth)
        maximum = max(maximum,abs(depth-data.mean()))
    return dict(loss=pair(loss),max_anchor_shift=pair(maximum))
