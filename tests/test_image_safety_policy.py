"""In-memory trivial calibration image fixtures and mocked retrieval, no network."""
import io
import unittest
from unittest.mock import patch, MagicMock
from PIL import Image
from netease_mcp import image_safety


FILE_REF = {"file_id":"mock-calibration","download_url":"https://example.invalid/no-fetch",
            "mime_type":"image/png","file_name":"mock.png"}


class ImageSafetyLocalPolicyTests(unittest.TestCase):
    def source(self, dims=(2,3)):
        buf = io.BytesIO()
        with Image.new("L", dims, 127) as image:
            image.save(buf, format="PNG")
        return buf.getvalue()

    def normalize(self, max_pixels, payload=None):
        with patch.object(image_safety,"download_file_reference",
                          return_value=self.source() if payload is None else payload):
            return image_safety.normalize_cover_image(FILE_REF, max_bytes=512,
                                                       max_pixels=max_pixels, output_size=2)

    def test_does_not_change_pillow_global_policy_on_success_or_failure(self):
        ambient = Image.MAX_IMAGE_PIXELS
        try:
            out, meta = self.normalize(6)
            self.assertTrue(out)
            self.assertEqual(meta["source_width"],2)
            self.assertEqual(meta["source_height"],3)
            self.assertEqual(Image.MAX_IMAGE_PIXELS, ambient)
            with self.assertRaisesRegex(ValueError, "safe PNG or JPEG.*dimensions"):
                self.normalize(5)
            self.assertEqual(Image.MAX_IMAGE_PIXELS, ambient)
            with self.assertRaises(ValueError):
                self.normalize(8,b"invalid")
            self.assertEqual(Image.MAX_IMAGE_PIXELS, ambient)
        finally:
            Image.MAX_IMAGE_PIXELS = ambient  # isolate this baseline-regression test

    def test_limits_checked_before_verification_or_pixel_decode(self):
        probe = MagicMock()
        probe.size = (2, 3)
        probe.format = "PNG"
        probe.__enter__.return_value = probe
        ambient = Image.MAX_IMAGE_PIXELS
        try:
            with patch.object(image_safety.Image, "open", return_value=probe):
                with self.assertRaisesRegex(ValueError,"dimensions"):
                    self.normalize(5,b"dummy")
            probe.verify.assert_not_called()
            probe.load.assert_not_called()
            self.assertEqual(Image.MAX_IMAGE_PIXELS,ambient)
        finally:
            Image.MAX_IMAGE_PIXELS = ambient

    def test_cannot_relax_a_stricter_ambient_pillow_limit(self):
        ambient = Image.MAX_IMAGE_PIXELS
        try:
            Image.MAX_IMAGE_PIXELS = 4
            with self.assertRaises(ValueError):
                self.normalize(20)
            self.assertEqual(Image.MAX_IMAGE_PIXELS,4)
        finally:
            Image.MAX_IMAGE_PIXELS = ambient

    def test_disallowed_decoder_is_not_invoked_even_before_format_rejection(self):
        # Plain in-memory grayscale fixture; no malformed or crashing file.
        from PIL import TiffImagePlugin
        buf = io.BytesIO()
        with Image.new("L", (1, 1), 127) as pixel:
            pixel.save(buf, format="TIFF")
        with patch.object(TiffImagePlugin.TiffImageFile, "_open",
                          side_effect=AssertionError("TIFF decoder invoked")) as decoder:
            with self.assertRaises(ValueError):
                self.normalize(10, buf.getvalue())
            decoder.assert_not_called()

    def test_verification_and_decode_both_receive_explicit_allowed_formats(self):
        original = Image.open
        with patch.object(image_safety.Image, "open", wraps=original) as opened:
            self.normalize(6)
        self.assertEqual(opened.call_count, 2)
        self.assertEqual(set(opened.call_args_list[0].kwargs["formats"]), {"PNG", "JPEG"})
        self.assertEqual(set(opened.call_args_list[1].kwargs["formats"]), {"PNG"})
