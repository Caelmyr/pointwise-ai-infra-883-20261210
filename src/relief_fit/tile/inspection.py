"""Reconcile a frozen candidate with the survey that produced it."""

from ..survey import Reading
from ..solver import fit_losses
from ..weights import collapse, residual_envelope


def report(candidates, name):
    profile = candidates.get(name)
    desk = candidates.desk
    route = desk.route(profile['route'])
    anchors = route.anchors if profile.get('route_fit') else route.window(profile['piece'])
    if 'round' in profile:
        reduced = candidates.rounds.get(profile['route'], profile['round'])
        digest = reduced['digest']
        valid = {anchor.name for anchor in anchors}
        readings = [Reading.read(item) for item in reduced['observations']
                    if item['anchor'] in valid]
    else:
        readings, digest = desk.observations(profile['route'], profile['source'])
    if digest != profile['source_digest']:
        raise ValueError('survey digest differs from the fit record')
    physical = {row['anchor']: row['depth'] for row in profile['tool']}
    loss = fit_losses(profile['fit'], collapse(anchors, readings))
    changes = residual_envelope(readings, physical)
    return dict(name=name, source=profile['source'], fingerprint=digest,
                ideal_loss=loss, shop_residual=changes)


def compare_support(desk, route, piece, first, last):
    anchors = desk.route(route).window(piece)
    start, _ = desk.observations(route, first)
    end, _ = desk.observations(route, last)
    left, right = collapse(anchors, start), collapse(anchors, end)
    changes = []
    for name, one in left.items():
        two = right[name]
        status = 'stable'
        if one.weight and not two.weight:
            status = 'lost'
        elif two.weight and not one.weight:
            status = 'added'
        elif one.weight != two.weight:
            status = 'changed'
        changes.append(dict(anchor=name, first=one.weight, last=two.weight, coverage=status))
    return dict(piece=piece, first=first, last=last, anchors=changes)
