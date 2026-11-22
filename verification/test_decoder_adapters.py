"""Protect the DEM-to-matrix mapping and count BP non-convergence correctly."""
import unittest
import numpy as np
import stim
from decoder_adapters import error_model_matrices, make_decoder
from latency_study import make_circuit,measure_inputs


class AdapterTests(unittest.TestCase):
    def test_only_requested_decoders_are_available(self):
        from decoder_adapters import ALL_DECODERS
        self.assertEqual(ALL_DECODERS,['mwpm','bp-osd','union-find'])
        with self.assertRaises(ValueError):
            make_decoder('bp',stim.DetectorErrorModel('error(0.01) D0 L0'))

    def test_wrong_logical_projection_is_detected(self):
        model=stim.DetectorErrorModel('error(0.01) D0 L0')
        for name in ['mwpm','bp-osd','union-find']:
            decoder=make_decoder(name,model)
            syndrome=np.array([1],dtype=np.uint8)
            prediction=decoder.decode(syndrome)
            with self.assertRaises(RuntimeError):
                decoder.inspect(syndrome,prediction ^ 1)

    def test_joint_errors_stay_joint_and_logicals_stay_distinct(self):
        model=stim.DetectorErrorModel('''
error(0.1) D0 L0 ^ D1
error(0.2) D0 L0 ^ D1
error(0.3) D0 D1
''')
        checks,logicals,priors,mechanisms=error_model_matrices(model)
        self.assertEqual(checks.shape,(2,2))
        np.testing.assert_array_equal(checks.toarray(),[[1,1],[1,1]])
        np.testing.assert_array_equal(logicals.toarray(),[[1,0]])
        np.testing.assert_allclose(priors,[.26,.3])

    def test_ldpc_known_single_faults(self):
        model=stim.DetectorErrorModel('''
error(0.001) D0 L0
error(0.001) D0 D1
error(0.001) D1
''')
        for name in ['bp-osd','union-find']:
            decoder=make_decoder(name,model)
            for syndrome,expected in [([1,0],[1]),([1,1],[0]),([0,1],[0])]:
                syndrome=np.array(syndrome,dtype=np.uint8)
                prediction=decoder.decode(syndrome)
                np.testing.assert_array_equal(prediction,expected)
                self.assertTrue(decoder.inspect(syndrome,prediction)['syndrome_explained'])

    def test_bposd_fallback_is_recorded(self):
        rows,_,_=measure_inputs(make_circuit('surface-z',3,5,.03),200,99,['bp-osd'],1)
        self.assertTrue(any(r['fallback_used'] for r in rows))
        self.assertTrue(all(r['syndrome_explained'] for r in rows))
        self.assertTrue(all(r['decoder_failure']==(r['logical_failure'] or not r['syndrome_explained']) for r in rows))


if __name__=='__main__':
    unittest.main()
