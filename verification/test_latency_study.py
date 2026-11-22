"""Checks for the probability curves, shared inputs and decoder correctness."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from latency_study import (CODES, DECODERS, cumulative_probability,
    failure_interval, make_circuit, measure_inputs, summarize, write_report)


class LatencyStudyTests(unittest.TestCase):
    def test_cdf_counts_tied_times(self):
        times, probability = cumulative_probability([2.,1.,2.,4.])
        self.assertEqual(times,[1.,2.,4.])
        self.assertEqual(probability,[.25,.75,1.])

    def test_zero_failures_does_not_mean_zero_uncertainty(self):
        low, high = failure_interval(0,100)
        self.assertAlmostEqual(low,0.)
        self.assertGreater(high,0.)
        self.assertLess(high,.05)

    def test_zero_noise_in_all_supported_codes(self):
        for code in CODES:
            rows,inputs,truth=measure_inputs(make_circuit(code,3,3,0),100,42,DECODERS)
            self.assertFalse(inputs.any())
            self.assertFalse(truth.any())
            self.assertTrue(all(not r['logical_failure'] and r['event_count']==0 for r in rows))

    def test_both_modes_receive_identical_inputs(self):
        for code in CODES:
            rows,inputs,truth=measure_inputs(make_circuit(code,3,5,.02),200,42,DECODERS)
            for shot in range(200):
                pair=[r for r in rows if r['shot']==shot]
                self.assertEqual(len(pair),len(DECODERS))
                self.assertTrue(all(r['active_detectors']==pair[0]['active_detectors'] for r in pair))
                self.assertTrue(all(r['actual']==pair[0]['actual'] for r in pair))
            self.assertTrue(all(r['decode_us']>0 and np.isfinite(r['decode_us']) for r in rows))

    def test_report_and_budget_summary(self):
        circuit=make_circuit('surface-z',3,3,.003)
        rows,_,_=measure_inputs(circuit,40,42,DECODERS)
        for r in rows:
            r.update(group=r['decoder'],geometry_key='test',distance=3)
        summary=summarize(rows,1.)
        self.assertEqual(sum(r['shots'] for r in summary),40*len(DECODERS))
        self.assertTrue(all(r['assumed_step_us']==3 for r in summary))
        with tempfile.TemporaryDirectory() as folder:
            write_report(rows,{'test':circuit.get_detector_coordinates()},summary,Path(folder))
            text=(Path(folder)/'latency_report.html').read_text(encoding='utf-8')
            self.assertTrue('Probability of returning an answer by time t' in text)
            self.assertTrue('chooseSamples' in text)

    def test_report_series_preserve_all_samples_and_outliers(self):
        from report_view import prepare_series
        rows=[dict(group='test',geometry_key='test',decoder='mwpm',decode_us=t)
              for t in [1.,1.,5.,33000.]]
        series=prepare_series(rows)[0]
        self.assertEqual(series['cdf']['y'],[.5,.75,1.])
        self.assertEqual(series['cdf']['x'][-1],33000.)
        ids=[i for b in series['histogram']['bins'] for i in b]
        self.assertEqual(sorted(ids),[0,1,2,3])


if __name__=='__main__':
    unittest.main()
