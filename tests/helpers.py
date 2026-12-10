import sqlite3
import unittest
from fractions import Fraction

from relief_fit.application import Station
from relief_fit.probes import fixture
from relief_fit.survey import Reading, Route
from relief_fit.weights import collapse


def samples(depths=(0,2,6,8),weights=(1,1,1,1)):
    data, template = fixture()
    rows = [row | dict(depth=depth,weight=weight) for row,depth,weight in zip(template,depths,weights)]
    return Route.read(data),rows


def exact(values):
    return [Fraction(*row['depth']) for row in values]


def stats(depths=(0,2,6,8),weights=(1,1,1,1)):
    route,rows = samples(depths,weights)
    return route,collapse(route.anchors,map(Reading.read,rows))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.press = Station(self.db)
        self.template,self.readings = fixture()
        self.press('/routes/define',self.template)

    def survey(self,source='whole',rows=None):
        return self.press('/survey/import',dict(route='hall',source=source,rows=self.readings if rows is None else rows))

    def fit(self,name='west-fit',piece='west',source='whole',step=1):
        return self.press('/fit/save',dict(name=name,route='hall',piece=piece,source=source,step=step))

    def issue(self,job='press-west',candidate='west-fit'):
        return self.press('/work/issue',dict(name=job,candidate=candidate))

    def apply(self,piece,depths,name):
        _,rows = samples(depths)
        self.survey(name,rows)
        self.fit(name,piece,name)
        self.issue(name,name)
        self.press.shop.produce(name)
        return self.press.shop.install(name)
