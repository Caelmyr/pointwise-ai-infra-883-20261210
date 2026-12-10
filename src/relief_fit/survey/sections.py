"""Locate survey anchors and recommend a window for a tape-measure crew."""

from .template import integer


def survey_window(route,center,radius):
    center = integer(center,'window center')
    radius = integer(radius,'window radius')
    selected = [row for row in route.anchors if abs(row.x-center)<=radius]
    nearest = min(route.anchors,key=lambda row:(abs(row.x-center),row.x))
    covered = {row.name for row in selected}
    shape = []
    for piece,first,last in route.pieces:
        common = [row.name for row in route.anchors[first:last+1] if row.name in covered]
        if common:
            shape.append(dict(piece=piece,anchors=common))
    return dict(anchors=[row.json() for row in selected],nearest=nearest.json(),pieces=shape)
