"""Batch fits, replacement plans, sealed orders and physical plate lifecycle."""

from pathlib import Path
from tempfile import TemporaryDirectory

from relief_fit.application import station
from helpers import Fixture


def row(id_, anchor, depth, weight=1, pass_name='main'):
    return dict(id=id_, anchor=anchor, depth=depth, weight=weight, pass_name=pass_name)


KNOLL = [row('oA', 'A', 0), row('oB', 'B', 6), row('oC', 'C', 2), row('oD', 'D', 8)]


class KnollBase(Fixture):
    def install_legacy_west(self):
        self.press.desk.survey('hall', 'legacy', [row('lA', 'A', 0), row('lB', 'B', 6)])
        self.press.candidates.create('leg-west', 'hall', 'west', source='legacy')
        self.press.shop.issue('leg-job', 'leg-west')
        self.press.shop.produce('leg-job')
        return self.press.shop.install('leg-job')

    def reduce_partition_x(self, name='round-x'):
        self.press.desk.survey('hall', 'x1', KNOLL[0:2])
        self.press.desk.survey('hall', 'x2', KNOLL[1:3])
        self.press.desk.survey('hall', 'x3', KNOLL[3:4])
        return self.press.rounds.save('hall', name, ['x1', 'x2', 'x3'])

    def reduce_partition_y(self, name='round-y'):
        self.press.desk.survey('hall', 'y1', list(reversed(KNOLL[2:])))
        self.press.desk.survey('hall', 'y2', list(reversed(KNOLL[0:3])))
        return self.press.rounds.save('hall', name, ['y1', 'y2'])


class TestBatchFits(KnollBase):
    def test_partition_and_arrival_order_yield_identical_evidence_and_fit(self):
        first = self.reduce_partition_x()
        second = self.reduce_partition_y()
        self.assertEqual(first['digest'], second['digest'])
        self.assertEqual(first['counts']['duplicate_rows'], 1)
        fit_x = self.press.candidates.preview_route('hall', round_name='round-x')
        fit_y = self.press.candidates.preview_route('hall', round_name='round-y')
        self.assertEqual([p['depth'] for p in fit_x['tool']], [0, 4, 4, 8])
        self.assertEqual(fit_x['fit']['loss'], fit_y['fit']['loss'])
        self.assertEqual(fit_x['tool'], fit_y['tool'])

    def test_candidate_lists_exact_fit_shop_points_scope_and_loss(self):
        self.reduce_partition_x()
        saved = self.press.candidates.create('east-batch', 'hall', 'east', round_name='round-x')
        self.assertEqual([p['depth'] for p in saved['tool']], [4, 4, 8])
        self.assertEqual(saved['loss']['loss'], [8, 1])
        self.assertEqual(saved['evidence']['counts']['distinct'], 4)
        self.assertEqual(saved['evidence']['anchors']['B']['weight'], 1)
        inspection = self.press('/fit/inspect', dict(name='east-batch'))
        self.assertEqual(inspection['ideal_loss']['total'], [8, 1])

    def test_plan_compares_coordinated_and_local_seams_and_dispositions(self):
        legacy = self.install_legacy_west()
        self.reduce_partition_x()
        plan = self.press.plans.build('plan-2', 'hall', 'round-x')
        self.assertEqual(plan['exact_reference']['loss'], [8, 1])
        west, east = plan['pieces']
        self.assertEqual(west['disposition'], 'reprint')
        self.assertEqual(west['installed_revision'], legacy['revision'])
        self.assertEqual(west['local_depths'], [0, 6])
        self.assertEqual(west['coordinated_depths'], [0, 4])
        self.assertEqual(east['disposition'], 'new')
        seam = plan['seams'][0]
        self.assertTrue(seam['coordinated']['continuous'])
        self.assertFalse(seam['local']['continuous'])
        self.assertEqual(seam['local']['jump'], -2)


