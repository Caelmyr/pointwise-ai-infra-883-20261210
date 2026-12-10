from pathlib import Path
from tempfile import TemporaryDirectory

from relief_fit.application import station
from helpers import Fixture


class TestJobs(Fixture):
    def setUp(self):
        super().setUp()
        self.survey()
        self.fit()
        self.issue()

    def test_order_status_follows_press_and_install_steps(self):
        shop = self.press.shop
        self.assertEqual(shop.get('press-west')['state'],'issued')
        with self.assertRaisesRegex(ValueError,'before installation'):
            shop.install('press-west')
        with self.assertRaisesRegex(ValueError,'before downloading'):
            self.press('/work/download',dict(name='press-west'))
        self.assertEqual(shop.produce('press-west')['state'],'fabricated')
        receipt = shop.install('press-west')
        self.assertEqual(receipt['piece'],'west')
        self.assertEqual(shop.get('press-west')['state'],'installed')
        self.assertEqual(shop.install('press-west'),receipt)
        self.assertEqual(shop.produce('press-west')['state'],'installed')

    def test_download_and_verifier_check_actual_point_list(self):
        self.press.shop.produce('press-west')
        first = self.press('/work/download',dict(name='press-west'))
        self.assertEqual(first['content'],'anchor,x,depth\nA,0,0\nB,25,2\n')
        result = self.press('/work/check-program',dict(name='press-west',text=first['content']))
        self.assertTrue(result['match'])
        changed = self.press('/work/check-program',dict(name='press-west',text=first['content'].replace('25,2','25,5')))
        self.assertEqual(changed['changes'],[dict(line=3,wanted=dict(anchor='B',x=25,depth=2),sent=dict(anchor='B',x=25,depth=5))])
        self.assertEqual(self.press('/work/download',dict(name='press-west'))['digest'],first['digest'])
        self.assertEqual(len(first['digest']),64)

    def test_bounded_press_batching_tracks_oversized_candidates(self):
        self.fit('east-fit','east')
        self.issue('press-east','east-fit')
        self.issue('duplicate-press','west-fit')
        result = self.press('/work/batches',dict(route='hall',capacity=4))
        self.assertEqual([group['points'] for group in result['batches']],[2,3,2])
        result = self.press('/work/batches',dict(route='hall',capacity=2))
        self.assertEqual(result['oversized'],['press-east'])
        self.assertEqual(len(result['batches']),2)
        self.press.shop.produce('duplicate-press')
        pending = self.press.shop.listing('hall',state='issued')
        self.assertEqual([row['name'] for row in pending],['press-east','press-west'])

    def test_work_order_observation_and_program_stay_bound_to_the_candidate(self):
        self.fit('east-fit','east')
        issue = self.issue('press-east','east-fit')
        self.assertEqual(issue['observed_join']['left']['status'],'missing-piece')
        self.press.shop.produce('press-west')
        self.press.shop.install('press-west')
        again = self.issue('press-east','east-fit')
        self.assertFalse(again['created'])
        self.assertEqual(again['observed_join'],issue['observed_join'])
        self.assertEqual(self.press('/fit/join-preview',dict(name='east-fit'))['adjacent']['left']['status'],'level')
        with self.assertRaisesRegex(ValueError,'different candidate'):
            self.issue('press-east','west-fit')

    def test_dry_run_reports_depth_and_rate_excess(self):
        move = self.press('/work/travel',dict(name='press-west'))
        self.assertEqual(move['ticks'],2)
        self.assertEqual(move['deepest'],2)
        self.assertGreater(move['total_mm'],25)
        safe = self.press('/work/dry-run',dict(name='press-west',ceiling=2,maximum_jump=2))
        self.assertTrue(safe['can_press'])
        invalid = self.press('/work/dry-run',dict(name='press-west',ceiling=1,maximum_jump=1))
        self.assertFalse(invalid['can_press'])
        self.assertEqual(invalid['depth_failures'],[dict(anchor='B',depth=2)])
        self.assertEqual(invalid['move_failures'][0]['vertical'],2)

    def test_work_and_installation_survive_station_restart(self):
        with TemporaryDirectory() as path:
            file = Path(path)/'shop.db'
            with station(file) as first:
                first('/routes/define',self.template)
                first.desk.survey('hall','west',self.readings[:2])
                first.candidates.create('fit','hall','west','west')
                first.shop.issue('batch','fit')
                first.shop.produce('batch')
                text = first('/work/download',dict(name='batch'))
            with station(file) as opened:
                self.assertEqual(opened('/work/download',dict(name='batch')),text)
                receipt = opened.shop.install('batch')
                self.assertEqual(opened.layout.current('hall','west')['revision'],receipt['revision'])
                self.assertEqual(opened.shop.get('batch')['state'],'installed')
