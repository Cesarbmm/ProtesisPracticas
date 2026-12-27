import unittest

import numpy as np

from src.calibration import CalibrationRun, estimate
from src.finger_kinematics import CHAINS, describe
from src.palm_frame import palm_coordinates
from src.temporal_filter import Smoother
from src.virtual_dof import DIGITS, project


def skeleton(flexions):
    points = np.zeros((21, 3))
    for digit, chain, x in zip(DIGITS, CHAINS.values(), (0.70, .45, 0, -.35, -.55)):
        points[chain[0]] = (x, .43 if digit == 'thumb' else 1, 0)
        for step, index in enumerate(chain[1:], 1):
            theta = flexions.get(digit, 0) * (step-1)
            direction = np.array([.35 if digit == 'thumb' else 0, np.cos(theta), np.sin(theta)])
            points[index] = points[index-1] + .32 * direction
    return points


class KinematicsTests(unittest.TestCase):
    def test_exact_motor_order_and_independent_digits(self):
        values = dict(thumb=42, index=51, middle=53, ring=47, pinky=45)
        motors, difference = project(values)
        self.assertEqual(motors, [46, 51, 42, 53])
        self.assertEqual(difference, 2)
        self.assertEqual(project(values, .75)[0][0], 46.5)
        self.assertEqual(project(values | {'ring': None}), (None, None))

    def test_rigid_transform_and_scale(self):
        a = skeleton(dict(thumb=.8, index=.4, pinky=.9))
        rotation = np.array([[.8, -.6, 0], [.6, .8, 0], [0, 0, 1]])
        x, basis, _ = palm_coordinates(a)
        y, _, _ = palm_coordinates(1.8 * a @ rotation.T + [12, -2, 19])
        np.testing.assert_allclose(x, y, atol=1e-11)
        np.testing.assert_allclose(basis.T @ basis, np.eye(3), atol=1e-11)
        with self.assertRaises(ValueError):
            palm_coordinates(np.zeros((21, 3)))

    def test_isolated_and_coupled_flexions(self):
        reference, _ = describe(skeleton({}))
        for digit in DIGITS:
            partial, _ = describe(skeleton({digit: .55}))
            self.assertGreater(partial[digit]['flexion_rad'], reference[digit]['flexion_rad']+.2)
            for other in set(DIGITS)-{digit}:
                self.assertEqual(partial[other], reference[other])
        coupled, _ = describe(skeleton({'ring': .6, 'pinky': .6}))
        self.assertGreater(coupled['ring']['flexion_rad'], 1)
        self.assertGreater(coupled['pinky']['flexion_rad'], 1)

    def test_calibration_endpoint_behavior(self):
        straight, _ = describe(skeleton({}))
        closed, _ = describe(skeleton(dict.fromkeys(DIGITS, 1.2)))
        run = CalibrationRun(hold_s=1, min_samples=3)
        for i, sample in enumerate([straight, closed]*3):
            start = i*2_000_000_000
            run.start_hold(start)
            for j in range(4):
                run.update(sample, start + j*200_000_000)
            run.update(sample, start + 1_010_000_000)
        self.assertIsNotNone(run.result)
        for digit in DIGITS:
            self.assertAlmostEqual(run.result.normalize(straight)[digit], 100)
            self.assertAlmostEqual(run.result.normalize(closed)[digit], 0)
        with self.assertRaises(ValueError):
            estimate({'open': [[straight]]*3, 'closed': [[straight]]*3}, 1)

    def test_filter_preserves_raw_and_resets_on_loss(self):
        active = Smoother()
        start = dict.fromkeys(DIGITS, 0)
        end = dict.fromkeys(DIGITS, 100)
        self.assertEqual(active.update(start, 0), start)
        updated = active.update(end, 33_000_000)
        self.assertTrue(0 < updated['thumb'] < 100)
        self.assertEqual(end['thumb'], 100)
        self.assertIsNone(active.update(None, 66_000_000))
        self.assertEqual(active.update(end, 99_000_000), end)


if __name__ == '__main__':
    unittest.main()
