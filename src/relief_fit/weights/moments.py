"""Integer sufficient statistics for independent anchor measurements."""

from dataclasses import asdict, dataclass
from fractions import Fraction


@dataclass(frozen=True, slots=True)
class Mass:
    rows: int = 0
    weight: int = 0
    total: int = 0
    squares: int = 0
    minimum: int | None = None
    maximum: int | None = None

    def observe(self, row):
        if not row.weight:
            return Mass(self.rows+1,self.weight,self.total,self.squares,self.minimum,self.maximum)
        low = row.depth if self.minimum is None else min(self.minimum,row.depth)
        high = row.depth if self.maximum is None else max(self.maximum,row.depth)
        return Mass(self.rows+1,self.weight+row.weight,self.total+row.depth*row.weight,
                    self.squares+row.depth**2*row.weight,low,high)

    def combine(self,other):
        lows = [value for value in (self.minimum,other.minimum) if value is not None]
        highs = [value for value in (self.maximum,other.maximum) if value is not None]
        return Mass(self.rows+other.rows,self.weight+other.weight,self.total+other.total,self.squares+other.squares,
                    min(lows,default=None),max(highs,default=None))

    def mean(self):
        if not self.weight:
            raise ValueError('anchor has no positive weight')
        return Fraction(self.total,self.weight)

    def loss(self, depth):
        return self.squares-2*self.total*depth+self.weight*depth**2

    def view(self):
        result = asdict(self)
        if self.weight:
            mean = self.mean()
            result.update(mean=pair(mean),dispersion=pair(self.loss(mean)/self.weight))
        else:
            result.update(mean=None,dispersion=None)
        return result


def pair(value):
    exact = Fraction(value)
    return [exact.numerator,exact.denominator]


def collapse(anchors, readings):
    buckets = {anchor.name:Mass() for anchor in anchors}
    for row in readings:
        if row.anchor in buckets:
            buckets[row.anchor] = buckets[row.anchor].observe(row)
    return buckets


def combine_buckets(first, second):
    if first.keys()!=second.keys():
        raise ValueError('statistics have different anchor sets')
    return {key:item.combine(second[key]) for key,item in first.items()}


def summarize(by_anchor):
    totals = Mass()
    missing = []
    for key,mass in by_anchor.items():
        totals = totals.combine(mass)
        if mass.weight==0:
            missing.append(key)
    return dict(rows=totals.rows,weight=totals.weight,total=totals.total,missing=missing,
                anchors={name:mass.view() for name,mass in by_anchor.items()})
