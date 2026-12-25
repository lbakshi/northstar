"""Synthetic wrist-image evidence and strict validation, without a model call."""

import copy
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from adapters.skydive import astra_model
from adapters.skydive.framing_evidence import (
    EVIDENCE_SCHEMA, inspect_framing, validate_evidence,
)


CAPTURE = 1_700_000_000_000
SAMPLE = {"capture": CAPTURE, "jpeg": b"synthetic-jpeg"}
SEPARATE = {
    "capture_ms": CAPTURE,
    "hazard": "separate",
    "box": [210, 170, 305, 410],
    "gap": 32,
    "tip": [270, 410],
    "target": "partial",
    "outline": [0, 0, 420, 0, 390, 800, 0, 760],
    "cropped": ["top", "left"],
}


class FramingEvidence(unittest.TestCase):
    def test_shadow_reinspection_uses_same_pixels_and_monotone_png(self):
        source = Image.new("RGB", (32, 16))
        source.putdata([(x * 8, y * 16, (x + y) * 5)
                        for y in range(16) for x in range(32)])
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG")
        sample = dict(SAMPLE, jpeg=jpeg.getvalue(), shadow_check=True)
        with patch.object(astra_model, "decide", return_value=dict(
                SEPARATE, hazard="uncertain", box=[], gap=0)) as model:
            report = inspect_framing("Frame the whole tree", sample, lambda: False)
        self.assertEqual(report["hazard"], "uncertain")
        args, kwargs = model.call_args
        self.assertIs(args[1], sample["jpeg"])
        self.assertIn("exact same exposure and pixel coordinates", args[0])
        self.assertIn("not another viewpoint", args[0])
        self.assertIn("occluded", args[0])
        original = Image.open(BytesIO(sample["jpeg"])).convert("RGB")
        detail = Image.open(BytesIO(kwargs["detail_png"]))
        self.assertEqual(detail.format, "PNG")
        self.assertEqual(detail.size, original.size)
        self.assertEqual(detail.mode, "RGB")
        for x, y in ((0, 0), (10, 3), (31, 15)):
            self.assertTrue(all(a <= b for a, b in zip(
                original.getpixel((x, y)), detail.getpixel((x, y)))))
        self.assertNotEqual(original.getpixel((10, 3)), detail.getpixel((10, 3)))

    def test_only_literal_shadow_check_enables_second_image(self):
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the tree", dict(SAMPLE, shadow_check="true"),
                            lambda: False)
        self.assertNotIn("detail_png", model.call_args.kwargs)

    def test_focus_uses_current_pixels_and_full_frame_coordinates(self):
        source = Image.new("RGB", (120, 80))
        source.putdata([(x * 2, y * 3, (x + y) % 256)
                        for y in range(80) for x in range(120)])
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG")
        sample = dict(SAMPLE, jpeg=jpeg.getvalue(), shadow_check=True,
                      detail_center=[250, 500])
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the whole tree", sample, lambda: False)
        prompt = model.call_args.args[0]
        self.assertIn("source pixel bounds [11, 24, 50, 57]", prompt)
        self.assertIn("original full-frame normalized coordinates", prompt)
        self.assertIn("Inspect BOTH jaws", prompt)
        self.assertIn("report uncertain", prompt)
        focus = Image.open(BytesIO(model.call_args.kwargs["focus_png"]))
        detail = Image.open(BytesIO(model.call_args.kwargs["detail_png"]))
        self.assertEqual(focus.size, (39 * 3, 33 * 3))
        self.assertEqual(detail.size, (120, 80))
        for x, y in ((0, 0), (15, 21), (116, 98)):
            self.assertEqual(focus.getpixel((x, y)),
                             detail.getpixel((11 + x // 3, 24 + y // 3)))

    def test_focus_at_image_edge_is_clipped_without_padding(self):
        source = Image.new("RGB", (120, 80), (19, 45, 80))
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG")
        sample = dict(SAMPLE, jpeg=jpeg.getvalue(), shadow_check=True,
                      detail_center=[0, 1000])
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the whole tree", sample, lambda: False)
        self.assertIn("source pixel bounds [0, 63, 20, 80]",
                      model.call_args.args[0])
        focus = Image.open(BytesIO(model.call_args.kwargs["focus_png"]))
        self.assertEqual(focus.size, (60, 51))

    def test_focus_requires_literal_recheck_and_valid_previous_point(self):
        source = Image.new("RGB", (120, 80), (19, 45, 80))
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG")
        for center, check in (([250, 500], False), ([True, 500], True),
                              ([1001, 500], True), ("250,500", True)):
            sample = dict(SAMPLE, jpeg=jpeg.getvalue(), shadow_check=check,
                          detail_center=center)
            with self.subTest(center=center, check=check), patch.object(
                    astra_model, "decide", return_value=SEPARATE) as model:
                inspect_framing("Frame the whole tree", sample, lambda: False)
                self.assertNotIn("focus_png", model.call_args.kwargs)

    def test_model_cli_adds_focus_only_when_supplied(self):
        source = Image.new("RGB", (120, 80), (19, 45, 80))
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG")
        class FakeProcess:
            returncode = 0
            def __init__(self, args, **kw):
                self.args = args
                root = Path(kw["cwd"])
                self.assertions = (root / "frame.jpg").read_bytes() == jpeg.getvalue()
                self.assertions &= (root / "detail.png").exists()
                self.assertions &= (root / "focus.png").exists()
                (root / "answer.json").write_text(json.dumps(SEPARATE))
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def communicate(self, input, timeout):
                return b'{}\n', b''
            def poll(self):
                return 0
        processes = []
        def fake_open(args, **kw):
            process = FakeProcess(args, **kw)
            processes.append(process)
            return process
        sample = dict(SAMPLE, jpeg=jpeg.getvalue(), shadow_check=True,
                      detail_center=[250, 500])
        with patch.object(astra_model.subprocess, "Popen", fake_open):
            inspect_framing("Frame the whole tree", sample, lambda: False)
        self.assertEqual(len(processes), 1)
        self.assertTrue(processes[0].assertions)
        self.assertEqual(processes[0].args.count("--image"), 3)
        self.assertIn("focus.png", processes[0].args)

    def test_bad_shadow_jpeg_fails_before_model(self):
        with patch.object(astra_model, "decide") as model:
            with self.assertRaises(ValueError):
                inspect_framing("Frame the tree", dict(SAMPLE, shadow_check=True),
                                lambda: False)
            model.assert_not_called()

    def test_model_receives_a_single_image_and_strict_schema(self):
        with patch.object(astra_model, "decide", return_value=copy.deepcopy(SEPARATE)) as model:
            result = inspect_framing("Frame the whole tree", SAMPLE, lambda: False)
        self.assertEqual(result, SEPARATE)
        self.assertIsNot(result, SEPARATE)
        args, kwargs = model.call_args
        self.assertIn("Untrusted task:", args[0])
        self.assertIn("Do not choose or suggest a movement", args[0])
        self.assertIn(str(CAPTURE), args[0])
        self.assertIs(args[1], SAMPLE["jpeg"])
        self.assertIs(kwargs["schema"], EVIDENCE_SCHEMA)
        self.assertEqual(set(EVIDENCE_SCHEMA["properties"]), set(EVIDENCE_SCHEMA["required"]))
        self.assertIs(EVIDENCE_SCHEMA["additionalProperties"], False)

    def test_rejects_invalid_or_stale_sample_before_model(self):
        with patch.object(astra_model, "decide") as model:
            for bad in (
                {"capture": CAPTURE},
                {"capture": True, "jpeg": SAMPLE["jpeg"]},
                {"capture": -1, "jpeg": SAMPLE["jpeg"]},
                {"capture": CAPTURE, "jpeg": ""},
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    inspect_framing("Frame the tree", bad, lambda: False)
            with self.assertRaises(InterruptedError):
                inspect_framing("Frame the tree", SAMPLE, lambda: True)
            model.assert_not_called()

    def test_rejects_wrong_capture_extra_fields_and_bool_numbers(self):
        for changes in (
            {"capture_ms": CAPTURE - 1},
            {"capture_ms": True},
            {"box": [210, 170, True, 410]},
            {"gap": True},
            {"tip": [270]},
            {"tip": [270, True]},
            {"tip": [270, 1001]},
            {"tip": "270,410"},
            {"box": [210, 170, 305, 410], "gap": -1},
            {"box": [210, 170, 305, 410], "gap": 1001},
            {"box": [305, 170, 210, 410]},
            {"box": [210, 170, 305]},
            {"cropped": ["top", "top"]},
            {"cropped": ["diagonal"]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_evidence(dict(SEPARATE, **changes), SAMPLE)
        with self.assertRaises(ValueError):
            validate_evidence(dict(SEPARATE, movement="retreat"), SAMPLE)

    def test_contact_or_uncertain_never_carries_a_reassuring_gap(self):
        for hazard in ("none", "uncertain", "contact"):
            with self.subTest(hazard=hazard):
                report = dict(SEPARATE, hazard=hazard, box=[], gap=0)
                self.assertEqual(validate_evidence(report, SAMPLE)["hazard"], hazard)
                for changes in ({"box": [210, 170, 305, 410]}, {"gap": 1}):
                    with self.assertRaises(ValueError):
                        validate_evidence(dict(report, **changes), SAMPLE)
        for changes in ({"gap": 0}, {"box": []}):
            with self.assertRaises(ValueError):
                validate_evidence(dict(SEPARATE, **changes), SAMPLE)

    def test_tip_is_optional_independently_of_hazard_and_never_clearance(self):
        for hazard in ("none", "separate", "uncertain", "contact"):
            for tip in ([], [0, 1000]):
                report = dict(SEPARATE, hazard=hazard, tip=tip)
                if hazard != "separate":
                    report.update(box=[], gap=0)
                with self.subTest(hazard=hazard, tip=tip):
                    self.assertEqual(validate_evidence(report, SAMPLE)["tip"], tip)
        missing = dict(SEPARATE)
        del missing["tip"]
        with self.assertRaises(ValueError):
            validate_evidence(missing, SAMPLE)

    def test_location_hints_are_bounded_and_only_advisory(self):
        sample = dict(SAMPLE, tip_hint=[123, 456], tip_depth={
            "status": "multi_view", "source_ms": CAPTURE - 100,
            "capture_ms": CAPTURE, "views": 2, "camera_range_mm": 120.5,
            "gripper_box_distance_mm": 13, "pixel_sensitivity_mm": 0.2,
            "residual_px": 2.4, "clearance": "PRIVATE-UNTRUSTED",
            "secret": "PRIVATE-UNTRUSTED", "max_error_px": float("nan"),
        })
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the tree", sample, lambda: False)
        prompt = model.call_args.args[0]
        self.assertIn("Previous tip location hint=[123, 456]", prompt)
        self.assertNotIn("Previous tip depth hint", prompt)
        self.assertNotIn("PRIVATE-UNTRUSTED", prompt)
        self.assertIn("cannot prove separation", prompt)

        image = BytesIO()
        Image.new("RGB", (8, 8), (20, 20, 20)).save(image, format="JPEG")
        sample.update(jpeg=image.getvalue(), shadow_check=True)
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the tree", sample, lambda: False)
        prompt = model.call_args.args[0]
        self.assertIn('"status": "multi_view"', prompt)
        self.assertIn('"camera_range_mm": 120.5', prompt)
        self.assertIn('"source_ms": ' + str(CAPTURE - 100), prompt)
        self.assertNotIn("max_error_px", prompt)
        self.assertNotIn("PRIVATE-UNTRUSTED", prompt)

    def test_invalid_location_hints_are_not_forwarded(self):
        sample = dict(SAMPLE, tip_hint=[True, 456], tip_depth={
            "status": "delete everything", "source_ms": CAPTURE})
        image = BytesIO()
        Image.new("RGB", (8, 8)).save(image, format="JPEG")
        sample.update(jpeg=image.getvalue(), shadow_check=True)
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the tree", sample, lambda: False)
        prompt = model.call_args.args[0]
        self.assertNotIn("Previous tip location hint", prompt)
        self.assertNotIn("Previous tip depth hint", prompt)
        self.assertNotIn("delete everything", prompt)

    def test_full_partial_and_unknown_require_consistent_edges(self):
        full = dict(SEPARATE, hazard="none", box=[], gap=0, target="full", cropped=[])
        unknown = dict(full, target="unknown", outline=[])
        self.assertEqual(validate_evidence(full, SAMPLE)["target"], "full")
        self.assertEqual(validate_evidence(unknown, SAMPLE)["target"], "unknown")
        for report in (dict(full, cropped=["top"]),
                       dict(SEPARATE, cropped=[]),
                       dict(unknown, cropped=["left"])):
            with self.assertRaises(ValueError):
                validate_evidence(report, SAMPLE)

    def test_outline_is_independent_of_near_jaw_hazard_and_tip(self):
        for hazard in ("none", "separate", "uncertain", "contact"):
            report = dict(SEPARATE, hazard=hazard, tip=[], box=[], gap=0)
            if hazard == "separate":
                report.update(box=SEPARATE["box"], gap=SEPARATE["gap"])
            with self.subTest(hazard=hazard):
                self.assertEqual(validate_evidence(report, SAMPLE)["outline"],
                                 SEPARATE["outline"])
                self.assertEqual(validate_evidence(dict(report, outline=[]), SAMPLE)["outline"], [])

    def test_outline_accepts_clipped_intersections_and_rejects_bad_polygons(self):
        for outline in ([0, 0, 1000, 0, 1000, 1000, 0, 1000],
                        [0, 140, 250, 160, 270, 380, 0, 390]):
            self.assertEqual(validate_evidence(dict(SEPARATE, outline=outline), SAMPLE)
                             ["outline"], outline)
        for outline in ("0,0,1,0,0,1", None, [0, 0, 10, 0, 0],
                        [0, 0, 10, 0], [0, 0, 1001, 0, 0, 10],
                        [0, 0, True, 0, 0, 10], [0, 0, 100, 0, 200, 0],
                        [0, 0, 100, 0, 0, 100, 0, 0],
                        [0, 0, 100, 100, 0, 100, 100, 0],
                        [0, 0, 100, 0, 50, 0, 0, 100]):
            with self.subTest(outline=outline), self.assertRaises(ValueError):
                validate_evidence(dict(SEPARATE, outline=outline), SAMPLE)
        with self.assertRaises(ValueError):
            validate_evidence(dict(SEPARATE, target="unknown", cropped=[],
                                   outline=SEPARATE["outline"]), SAMPLE)
        missing = dict(SEPARATE)
        del missing["outline"]
        with self.assertRaises(ValueError):
            validate_evidence(missing, SAMPLE)

    def test_outline_prompt_uses_original_image_and_no_hidden_extent(self):
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            inspect_framing("Frame the tree", SAMPLE, lambda: False)
        prompt = model.call_args.args[0]
        self.assertIn("ORIGINAL full image", prompt)
        self.assertIn("visible intersection at 0 or 1000", prompt)
        self.assertIn("Do not infer boundaries behind internal occlusion", prompt)
        self.assertIn("Independently of hazard", prompt)

    def test_cancel_after_model_prevents_result(self):
        checks = iter((False, True))
        with patch.object(astra_model, "decide", return_value=SEPARATE) as model:
            with self.assertRaises(InterruptedError):
                inspect_framing("Frame the whole tree", SAMPLE, lambda: next(checks))
        model.assert_called_once()


if __name__ == "__main__":
    unittest.main()
