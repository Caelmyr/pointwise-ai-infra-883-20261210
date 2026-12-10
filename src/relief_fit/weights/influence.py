"""Assess how much a second traverse changes anchor evidence."""

from fractions import Fraction

from .moments import collapse, pair


def compare_passes(anchors, readings, first, last):
    left = collapse(anchors,(row for row in readings if row.pass_name==first))
    right = collapse(anchors,(row for row in readings if row.pass_name==last))
    comparison = []
    correction = Fraction()
    paired = 0
    for key,a in left.items():
        b = right[key]
        delta = None
        if a.weight and b.weight:
            change = b.mean()-a.mean()
            correction += change
            delta = pair(change)
            paired += 1
        comparison.append(dict(anchor=key,first_weight=a.weight,last_weight=b.weight,
                               first_mean=pair(a.mean()) if a.weight else None,
                               last_mean=pair(b.mean()) if b.weight else None, shift=delta))
    return dict(first=first,last=last,anchors=comparison,paired=paired,
                mean_shift=pair(correction/paired) if paired else None)


def residual_envelope(readings, depths):
    output = {}
    for sample in readings:
        if not sample.weight or sample.anchor not in depths:
            continue
        difference = sample.depth-depths[sample.anchor]
        group = output.setdefault(sample.anchor,dict(minimum=difference,maximum=difference,total=0,weight=0))
        group['minimum'] = min(group['minimum'],difference)
        group['maximum'] = max(group['maximum'],difference)
        group['weight'] += sample.weight
        group['total'] += sample.weight*difference
    return {key:group | dict(mean=pair(Fraction(group['total'],group['weight']))) for key,group in output.items()}