class TestSealedLifecycle(KnollBase):
    def _issue_set(self, plan='plan-2'):
        record = self.press.plans.get(plan)
        for piece in record['pieces']:
            self.press.shop.issue('set-' + piece['piece'], piece['coordinated_candidate'])
            self.press.shop.produce('set-' + piece['piece'])

    def test_replacement_set_waits_for_full_receipt_then_installs_atomically(self):
        self.install_legacy_west()
        self.reduce_partition_x()
        self.press.plans.build('plan-2', 'hall', 'round-x')
        self._issue_set()
        self.press.shop.receive('set-west')
        with self.assertRaisesRegex(ValueError, 'replacement set'):
            self.press.shop.install('set-west')
        with self.assertRaisesRegex(ValueError, 'cannot be installed'):
            self.press.shop.install_plan('plan-2')
        self.press.shop.receive('set-east')
        result = self.press.shop.install_plan('plan-2')
        self.assertEqual(result['seams'][0]['jump'], 0)
        self.assertEqual(result['seams'][0]['left_depth'], 4)
        self.assertEqual(self.press.shop.get('leg-job')['state'], 'superseded')
        self.assertEqual(self.press.shop.get('set-west')['state'], 'installed')

    def test_sealed_order_becomes_stale_when_neighbour_is_revised(self):
        self.install_legacy_west()
        self.reduce_partition_x()
        self.press.plans.build('plan-2', 'hall', 'round-x')
        self.press.desk.survey('hall', 'tweak', [row('tB', 'B', 4), row('tC', 'C', 2), row('tD', 'D', 8)])
        self.press.candidates.create('east-tweak', 'hall', 'east', source='tweak')
        order = self.press.shop.issue('east-pending', 'east-tweak')
        sealed_rev = order['seal']['neighbors']['left']['revision']
        self.press.desk.survey('hall', 'west3', [row('w3A', 'A', 0), row('w3B', 'B', 5)])
        self.press.candidates.create('west3', 'hall', 'west', source='west3')
        self.press.shop.issue('west3-job', 'west3')
        self.press.shop.produce('west3-job')
        new_rev = self.press.shop.install('west3-job')['revision']
        self.assertNotEqual(sealed_rev, new_rev)
        status = self.press.shop.seal_status('east-pending')
        self.assertTrue(status['stale'])
        for action in (self.press.shop.produce, self.press.shop.receive, self.press.shop.install):
            with self.assertRaisesRegex(ValueError, 'stale'):
                action('east-pending')
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.press('/work/download', dict(name='east-pending'))
        self.press.shop.supersede('east-pending', 'neighbour-change')
        realigned = self.press.shop.issue('east-realigned', 'east-tweak')
        self.assertEqual(realigned['seal']['neighbors']['left']['revision'], new_rev)
        self.assertFalse(self.press.shop.seal_status('east-realigned')['stale'])

    def test_superseded_order_cannot_be_reinstalled_after_restart(self):
        with TemporaryDirectory() as folder:
            db = Path(folder) / 'shop.db'
            with station(db) as first:
                first('/routes/define', self.template)
                first.desk.survey('hall', 'legacy', [row('lA', 'A', 0), row('lB', 'B', 6)])
                first.candidates.create('leg-west', 'hall', 'west', source='legacy')
                first.shop.issue('leg-job', 'leg-west')
                first.shop.produce('leg-job')
                first.shop.install('leg-job')
                first.desk.survey('hall', 'next', [row('nA', 'A', 0), row('nB', 'B', 5)])
                first.candidates.create('west-next', 'hall', 'west', source='next')
                first.shop.issue('next-job', 'west-next')
                first.shop.produce('next-job')
                first.shop.install('next-job')
            with station(db) as reopened:
                self.assertEqual(reopened.shop.get('leg-job')['state'], 'superseded')
                with self.assertRaisesRegex(ValueError, 'superseded'):
                    reopened.shop.install('leg-job')
                seam = reopened('/map/seams', dict(route='hall'))
                self.assertEqual(seam['seams'][0]['status'], 'missing-piece')
                history = reopened.layout.history('hall', 'west')
                self.assertEqual([row['job'] for row in history], ['next-job', 'leg-job'])

    def test_retirement_records_deactivated_plate_without_deleting_history(self):
        receipt = self.install_legacy_west()
        retired = self.press.layout.retire('hall', 'west', 'damage-hold')
        self.assertTrue(retired['active'] is False)
        self.assertIsNone(self.press.layout.current('hall', 'west'))
        history = self.press.layout.history('hall', 'west')
        self.assertTrue(history[0]['retired'])
        self.assertEqual(history[0]['revision'], receipt['revision'])
        ledger = [event['action'] for event in self.press.ledger.history('hall', 'west')]
        self.assertIn('installed', ledger)

    def test_download_manifest_carries_seam_contract(self):
        self.install_legacy_west()
        self.reduce_partition_x()
        self.press.plans.build('plan-2', 'hall', 'round-x')
        east = self.press.plans.get('plan-2')['pieces'][1]
        self.press.shop.issue('east-job', east['coordinated_candidate'])
        self.press.shop.produce('east-job')
        program = self.press('/work/download', dict(name='east-job'))
        self.assertEqual(program['manifest']['seam']['neighbors']['left']['revision'], 1)
        self.assertIn('anchor,x,depth', program['content'])
        self.assertFalse(program['seal_status']['stale'])

    def test_unchanged_evidence_retains_plates_and_zero_weight_blocks_fit(self):
        self.install_legacy_west()
        self.reduce_partition_x()
        self.press.plans.build('plan-2', 'hall', 'round-x')
        members = self.press.plans.get('plan-2')['pieces']
        for piece in members:
            self.press.shop.issue('set-' + piece['piece'], piece['coordinated_candidate'])
            self.press.shop.produce('set-' + piece['piece'])
            self.press.shop.receive('set-' + piece['piece'])
        self.press.shop.install_plan('plan-2')
        # a follow-up round carrying the same depths keeps every plate
        self.press.desk.survey('hall', 'same', KNOLL)
        self.press.rounds.save('hall', 'same-round', ['same'])
        follow = self.press.plans.build('plan-same', 'hall', 'same-round')
        self.assertEqual(follow['retained'], ['west', 'east'])
        self.assertEqual(follow['replaceable'], [])
        # zero-weight evidence is retained but never supports an isotonic fit
        self.press.desk.survey('hall', 'masked', [
            row('a', 'A', 0), row('b', 'B', 2, 0), row('c', 'C', 2), row('d', 'D', 8)])
        reduced = self.press.rounds.save('hall', 'masked-round', ['masked'])
        self.assertEqual(reduced['missing'], ['B'])
        self.assertEqual(reduced['anchors']['B']['zero_weight'], 1)
        with self.assertRaisesRegex(ValueError, 'B lacks'):
            self.press.candidates.preview_route('hall', round_name='masked-round')
