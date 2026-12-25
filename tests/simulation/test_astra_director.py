"""Synthetic decisions only; no model, camera, controller, or live arm."""

import json
import unittest

from coordination.astra.director import Director, SCHEMA


def sample(capture=100, measured=None, goals=None, bounds=None, identity="arm-1"):
    measured = [100, 200, 300, 400, 500, 600] if measured is None else measured
    return {
        "id": identity, "capture": capture, "generation": "generation-1",
        "row": [measured, measured if goals is None else goals],
        "bounds": [[-30, 30] for _ in range(6)] if bounds is None else bounds,
    }


def decision(prompt, action="move", delta=None, reason="Visible target remains left"):
    scene = json.loads(prompt.rsplit("\n", 1)[1])
    return {
        "observation_id": scene["observation"]["observation_id"],
        "action": action, "delta": [0] * 6 if delta is None else delta,
        "reason": reason,
    }


class DirectorTests(unittest.TestCase):
    def test_strict_schema_and_observation_contract(self):
        self.assertEqual(set(SCHEMA["required"]), set(SCHEMA["properties"]))
        self.assertFalse(SCHEMA["additionalProperties"])
        director = Director("decorate the tree")
        prompt = director.prompt(sample(), {"units": "initial_baseline", "patches": 20})
        scene = json.loads(prompt.rsplit("\n", 1)[1])
        self.assertEqual(scene["goal"], "decorate the tree")
        self.assertEqual(scene["observation"]["relative_spatial_summary"]["patches"], 20)
        self.assertEqual(scene["observation"]["measured_counts"], [100, 200, 300, 400, 500, 600])
        self.assertIn("uncalibrated", prompt)
        self.assertIn("encoder count", prompt)
        self.assertIn("separate controller checks motion", prompt)

    def test_measured_feedback_changes_next_decision_context(self):
        director = Director("decorate the tree", lessons=["previous attempt missed"])
        first = director.prompt(sample())
        move = decision(first, delta=[10, -8, 0, 0, 0, 0])
        self.assertEqual(director.accept(move), move)
        with self.assertRaisesRegex(ValueError, "settled feedback"):
            director.prompt(sample(101))
        settled = sample(200, measured=[105, 198, 300, 400, 500, 600],
                         goals=[110, 192, 300, 400, 500, 600])
        lesson = director.feedback(settled)
        self.assertIn("diverged", lesson)
        self.assertIn("[5, -2, 0, 0, 0, 0]", lesson)
        second = director.prompt(settled)
        context = json.loads(second.rsplit("\n", 1)[1])
        self.assertEqual(context["budget"]["remaining_moves"], 11)
        self.assertEqual(context["recent_outcomes"], ["previous attempt missed", lesson])
        self.assertIn("Do not repeat a failed move", second)
        with self.assertRaisesRegex(ValueError, "newer wrist exposure"):
            director.prompt(settled)

    def test_feedback_uses_goal_plus_offset_when_initial_tracking_lags(self):
        director = Director("observe ornament")
        initial = sample(goals=[102, 200, 300, 400, 500, 600])
        director.accept(decision(director.prompt(initial), delta=[10, 0, 0, 0, 0, 0]))
        lesson = director.feedback(sample(200, measured=[112, 200, 300, 400, 500, 600],
                                          goals=[112, 200, 300, 400, 500, 600]))
        self.assertIn("tracked", lesson)
        self.assertIn("residual [0, 0, 0, 0, 0, 0]", lesson)

    def test_unconfirmed_target_is_not_reported_as_success(self):
        director = Director("observe ornament")
        director.accept(decision(director.prompt(sample()), delta=[4, 0, 0, 0, 0, 0]))
        lesson = director.feedback(sample(200, measured=[100, 200, 300, 400, 500, 600]))
        self.assertIn("target not confirmed", lesson)
        self.assertIn("encoder travel alone does not prove success", lesson)

    def test_stale_feedback_and_cross_device_feedback_rejected(self):
        director = Director("decorate the tree")
        director.accept(decision(director.prompt(sample()), delta=[2, 0, 0, 0, 0, 0]))
        for stale in (sample(), sample(99), sample(200, identity="other-arm")):
            with self.subTest(stale=stale):
                with self.assertRaisesRegex(ValueError, "newer exposure"):
                    director.feedback(stale)
        moving = sample(200, measured=[101, 200, 300, 400, 500, 600])
        moving["state"] = "Moving"
        with self.assertRaisesRegex(ValueError, "settled Holding"):
            director.feedback(moving)
        self.assertIn("tracked", director.feedback(sample(200, measured=[102, 200, 300, 400, 500, 600],
                                                          goals=[102, 200, 300, 400, 500, 600])))

    def test_invalid_and_stale_model_replies_rejected(self):
        director = Director("decorate the tree", max_counts=12)
        prompt = director.prompt(sample(bounds=[[-5, 5]] * 6))
        base = decision(prompt, delta=[2, -2, 0, 0, 0, 0])
        bad = [
            {**base, "observation_id": "old"},
            {**base, "delta": [6, 0, 0, 0, 0, 0]},
            {**base, "delta": [13, 0, 0, 0, 0, 0]},
            {**base, "delta": [0] * 6},
            {**base, "delta": [True, 0, 0, 0, 0, 0]},
            {**base, "delta": [1]},
            {**base, "reason": " "},
            {**base, "action": "engage"},
            {**base, "extra": "ignored?"},
            {**base, "action": "done"},
        ]
        for reply in bad:
            with self.subTest(reply=reply):
                with self.assertRaises(ValueError):
                    director.accept(reply)
        self.assertEqual(director.accept(base)["delta"], base["delta"])

    def test_budget_requires_stop_or_done_with_fresh_evidence(self):
        director = Director("decorate the tree", max_steps=1)
        director.accept(decision(director.prompt(sample()), delta=[3, 0, 0, 0, 0, 0]))
        director.feedback(sample(200, measured=[103, 200, 300, 400, 500, 600],
                                 goals=[103, 200, 300, 400, 500, 600]))
        next_prompt = director.prompt(sample(200, measured=[103, 200, 300, 400, 500, 600]))
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            director.accept(decision(next_prompt, delta=[3, 0, 0, 0, 0, 0]))
        done = decision(next_prompt, action="done", reason="New image shows ornament secured")
        self.assertEqual(director.accept(done)["action"], "done")
        with self.assertRaisesRegex(ValueError, "ended"):
            director.prompt(sample(300))


if __name__ == "__main__":
    unittest.main()
