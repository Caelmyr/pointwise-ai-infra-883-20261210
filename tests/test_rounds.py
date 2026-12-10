"""Batch reduction of overlapping survey windows into one round of evidence."""

from helpers import Fixture


def row(id_, anchor, depth, weight=1, pass_name='main'):
    return dict(id=id_, anchor=anchor, depth=depth, weight=weight, pass_name=pass_name)


class TestRounds(Fixture):
    def test_identical_observation_across_windows_counts_once(self):
        self.press.desk.survey('hall', 'left', [row('a', 'A', 0), row('b', 'B', 2)])
        self.press.desk.survey('hall', 'right', [row('b', 'B', 2), row('c', 'C', 6), row('d', 'D', 8)])
        report = self.press.rounds.save('hall', 'round-1', ['left', 'right'])
        self.assertEqual(report['counts'], dict(windows=2, rows_in=5, distinct=4, duplicate_rows=1))
        self.assertEqual(report['duplicates'], [dict(id='b', anchor='B', sources=['left', 'right'])])
        self.assertEqual(report['missing'], [])
        # arrival order and window shape cannot change the reduced evidence
        self.press.desk.survey('hall', 'one', list(reversed(self.readings)))
        self.press.desk.survey('hall', 'two', [self.readings[1]])
        again = self.press.rounds.save('hall', 'round-2', ['two', 'one'])
        self.assertEqual(again['digest'], self.press.rounds.save('hall', 'round-3', ['one'])['digest'])

    def test_conflicting_identity_is_traceable_and_never_overwritten(self):
        self.press.desk.survey('hall', 'left', [row('b', 'B', 2)])
        self.press.desk.survey('hall', 'right', [row('b', 'B', 9)])
        check = self.press.rounds.check('hall', ['left', 'right'])
        self.assertEqual(check['conflicts'][0]['id'], 'b')
        occurrences = check['conflicts'][0]['occurrences']
        self.assertEqual([item['reading']['depth'] for item in occurrences], [2, 9])
        with self.assertRaisesRegex(ValueError, 'conflicting observation b'):
            self.press.rounds.save('hall', 'broken', ['left', 'right'])
        self.assertEqual(self.press.rounds.listing('hall'), [])

    def test_zero_weight_is_retained_separately_from_effective_support(self):
        self.press.desk.survey('hall', 'masked', [
            row('a', 'A', 0), row('za', 'A', 50, 0), row('b', 'B', 2)])
        report = self.press.rounds.save('hall', 'masked-round', ['masked'])
        anchor = report['anchors']['A']
        self.assertEqual(anchor['rows'], 2)
        self.assertEqual(anchor['weight'], 1)
        self.assertEqual(anchor['zero_weight'], 1)
        self.assertEqual(anchor['mean'], [0, 1])
        self.assertEqual(anchor['observations'], ['a', 'za'])

    def test_unequal_overlapping_windows_cover_all_anchors(self):
        self.press.desk.survey('hall', 'w1', self.readings[:2])
        self.press.desk.survey('hall', 'w2', self.readings[1:3])
        self.press.desk.survey('hall', 'w3', self.readings[3:])
        report = self.press.rounds.save('hall', 'split', ['w1', 'w2', 'w3'])
        self.assertEqual(report['counts']['windows'], 3)
        self.assertEqual(report['anchors']['B']['windows'], ['w1', 'w2'])
        self.assertEqual(report['anchors']['D']['windows'], ['w3'])
        with self.assertRaisesRegex(ValueError, '1–100'):
            self.press.rounds.check('hall', [])
