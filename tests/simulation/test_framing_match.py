"""Synthetic, image-only subject registration checks."""

import unittest

import numpy as np
from PIL import Image, ImageDraw

from adapters.skydive.framing_match import register


class FramingMatchTests(unittest.TestCase):
    @staticmethod
    def scene():
        rng = np.random.default_rng(47)
        image = Image.new("L", (320, 240), 12)
        mask = Image.new("L", (320, 240), 0)
        pen = ImageDraw.Draw(image)
        area = ImageDraw.Draw(mask)
        area.rectangle((36, 25, 260, 190), fill=255)
        for _ in range(310):
            x, y = rng.integers([41, 30], [255, 185])
            radius = int(rng.integers(2, 5))
            pen.ellipse((x-radius, y-radius, x+radius, y+radius),
                        fill=int(rng.integers(45, 250)))
        return np.asarray(image), np.asarray(mask) > 0

    @staticmethod
    def shifted(image, mask, tx, ty, scale=1):
        transform = (1 / scale, 0, -tx / scale,
                     0, 1 / scale, -ty / scale)
        after = Image.fromarray(image).transform((320, 240), Image.Transform.AFFINE,
                     transform, resample=Image.Resampling.BILINEAR)
        moved_mask = Image.fromarray(mask.astype("uint8") * 255).transform(
                     (320, 240), Image.Transform.AFFINE, transform,
                     resample=Image.Resampling.NEAREST)
        return np.asarray(after), np.asarray(moved_mask) > 0

    def test_translation_with_opposite_edge_displacement(self):
        before, mask = self.scene()
        after, next_mask = self.shifted(before, mask, 28, 26)
        result = register(before, after, mask, next_mask, lambda: False)
        self.assertIsNotNone(result)
        matrix, count = result
        self.assertGreaterEqual(count, 9)
        np.testing.assert_allclose(matrix, [[1, 0, 28], [0, 1, 26]], atol=1.5)

    def test_zoom_and_translation(self):
        before, mask = self.scene()
        after, next_mask = self.shifted(before, mask, -7, 3, 1.06)
        result = register(before, after, mask, next_mask, lambda: False)
        self.assertIsNotNone(result)
        matrix, count = result
        self.assertGreaterEqual(count, 9)
        np.testing.assert_allclose(matrix, [[1.06, 0, -7], [0, 1.06, 3]], atol=1.6)

    def test_small_rotation(self):
        before, mask = self.scene()
        angle = np.deg2rad(5)
        a, b = np.cos(angle), np.sin(angle)
        tx, ty = 8, -6
        # Pillow samples input coordinates at the inverse transform.
        inverse = (a, b, -a * tx - b * ty,
                   -b, a, b * tx - a * ty)
        after = np.asarray(Image.fromarray(before).transform(
            (320, 240), Image.Transform.AFFINE, inverse,
            resample=Image.Resampling.BILINEAR))
        next_mask = np.asarray(Image.fromarray(mask.astype("uint8") * 255).transform(
            (320, 240), Image.Transform.AFFINE, inverse,
            resample=Image.Resampling.NEAREST)) > 0
        result = register(before, after, mask, next_mask, lambda: False)
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result[0], [[a, -b, tx], [b, a, ty]], atol=1.6)

    def test_local_cluster_does_not_register_entire_subject(self):
        before, mask = self.scene()
        localized = np.full_like(before, 12)
        localized[70:110, 100:145] = before[70:110, 100:145]
        after, next_mask = self.shifted(localized, mask, 10, 5)
        self.assertIsNone(register(localized, after, mask, next_mask,
                                   lambda: False))

    def test_repeated_texture_is_unknown(self):
        image = np.full((240, 320), 15, np.uint8)
        for y in range(20, 200, 16):
            for x in range(20, 280, 16):
                image[y:y+5, x:x+5] = 220
        mask = np.ones_like(image, dtype=bool)
        after, next_mask = self.shifted(image, mask, 12, 9)
        self.assertIsNone(register(image, after, mask, next_mask, lambda: False))

    def test_competing_distributed_matches_do_not_establish_a_single_view(self):
        image = np.random.default_rng(77).integers(0, 256, (240, 320), dtype=np.uint8)
        mask = np.ones_like(image, dtype=bool)
        split = np.vstack((np.roll(image[:120], 12, axis=1),
                           np.roll(image[120:], -12, axis=1)))
        self.assertIsNone(register(image, split, mask, mask, lambda: False))

    def test_background_mismatch_cannot_vote(self):
        before, mask = self.scene()
        after, next_mask = self.shifted(before, mask, 14, -12)
        rng = np.random.default_rng(3)
        before = before.copy()
        after = after.copy()
        before[~mask] = rng.integers(0, 256, size=(~mask).sum(), dtype=np.uint8)
        after[~next_mask] = rng.integers(0, 256, size=(~next_mask).sum(), dtype=np.uint8)
        result = register(before, after, mask, next_mask, lambda: False)
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result[0], [[1, 0, 14], [0, 1, -12]], atol=1.5)

    def test_weak_and_cancelled_are_explicit(self):
        blank = np.zeros((240, 320), np.uint8)
        mask = np.ones_like(blank, dtype=bool)
        self.assertIsNone(register(blank, blank, mask, mask, lambda: False))
        with self.assertRaises(InterruptedError):
            register(blank, blank, mask, mask, lambda: True)


if __name__ == "__main__":
    unittest.main()
