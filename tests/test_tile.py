from helpers import Fixture, samples


class TestTile(Fixture):
    def test_windows_keep_consistent_digest_when_arrival_changes(self):
        original = self.survey()
        repeat = self.survey(rows=list(reversed(self.readings))+[self.readings[1]])
        self.assertEqual(repeat,original | {'created':False})
        self.assertEqual(original['count'],4)
        second = self.survey('second',self.readings[1:])
        self.assertNotEqual(original['fingerprint'],second['fingerprint'])
        self.assertEqual(self.press.desk.compare('hall','whole','second')['reused'],['obsB','obsC','obsD'])
        self.assertEqual([row['source'] for row in self.press.desk.listing('hall')],['second','whole'])

    def test_conflicting_identity_in_aborted_window_is_immutable(self):
        middle = self.readings[1]
        with self.assertRaisesRegex(ValueError,'conflicting observation obsB'):
            self.survey('broken',[middle,middle | {'depth':999}])
        self.assertEqual(self.press.desk.listing('hall'),[])
        self.survey()
        with self.assertRaisesRegex(ValueError,'already has different'):
            self.survey(rows=self.readings[:2])
        self.assertEqual(self.press.desk.describe('hall','whole')['count'],4)
        with self.assertRaisesRegex(ValueError,'unknown source'):
            self.press.desk.describe('hall','broken')

    def test_local_fit_uses_plate_geometry_and_ignores_outer_context(self):
        _,readings = samples((0,6,2,8))
        self.survey('knoll',readings)
        west = self.fit('knoll-west','west','knoll')
        east = self.fit('knoll-east','east','knoll')
        self.assertEqual([row['depth'] for row in west['tool']],[0,6])
        self.assertEqual([row['depth'] for row in east['tool']],[4,4,8])
        self.assertEqual(east['coverage']['rows'],3)
        self.assertEqual(east['loss']['loss'],[8,1])
        self.assertEqual(west['coverage']['anchors'].keys(),{'A','B'})
        report = self.press('/fit/inspect',dict(name='knoll-east'))
        self.assertEqual(report['shop_residual']['C']['mean'],[-2,1])
        self.assertEqual(report['ideal_loss']['anchors']['B'],[4,1])

    def test_support_delta_and_preflight_keep_unobserved_anchor(self):
        self.survey()
        self.survey('partial',self.readings[1:2]+self.readings[3:])
        reading = self.press.candidates.preflight('hall','east','partial')
        self.assertEqual(reading['unsupported'][0]['anchors'],['C'])
        self.assertEqual(reading['variation'][1]['flag'],'unsupported')
        change = self.press('/fit/support-delta',dict(route='hall',piece='east',first='whole',last='partial'))
        self.assertEqual([row['coverage'] for row in change['anchors']],['stable','lost','stable'])
        with self.assertRaisesRegex(ValueError,'C lacks'):
            self.fit('partial-fit','east','partial')
        self.assertEqual(self.press.candidates.listing('hall','east'),[])

    def test_candidate_names_identify_exact_grid_and_frozen_source(self):
        self.survey()
        first = self.fit()
        self.assertEqual(self.fit(),first | {'created':False})
        with self.assertRaisesRegex(ValueError,'another profile'):
            self.fit(step=3)
        reference = self.press.candidates.get('west-fit')
        self.assertEqual(reference['step'],1)
        self.assertEqual(reference['digest'],first['digest'])
        self.assertEqual(len(self.press.candidates.listing('hall','west')),1)
        self.assertEqual(self.press.candidates.listing('hall','east'),[])

    def test_csv_provenance_and_cross_source_coverage_are_readable(self):
        self.survey()
        text = self.press('/survey/export',dict(route='hall',source='whole'))['csv']
        copy = self.press('/survey/csv',dict(route='hall',source='copy',text=text))
        self.assertEqual(copy['fingerprint'],self.press.desk.describe('hall','whole')['fingerprint'])
        data = self.press('/survey/coverage',dict(route='hall',sources=['whole','copy']))
        self.assertEqual(data['coverage'][1]['total_weight'],2)
        self.assertEqual([part['source'] for part in data['coverage'][1]['sources']],['copy','whole'])
        independent = self.press('/survey/passes',dict(route='hall',source='copy'))['by_anchor']
        self.assertEqual(independent['main'][1]['mean'],[2,1])
        self.assertEqual(independent['main'][1]['rows'],1)

    def test_fitting_never_uses_zero_weight_for_uncovered_piece_start(self):
        readings = self.readings[:]
        readings[1] = readings[1] | {'weight':0,'depth':5000}
        self.survey('masked',readings)
        for tile in ('east','west'):
            with self.subTest(tile=tile), self.assertRaisesRegex(ValueError,'B lacks'):
                self.press.candidates.preview('hall',tile,'masked')
        support = self.press.candidates.preflight('hall','east','masked')
        self.assertEqual(support['unsupported'][0]['first'],'B')
        self.assertEqual(support['variation'][0]['flag'],'unsupported')
        bucket = self.press('/survey/passes',dict(route='hall',source='masked'))['by_anchor']['main'][1]
        self.assertEqual(bucket['rows'],1)
        self.assertIsNone(bucket['mean'])
