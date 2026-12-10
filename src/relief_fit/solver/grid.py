"""Read an exact relief profile at a shop's requested sample locations."""

from fractions import Fraction

from ..survey import integer
from ..weights import pair


def gauge(fitted,interval):
    interval = integer(interval,'gauge interval',1,1000000)
    points = fitted['points']
    if not points:
        raise ValueError('missing profile points')
    first,last = points[0]['x'],points[-1]['x']
    if (last-first)//interval>20000:
        raise ValueError('gauge has too many sample positions')
    positions = list(range(first,last,interval))+[last]
    current = 0
    output = []
    for position in positions:
        while current+1<len(points) and points[current+1]['x']<=position:
            current += 1
        a = points[current]
        depth = Fraction(*a['depth'])
        if a['x']!=position:
            b = points[current+1]
            depth += (Fraction(*b['depth'])-depth)*Fraction(position-a['x'],b['x']-a['x'])
        output.append(dict(x=position,depth=pair(depth)))
    return dict(interval=interval,samples=output)


def staircase(points,step):
    if not points:
        return []
    sections = []
    first = last = points[0]
    for point in points[1:]:
        if point['depth']!=last['depth']:
            sections.append(dict(start=first['x'],stop=last['x'],tool_depth=last['depth'],climb=point['depth']-last['depth']))
            first = point
        last = point
    sections.append(dict(start=first['x'],stop=last['x'],tool_depth=last['depth'],climb=0))
    if any(row['tool_depth']%step for row in sections):
        raise ValueError('pressure program is off machine grid')
    return sections
