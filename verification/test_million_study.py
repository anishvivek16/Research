"""Check the saved format against independently sampled and decoded inputs."""
import unittest

import numpy as np

from decoder_adapters import ALL_DECODERS, make_decoder
from latency_study import make_circuit
from million_study import measure_shard


class MillionStudyTests(unittest.TestCase):
    def test_surface_code_detector_counts(self):
        self.assertEqual(make_circuit('surface-z', 5, 5, .001).num_detectors, 120)
        self.assertEqual(make_circuit('surface-z', 7, 7, .001).num_detectors, 336)
        self.assertEqual(make_circuit('surface-z', 9, 9, .001).num_detectors, 720)
        self.assertEqual(make_circuit('surface-z', 10, 10, .001).num_detectors, 989)
        self.assertEqual(make_circuit('surface-z', 15, 15, .001).num_detectors, 3360)

    def test_shard_preserves_inputs_and_decoder_order(self):
        circuit = make_circuit('surface-z', 7, 7, .001)
        model = circuit.detector_error_model(decompose_errors=True)
        decoders = [make_decoder(name, model) for name in ALL_DECODERS]
        data = measure_shard(circuit, decoders, shots=7, seed=8942, offset=4)
        syndromes, truth = circuit.compile_detector_sampler(seed=8942).sample(
            shots=7, separate_observables=True)
        unpacked = np.unpackbits(data['syndromes_packed'], axis=1,
                                 count=circuit.num_detectors, bitorder='little')
        np.testing.assert_array_equal(unpacked, syndromes)
        np.testing.assert_array_equal(data['actual'], truth)
        self.assertTrue(np.all(data['latency_ns'] > 0))
        for column, name in enumerate(ALL_DECODERS):
            decoder = make_decoder(name, model)
            for shot, syndrome in enumerate(syndromes):
                prediction = decoder.decode(syndrome)
                np.testing.assert_array_equal(data['predicted'][shot, column], prediction)
                diagnostics = decoder.inspect(syndrome, prediction)
                self.assertEqual(data['syndrome_explained'][shot, column],
                                 diagnostics['syndrome_explained'])
