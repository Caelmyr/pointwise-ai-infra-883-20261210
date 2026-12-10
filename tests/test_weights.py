from fractions import Fraction

from relief_fit.survey import Reading
from relief_fit.weights import Mass, collapse, combine_buckets, compare_passes, dispersion, overlap, pass_balance, residual_envelope, summarize, unsupported_slices
from helpers import Fixture, samples


class TestWeights(Fixture):
    def test_moments_use_exact_integer_weight_and_loss(self):
        route,base = samples()
        first = Reading.read(base[1] | dict(depth=2,weight=3))
        second = Reading.read(base[1] | dict(depth=6,weight=1,id='other'))
        data = collapse(route.anchors,[first,second])['B']
        self.assertEqual(data.weight,4)
        self.assertEqual(data.total,12)
        self.assertEqual(data.squares,48)
        self.assertEqual(data.mean(),Fraction(3))
        self.assertEqual(data.loss(Fraction(3)),12)
        self.assertEqual(data.view()['dispersion'],[3,1])
        self.assertEqual((data.minimum,data.maximum),(2,6))

    def test_merge_exact_under_reordering_and_chunk_tail(self):
        route,base = samples()
        augmented = base+[base[0] | dict(id='zero',weight=0,depth=5000)]
        observations = list(map(Reading.read,augmented))
        full = collapse(route.anchors,observations)
        local = [collapse(route.anchors,window) for window in [observations[:2],observations[2:4],observations[4:]]]
        actual = combine_buckets(local[2],combine_buckets(local[0],local[1]))
        self.assertEqual(actual,full)
        self.assertEqual(actual['A'].maximum,0)
        self.assertEqual(actual['A'].rows,2)
        self.assertEqual(actual['A'].weight,1)
        with self.assertRaisesRegex(ValueError,'anchor sets'):
            combine_buckets(actual,{'A':Mass()})

    def test_no_positive_weight_reports_missing_without_fake_mean(self):
        route,base = samples(weights=(1,0,0,1))
        rows = list(map(Reading.read,base))
        totals = summarize(collapse(route.anchors,rows))
        self.assertEqual(totals['rows'],4)
        self.assertEqual(totals['weight'],2)
        self.assertEqual(totals['missing'],['B','C'])
        self.assertIsNone(totals['anchors']['B']['mean'])
        self.assertEqual(unsupported_slices(route.anchors,rows,1),[dict(first='B',last='C',millimeters=25,anchors=['B','C'],support=[0,0])])
        with self.assertRaisesRegex(ValueError,'positive'):
            Mass().mean()

    def test_overlap_distinguishes_duplicate_and_conflicting_identity(self):
        a,b,c,d = map(Reading.read,self.readings)
        altered = Reading.read(b.json() | dict(depth=9))
        result = overlap([a,b,c],[a,altered,d])
        self.assertEqual(result['reused'],['obsA'])
        self.assertEqual(result['conflicting'][0]['id'],'obsB')
        self.assertEqual(result['conflicting'][0]['second']['depth'],9)
        self.assertEqual(result['first_only'],['obsC'])
        self.assertEqual(result['second_only'],['obsD'])
        self.assertEqual(result['included'],[3,3])

    def test_dispersion_is_per_anchor_not_whole_window(self):
        route,base = samples()
        extra = base[0] | dict(id='cloud',depth=9,weight=3,pass_name='repeat')
        rows = list(map(Reading.read,base[:3]+[extra]))
        reports = dispersion(route.anchors,rows,8)
        self.assertEqual(reports[0]['flag'],'spread')
        self.assertEqual(reports[0]['mean'],[27,4])
        self.assertEqual(reports[1]['range'],0)
        self.assertEqual(reports[3]['flag'],'unsupported')
        self.assertEqual(pass_balance(route.anchors,rows)['repeat'][0]['weight'],3)
        self.assertIsNone(pass_balance(route.anchors,rows)['repeat'][2]['mean'])

    def test_pass_shift_does_not_use_missing_pairs(self):
        route,base = samples()
        rows = list(map(Reading.read,base+[base[1] | dict(id='new-b',depth=9,pass_name='repeat'),
                                           base[3] | dict(id='new-d',depth=7,pass_name='repeat')]))
        compared = compare_passes(route.anchors,rows,'main','repeat')
        self.assertEqual(compared['paired'],2)
        self.assertEqual(compared['mean_shift'],[3,1])
        self.assertIsNone(compared['anchors'][0]['shift'])
        self.assertEqual(compared['anchors'][1]['shift'],[7,1])
        self.assertEqual(compared['anchors'][3]['shift'],[-1,1])
        self.assertIsNone(compare_passes(route.anchors,rows,'main','absent')['mean_shift'])

    def test_residual_ledger_excludes_zero_weight_readings(self):
        one = self.readings[1] | dict(depth=10,weight=2,id='one')
        two = self.readings[1] | dict(depth=2,weight=1,id='two')
        skipped = one | dict(id='skipped',depth=5000,weight=0)
        support = list(map(Reading.read,[one,two,skipped,self.readings[0]]))
        report = residual_envelope(support,{'B':4})
        self.assertEqual(set(report),{'B'})
        self.assertEqual(report['B']['minimum'],-2)
        self.assertEqual(report['B']['maximum'],6)
        self.assertEqual(report['B']['mean'],[10,3])
        self.assertEqual(report['B']['weight'],3)
