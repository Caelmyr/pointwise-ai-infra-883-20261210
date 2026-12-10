from fractions import Fraction

from relief_fit.solver import compare_profiles, fabrication_loss, fit, fit_losses, gauge, interpolate, largest_moves, slopes, staircase, tool_points
from helpers import Fixture, exact, stats


class TestSolver(Fixture):
    def test_ordered_pooling_has_exact_objective_and_boundary(self):
        route,buckets = stats((0,6,2,8))
        fit_result = fit(route.anchors,buckets)
        self.assertEqual(exact(fit_result['points']),[0,4,4,8])
        self.assertEqual(fit_result['loss'],[8,1])
        self.assertEqual(fit_result['pools'][1]['first'],'B')
        self.assertEqual(fit_result['pools'][1]['last'],'C')
        self.assertEqual(fit_result['pools'][1]['weight'],2)
        self.assertEqual(fit_losses(fit_result,buckets)['anchors'],dict(A=[0,1],B=[4,1],C=[4,1],D=[0,1]))
        self.assertEqual([row['anchor'] for row in largest_moves(fit_result,2)],['B','C'])

    def test_equal_window_totals_do_not_imply_equal_ordered_fit(self):
        route,first = stats((0,6,2,8))
        _,second = stats((6,0,2,8))
        self.assertEqual(sum(first[key].total for key in 'AB'),sum(second[key].total for key in 'AB'))
        first_fit,second_fit = fit(route.anchors,first),fit(route.anchors,second)
        self.assertEqual(exact(second_fit['points']),[Fraction(8,3)]*3+[8])
        self.assertEqual(second_fit['loss'],[56,3])
        compare = compare_profiles(first_fit,second_fit)
        self.assertEqual([row['anchor'] for row in compare['changed']],list('ABC'))
        self.assertEqual(compare['loss_delta'],[32,3])

    def test_weights_preserved_through_repeated_adjacent_merges(self):
        route,buckets = stats((9,8,4,0),(1,2,3,4))
        answer = fit(route.anchors,buckets)
        self.assertEqual(len(answer['pools']),1)
        self.assertEqual(answer['pools'][0]['weight'],10)
        self.assertEqual(exact(answer['points']),[Fraction(37,10)]*4)
        rotated = dict(reversed(list(buckets.items())))
        self.assertEqual(fit(route.anchors,rotated),answer)
        del rotated['A']
        with self.assertRaisesRegex(ValueError,'buckets'):
            fit(route.anchors,rotated)

    def test_missing_support_is_rejected_with_anchor(self):
        route,buckets = stats((8,0,4,4),(1,0,1,1))
        with self.assertRaisesRegex(ValueError,'B lacks'):
            fit(route.anchors,buckets)
        self.assertEqual(buckets['B'].total,0)
        self.assertEqual(buckets['B'].rows,1)
        self.assertEqual(buckets['A'].weight,1)

    def test_machine_quantization_preserves_monotonic_and_reports_physical_cost(self):
        route,buckets = stats((0,6,2,8))
        answer = fit(route.anchors,buckets)
        tool = tool_points(answer,3)
        self.assertEqual([row['depth'] for row in tool],[0,3,3,9])
        self.assertEqual(tool[1]['delta'],[-1,1])
        self.assertEqual(fabrication_loss(buckets,tool),dict(loss=[11,1],max_anchor_shift=[3,1]))
        steps = staircase(tool,3)
        self.assertEqual(steps[1],dict(start=25,stop=50,tool_depth=3,climb=6))
        with self.assertRaisesRegex(ValueError,'off machine'):
            staircase(tool,2)

    def test_exact_interpolation_slope_and_irregular_tail(self):
        route,buckets = stats((0,6,2,8))
        fitted = fit(route.anchors,buckets)
        self.assertEqual(interpolate(fitted['points'],12),[48,25])
        self.assertEqual(interpolate(fitted['points'],50),[4,1])
        self.assertEqual(slopes(fitted)[1]['slope'],[0,1])
        self.assertTrue(slopes(fitted)[1]['flat'])
        checks = gauge(fitted,22)['samples']
        self.assertEqual([item['x'] for item in checks],[0,22,44,66,75])
        self.assertEqual(checks[-1]['depth'],[8,1])
        with self.assertRaisesRegex(ValueError,'outside'):
            interpolate(fitted['points'],76)

    def test_rounding_ties_move_up_grid_with_large_exact_support(self):
        route,buckets = stats((0,5,2,8),(10000,10000,10000,10000))
        result = fit(route.anchors,buckets)
        self.assertEqual(result['pools'][1]['depth'],[7,2])
        self.assertEqual(result['loss'],[45000,1])
        self.assertEqual(result['pools'][1]['weight'],20000)
        self.assertEqual(tool_points(result,1)[1]['depth'],4)
        self.assertEqual(tool_points(result,2)[1]['depth'],4)
        self.assertEqual(tool_points(result,4)[1]['depth'],4)
