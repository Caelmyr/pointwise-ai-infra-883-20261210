"""Weighted least-squares profiles on ordered anchors."""

from dataclasses import dataclass
from fractions import Fraction

from ..weights import Mass, pair


@dataclass(frozen=True, slots=True)
class Pool:
    first: int
    stop: int
    mass: Mass

    def precedes(self, other):
        return self.mass.total*other.mass.weight<=other.mass.total*self.mass.weight

    def join(self,other):
        if self.stop!=other.first:
            raise ValueError('pools are not adjacent')
        return Pool(self.first,other.stop,self.mass.combine(other.mass))


def pools(buckets):
    ordered = list(buckets.items())
    stack = []
    for index,(key,mass) in enumerate(ordered):
        if not mass.weight:
            raise ValueError(f'anchor {key} lacks positive weight')
        stack.append(Pool(index,index+1,mass))
        while len(stack)>1 and not stack[-2].precedes(stack[-1]):
            last = stack.pop()
            stack[-1] = stack[-1].join(last)
    return stack


def fit(anchors,buckets):
    names = [anchor.name for anchor in anchors]
    if set(names)!=buckets.keys():
        raise ValueError('fit buckets do not match anchors')
    ordered = {name:buckets[name] for name in names}
    active = pools(ordered)
    points = []
    blocks = []
    cost = Fraction()
    for index,block in enumerate(active):
        fitted = block.mass.mean()
        loss = block.mass.loss(fitted)
        blocks.append(dict(first=names[block.first],last=names[block.stop-1],
                           depth=pair(fitted),weight=block.mass.weight,loss=pair(loss)))
        cost += loss
        for item in anchors[block.first:block.stop]:
            mass = buckets[item.name]
            points.append(dict(anchor=item.name,x=item.x,depth=pair(fitted),weight=mass.weight,
                               shift=pair(fitted-mass.mean()),block=index))
    return dict(points=points,pools=blocks,loss=pair(cost))


def fit_losses(fit_result, masses):
    fitted = {row['anchor']:Fraction(*row['depth']) for row in fit_result['points']}
    if fitted.keys()!=masses.keys():
        raise ValueError('loss requires the fit anchor set')
    losses = {name:pair(mass.loss(fitted[name])) for name,mass in masses.items()}
    return dict(anchors=losses,total=pair(sum(Fraction(*loss) for loss in losses.values())))


def largest_moves(fit_result, limit):
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError('limit must be 1–100')
    points = sorted(fit_result['points'],key=lambda row:(-abs(Fraction(*row['shift'])),row['x']))
    return [dict(anchor=row['anchor'],shift=row['shift'],depth=row['depth'],weight=row['weight']) for row in points[:limit]]
