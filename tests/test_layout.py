from relief_fit.layout import inspect_join
from helpers import Fixture


class TestLayout(Fixture):
    def test_installation_history_and_seam_reflect_current_physical_plates(self):
        west = self.apply('west',(0,2,6,8),'west-normal')
        east = self.apply('east',(0,2,6,8),'east-normal')
        data = self.press('/map/seams',dict(route='hall'))
        self.assertEqual(data['seams'][0]['status'],'level')
        self.assertEqual(data['seams'][0]['jump'],0)
        replacement = self.apply('west',(0,6,2,8),'west-replacement')
        history = self.press.layout.history('hall','west')
        self.assertEqual([row['revision'] for row in history],[replacement['revision'],west['revision']])
        self.assertEqual(self.press.layout.current('hall','east')['revision'],east['revision'])
        opened = self.press('/map/seams',dict(route='hall'))
        self.assertEqual(opened['seams'][0]['left_depth'],6)
        self.assertEqual(opened['seams'][0]['jump'],-4)

    def test_preview_compares_to_current_neighbors_and_shows_missing(self):
        self.survey()
        east = self.fit('east-fit','east')
        query = dict(name=east['name'])
        before = self.press('/fit/join-preview',query)
        self.assertEqual(before['adjacent']['left']['status'],'missing-piece')
        self.assertEqual(before['adjacent']['right']['status'],'edge')
        installed = self.apply('west',(0,2,6,8),'real-west')
        after = self.press('/fit/join-preview',query)
        self.assertEqual(after['adjacent']['left']['revision'],installed['revision'])
        self.assertEqual(after['adjacent']['left']['status'],'level')
        self.assertEqual(after['adjacent']['left']['left'],'west')

    def test_layout_validates_millimeters_and_grid_coordinate(self):
        with self.assertRaisesRegex(ValueError,'unit'):
            self.press.layout.adopt(dict(route='hall',piece='west',unit='centimeters'))
        installed = self.apply('west',(0,2,6,8),'real-west')
        current = self.press.layout.current('hall','west')
        broken = current['tool'][:1]+[current['tool'][1] | {'x':500}]
        with self.assertRaisesRegex(ValueError,'coordinates'):
            self.press.layout.adopt(current | dict(tool=broken))
        wrong = current['tool'][:1]+[current['tool'][1] | {'depth':-1}]
        with self.assertRaisesRegex(ValueError,'integer'):
            self.press.layout.adopt(current | dict(tool=wrong))
        self.assertEqual(self.press.layout.current('hall','west')['revision'],installed['revision'])

    def test_tactile_traverse_exposes_one_step_and_local_passable_subsection(self):
        self.apply('west',(0,6,2,8),'west-local')
        pending = self.press('/map/traverse',dict(route='hall',first=0,last=75))
        self.assertFalse(pending['passable'])
        self.assertEqual(pending['blockers'][0]['reason'],'uninstalled')
        self.apply('east',(0,6,2,8),'east-local')
        full = self.press('/map/traverse',dict(route='hall',first=0,last=75))
        self.assertFalse(full['passable'])
        [blocker] = full['blockers']
        self.assertEqual(blocker['reason'],'step')
        self.assertEqual(blocker['x'],25)
        self.assertEqual(blocker['detail']['jump'],-2)
        self.assertTrue(self.press('/map/traverse',dict(route='hall',first=26,last=60))['passable'])

    def test_surface_gauge_and_changed_depths_read_actual_install(self):
        a = self.apply('west',(0,2,6,8),'a')
        b = self.apply('west',(0,6,2,8),'b')
        result = self.press('/map/changes',dict(route='hall',piece='west',compare_to=a['revision']))
        self.assertEqual(result['to_revision'],b['revision'])
        self.assertEqual(result['changes'],[dict(anchor='B',x=25,depth_delta=4)])
        self.assertEqual(self.press('/map/changes',dict(route='hall',piece='west',compare_to=b['revision']))['changes'],[])
        surfaces = self.press('/map/surface',dict(route='hall'))['pieces']
        self.assertGreater(surfaces[0]['surface_mm'],25)
        self.assertEqual(surfaces[0]['segments'][0]['rise'],6)
        self.assertFalse(surfaces[1]['installed'])

    def test_mismatching_grid_is_different_from_nonzero_jump(self):
        west = dict(piece='west',unit='mm-tenths',tool=[dict(anchor='B',x=25,depth=6)])
        east = dict(piece='east',unit='mm-tenths',tool=[dict(anchor='B',x=25,depth=4)])
        self.assertEqual(inspect_join(west,east)['jump'],-2)
        bad = east | dict(tool=[dict(anchor='B',x=26,depth=6)])
        self.assertIsNone(inspect_join(west,bad)['jump'])
        self.assertEqual(inspect_join(west,bad)['status'],'grid-mismatch')
        self.assertEqual(inspect_join(None,east)['status'],'missing-piece')

    def test_replayed_older_installation_does_not_reactivate_old_plate(self):
        start = self.apply('west', (0, 3, 6, 8), 'older-press')
        current = self.apply('west', (0, 9, 6, 8), 'newer-press')
        # the displaced order remains readable for history, but a restart/retry
        # can never reinstall it as the current physical plate
        self.assertEqual(self.press.shop.get('older-press')['state'], 'superseded')
        with self.assertRaisesRegex(ValueError, 'superseded'):
            self.press.shop.install('older-press')
        state = self.press.layout.snapshot('hall')
        self.assertEqual(state['revision'], current['revision'])
        self.assertEqual(state['pieces']['west']['job'], 'newer-press')
        self.assertEqual(state['pieces']['west']['tool'][1]['depth'], 9)
        history = self.press.layout.history('hall', 'west')
        self.assertEqual(len(history), 2)
        self.assertEqual([row['job'] for row in history], ['newer-press', 'older-press'])
        # replaying the order that is still current stays idempotent
        replay = self.press.shop.install('newer-press')
        self.assertEqual({key: replay[key] for key in ('route', 'piece', 'revision', 'job')},
                         {key: current[key] for key in ('route', 'piece', 'revision', 'job')})
