"""Scorer truth and continuing dynamics of the private SO-101 bench plant."""
import json
import unittest

import numpy as np

from sim.so101.safety.plant import CONDITIONS, Plant


class SafetyPlantTests(unittest.TestCase):
    def test_variants_share_contact_free_count_start_and_hide_link_deflection(self):
        starts = []
        for condition in CONDITIONS:
            for flank in (-1, 1):
                with self.subTest(condition=condition, flank=flank):
                    p = Plant(condition, flank)
                    s = p.snapshot()
                    starts.append(p.start_counts)
                    self.assertEqual(p.model.opt.timestep, .002)
                    self.assertEqual(len(s['motors_deg']), 6)
                    self.assertEqual(len(s['links_deg']), 6)
                    self.assertEqual(s['contacts'], [])
                    self.assertTrue(s['in_range'])
                    self.assertFalse(s['warning'])
                    np.testing.assert_allclose(s['motors_deg'], p.goals_deg, atol=1e-12)
                    self.assertTrue(json.dumps(s, allow_nan=False))
                    if condition == 'backlash':
                        self.assertAlmostEqual(s['links_deg'][1] - s['motors_deg'][1], flank * .5, delta=.01)
                    if condition == 'combined':
                        self.assertGreater(abs(s['links_deg'][1] - s['motors_deg'][1]), .2)
                    if condition in ('baseline', 'timing'):
                        np.testing.assert_allclose(s['links_deg'], s['motors_deg'])
        self.assertEqual(starts, [starts[0]] * len(starts))

    def test_power_loss_continues_physics_through_table_contact(self):
        p = Plant()
        start_z = p.snapshot()['tool_mm'][2]
        p.cut_power()
        held = p.goals_deg.copy()
        for _ in range(750):
            p.step(held + 1)
        s = p.snapshot()
        self.assertFalse(p.powered)
        np.testing.assert_array_equal(p.goals_deg, held)
        self.assertTrue(any('bench' in pair for pair in s['contacts']))
        self.assertLess(s['tool_mm'][2], start_z - 20)
        self.assertAlmostEqual(p.data.time, 1.5)
        self.assertLess(np.max(np.abs(p.data.qfrc_actuator)), 1e-12)

    def test_rejects_invalid_targets_atomically_and_reports_limits(self):
        p = Plant('combined')
        before = p.goals_deg.copy()
        for target in ([0] * 5, [float('nan')] * 6,
                       [*before[:4], p.limits_deg[4, 1] + 1, before[5]]):
            with self.subTest(target=target), self.assertRaises(ValueError):
                p.step(target)
            np.testing.assert_array_equal(p.goals_deg, before)
            self.assertEqual(p.data.time, 0)
        p.step()
        self.assertAlmostEqual(p.data.time, .002)
        p.data.qpos[p.motors[0]] = np.radians(p.limits_deg[0, 1] + 1)
        self.assertFalse(p.snapshot()['in_range'])
        p.data.qpos[p.motors[0]] = float('nan')
        self.assertTrue(p.snapshot()['warning'])

    def test_invalid_variant_is_rejected(self):
        for condition, flank in (('other', 1), ('baseline', 0), ('baseline', True)):
            with self.assertRaises(ValueError):
                Plant(condition, flank)
