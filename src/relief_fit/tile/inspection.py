"""Reconcile a frozen candidate with the survey that produced it."""

from ..solver import fit_losses
from ..weights import collapse, residual_envelope


def report(candidates,name):
    profile = candidates.get(name)
    desk = candidates.desk
    route = desk.route(profile['route'])
    anchors = route.window(profile['piece'])
    readings,digest = desk.observations(profile['route'],profile['source'])
    if digest!=profile['source_digest']:
        raise ValueError('survey digest differs from the fit record')
    physical = {row['anchor']:row['depth'] for row in profile['tool']}
    loss = fit_losses(profile['fit'],collapse(anchors,readings))
    changes = residual_envelope(readings,physical)
    return dict(name=name,source=profile['source'],fingerprint=digest,ideal_loss=loss,shop_residual=changes)


def compare_support(desk,route,piece,first,last):
    design = desk.route(route)
    anchors = design.window(piece)
    start,_ = desk.observations(route,first)
    end,_ = desk.observations(route,last)
    left,right = collapse(anchors,start),collapse(anchors,end)
    changes = []
    for name,one in left.items():
        two = right[name]
        status = 'stable'
        if one.weight and not two.weight:
            status = 'lost'
        elif two.weight and not one.weight:
            status = 'added'
        elif one.weight != two.weight:
            status = 'changed'
        changes.append(dict(anchor=name,first=one.weight,last=two.weight,coverage=status))
    return dict(piece=piece,first=first,last=last,anchors=changes)
