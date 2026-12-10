"""Describe redundancy, coverage, and disagreement before fitting a piece."""

from collections import Counter, defaultdict

from .moments import collapse, pair


def overlap(first,second):
    before = {row.id:row for row in first}
    after = {row.id:row for row in second}
    shared = before.keys() & after.keys()
    matching, collisions = [],[]
    for name in sorted(shared):
        if before[name]==after[name]:
            matching.append(name)
        else:
            collisions.append(dict(id=name,first=before[name].json(),second=after[name].json()))
    return dict(reused=matching,conflicting=collisions,first_only=sorted(before.keys()-after.keys()),
                second_only=sorted(after.keys()-before.keys()),included=[len(first),len(second)])


def pass_balance(anchors, readings):
    buckets = defaultdict(list)
    for item in readings:
        buckets[item.pass_name].append(item)
    output = {}
    for name,group in sorted(buckets.items()):
        masses = collapse(anchors,group)
        output[name] = [dict(anchor=anchor,rows=mass.rows,weight=mass.weight,
                             mean=pair(mass.mean()) if mass.weight else None) for anchor,mass in masses.items()]
    return output


def unsupported_slices(anchors, readings, minimum):
    count = Counter(row.anchor for row in readings if row.weight>0)
    starts = []
    current = []
    for anchor in anchors:
        if count[anchor.name]<minimum:
            current.append(anchor)
        elif current:
            starts.append(current)
            current = []
    if current:
        starts.append(current)
    return [dict(first=run[0].name,last=run[-1].name,millimeters=run[-1].x-run[0].x,
                 anchors=[row.name for row in run],support=[count[row.name] for row in run]) for run in starts]


def dispersion(anchors, readings, threshold):
    groups = collapse(anchors,readings)
    rows = []
    for name,mass in groups.items():
        if not mass.weight:
            rows.append(dict(anchor=name,range=None,flag='unsupported'))
            continue
        width = mass.maximum-mass.minimum
        state = 'spread' if width>threshold else 'consistent'
        rows.append(dict(anchor=name,range=width,flag=state,mean=pair(mass.mean())))
    return rows


def source_contributions(anchors, by_batch):
    coverage = {anchor.name:[] for anchor in anchors}
    for source, readings in sorted(by_batch.items()):
        local = collapse(anchors,readings)
        for name,mass in local.items():
            if mass.rows:
                coverage[name].append(dict(source=source, rows=mass.rows, weight=mass.weight))
    return [dict(anchor=name, sources=items, total_weight=sum(item['weight'] for item in items))
            for name,items in coverage.items()]
