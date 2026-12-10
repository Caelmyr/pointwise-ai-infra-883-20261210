from random import getstate

from relief_fit.probes import benchmark, demo, exact_reference, fuzz, generate, partitions, passes, station_load
from helpers import Fixture, stats


class TestProbes(Fixture):
    def test_seeded_partition_replay_preserves_exact_output(self):
        base = getstate()
        first = fuzz(73,11,99)
        self.assertEqual(first,fuzz(73,11,99))
        self.assertNotEqual(first['cases'],fuzz(73,11,101)['cases'])
        self.assertEqual(base,getstate())
        self.assertEqual(first['passed'],11)
        self.assertTrue(all(row['same_moments'] for row in first['cases']))
        self.assertGreater(len({row['width'] for row in first['cases']}),2)

    def test_generated_surveys_have_positive_support_and_small_tail(self):
        route,rows = generate(6,3)
        chunks = partitions(rows,5)
        self.assertEqual([len(chunk) for chunk in chunks],[5,5,3])
        self.assertEqual(sum(chunks,[]),rows)
        self.assertEqual(route.anchors[0].x,0)
        self.assertEqual(route.anchors[-1].x,60)
        self.assertEqual(len({entry.id for entry in rows}),len(rows))
        with self.assertRaisesRegex(ValueError,'positive'):
            partitions(rows,0)

    def test_benchmark_measures_work_and_peak_from_real_fit(self):
        small = benchmark(23,3,12)
        self.assertGreater(small['data_rows'],23)
        self.assertEqual(small['repeat'],3)
        self.assertEqual(small['seed'],12)
        self.assertGreater(small['throughput_rows_s'],0)
        self.assertGreater(small['peak_bytes'],0)
        self.assertGreaterEqual(small['p95_ms'],small['p50_ms'])
        self.assertEqual(len(small['loss']),2)

    def test_reference_enumerates_not_only_the_best_local_interval(self):
        route,mass = stats((6,0,2,8))
        result = exact_reference(route.anchors,mass)
        self.assertEqual(result['depths'],[[8,3],[8,3],[8,3],[8,1]])
        self.assertEqual(result['loss'],[56,3])
        for seed in range(6):
            conformance = passes(8,seed)
            self.assertTrue(conformance['match'],seed)
        self.assertEqual(passes(8,5)['fast'],passes(8,5)['reference'])

    def test_demo_issues_real_seamless_plate_work(self):
        result = demo(self.press)
        self.assertEqual(result['joined']['maximum_step'],0)
        self.assertEqual([item['installed']['revision'] for item in result['outputs']],[1,2])
        self.assertEqual(result['outputs'][0]['payload']['rows'],2)
        self.assertIn('D,75,8',result['outputs'][1]['payload']['content'])
        self.assertEqual(self.press.shop.get('press-east')['state'],'installed')
        self.assertTrue(self.press('/map/traverse',dict(route='hall',first=0,last=75))['passable'])

    def test_coverage_benchmark_retains_small_last_window(self):
        data = station_load(6,4,5)
        self.assertTrue(data['verified'])
        self.assertEqual(data['anchors'],7)
        self.assertEqual([row['rows'] for row in data['windows']],[5,5,3])
        self.assertGreater(data['windows'][-1]['missing'],0)
        self.assertGreater(data['total_weight'],0)
