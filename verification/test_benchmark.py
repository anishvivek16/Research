"""Correctness controls; run python -m unittest -v test_benchmark."""
import unittest
import numpy as np
import pymatching
from benchmark import experiment


class DecoderChecks(unittest.TestCase):
    def test_zero_noise_surface_code(self):
        for distance in [3, 5, 7]:
            for rounds in [1, 10]:
                rows, _ = experiment(distance, rounds, 0, 100, 42, 1)
                self.assertTrue(all(r['events'] == 0 and not r['logical_failure'] for r in rows))

    def test_known_single_qubit_corrections(self):
        # Distance-three repetition code: each single-bit error is correctable.
        h = np.array([[1, 1, 0], [0, 1, 1]], dtype=np.uint8)
        decoder = pymatching.Matching(h)
        for error in np.eye(3, dtype=np.uint8):
            syndrome = (h @ error) % 2
            np.testing.assert_array_equal(decoder.decode(syndrome), error)

    def test_seed_reproducibility(self):
        first, _ = experiment(3, 5, .01, 100, 17, 1)
        second, _ = experiment(3, 5, .01, 100, 17, 1)
        for a, b in zip(first, second):
            for key in ['active_detectors', 'predicted', 'actual', 'correction_edges']:
                self.assertEqual(a[key], b[key])

    def test_noisy_patterns_and_failures(self):
        rows, _ = experiment(3, 10, .03, 500, 99, 1)
        self.assertTrue(any(r['events'] > 0 for r in rows))
        self.assertTrue(any(r['logical_failure'] for r in rows))
        self.assertTrue(all(r['syndrome_explained'] for r in rows))
        self.assertTrue(all(np.isfinite(r['decode_us']) and r['decode_us'] > 0 for r in rows))


if __name__ == '__main__':
    unittest.main()
