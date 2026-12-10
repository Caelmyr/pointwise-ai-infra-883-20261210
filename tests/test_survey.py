from relief_fit.survey import Reading, Route, csv_read, identifier, integer, pass_summary, read_batch, survey_window, write_csv
from helpers import Fixture


class TestSurvey(Fixture):
    def test_template_orders_pieces_and_maps_boundary_anchor(self):
        reverse = self.template | dict(pieces=list(reversed(self.template['pieces'])))
        route = Route.read(reverse)
        self.assertEqual(route.json(),Route.read(self.template).json())
        self.assertEqual([x.name for x in route.window('west')],['A','B'])
        self.assertEqual([x.name for x in route.window('east')],['B','C','D'])
        self.assertEqual(route.neighbors('west'),dict(left=None,right='east'))
        self.assertEqual(route.neighbors('east'),dict(left='west',right=None))
        drawing = route.sketch()
        self.assertEqual(drawing['length'],75)
        self.assertEqual(drawing['unit'],'mm-tenths')
        self.assertEqual(drawing['pieces'][1]['first'],25)

    def test_template_rejects_gap_overlap_and_wrong_unit(self):
        left,right = self.template['pieces']
        for variant in [dict(pieces=[left,right | {'first':'C'}]),dict(pieces=[left | {'last':'C'},right]),
                        dict(pieces=[left]),dict(cord='mm'),dict(pieces=[left,right | {'last':'Z'}])]:
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                Route.read(self.template | variant)
        root = Route.read(self.template)
        with self.assertRaisesRegex(ValueError,'unknown piece'):
            root.window('unbuilt')
        with self.assertRaisesRegex(ValueError,'unknown piece'):
            root.neighbors('unbuilt')

    def test_coordinate_identity_and_order_are_validated(self):
        first,second,*rest = self.template['anchors']
        for variant in [second | {'x':0},second | {'x':True},second | {'name':'A'},second | {'name':'a b'}]:
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                Route.read(self.template | dict(anchors=[first,variant,*rest]))
        self.assertEqual(integer(0,'count'),0)
        self.assertEqual(identifier('p-6.a_','lot'),'p-6.a_')
        with self.assertRaisesRegex(ValueError,'count'):
            integer(False,'count')
        with self.assertRaisesRegex(ValueError,'lot'):
            identifier('a\nb','lot')

    def test_readings_keep_zero_weight_but_reject_negative_and_foreign_anchor(self):
        route = Route.read(self.template)
        readings = read_batch(route,self.readings+[self.readings[0] | {'id':'ignored','weight':0}])
        self.assertEqual(readings[-1].weight,0)
        self.assertEqual(readings[0].pass_name,'main')
        with self.assertRaisesRegex(ValueError,'outside'):
            read_batch(route,[self.readings[0] | {'anchor':'E'}])
        with self.assertRaisesRegex(ValueError,'weight'):
            read_batch(route,[self.readings[0] | {'weight':-1}])
        with self.assertRaisesRegex(ValueError,'depth'):
            Reading.read(self.readings[0] | {'depth':5001})

    def test_csv_round_trip_and_precise_shape_errors(self):
        entries = [Reading.read(row) for row in self.readings]
        text = write_csv(entries)
        self.assertEqual(csv_read(text),[entry.json() for entry in entries])
        self.assertIn('obsB,B,2,1,main\n',text)
        with self.assertRaisesRegex(ValueError,'line 2'):
            csv_read('id,anchor,depth,weight,pass_name\na,A,machine,2,scan\n')
        with self.assertRaisesRegex(ValueError,'line 2'):
            csv_read('id,anchor,depth,weight,pass_name\na,A,2,3,scan,extra\n')
        with self.assertRaisesRegex(ValueError,'requires'):
            csv_read('id,anchor,depth,weight,depth\n')

    def test_pass_summary_tracks_per_pass_coverage_and_zeros(self):
        rows = [Reading.read(row) for row in self.readings]
        rows.append(Reading.read(self.readings[1] | {'id':'extra','pass_name':'repeat','depth':10,'weight':0}))
        first,other = pass_summary(rows)
        self.assertEqual(first['anchors'],list('ABCD'))
        self.assertEqual((first['minimum'],first['maximum']),(0,8))
        self.assertEqual(other['anchors'],['B'])
        self.assertEqual(other['zero_weight'],1)
        self.assertEqual(other['pass_name'],'repeat')
        self.assertEqual(sum(item['rows'] for item in (first,other)),5)

    def test_measure_window_contains_join_in_both_pieces(self):
        route = Route.read(self.template)
        near = survey_window(route,24,2)
        self.assertEqual(near['nearest']['name'],'B')
        self.assertEqual(near['anchors'],[dict(name='B',x=25)])
        self.assertEqual([row['piece'] for row in near['pieces']],['west','east'])
        self.assertTrue(all(row['anchors']==['B'] for row in near['pieces']))
        none = survey_window(route,100,10)
        self.assertEqual(none['anchors'],[])
        self.assertEqual(none['nearest']['name'],'D')
