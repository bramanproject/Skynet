import base64
from pathlib import Path
import tempfile
import os
import unittest
from unittest.mock import patch

from pilots.browser_desk import _session, driver
from pilots.screen_match import Frame, inspect_fixture, locate


def raster(*lines):
    colors = {".": b"\xff\xff\xff\xff", "#": b"\0\0\0\xff"}
    return Frame(len(lines[0]), len(lines), b"".join(colors[c] for c in "".join(lines)))


ICON = raster("###", "#.#", "###")


class ScreenMatch(unittest.TestCase):
    def test_move_to_bottom_right_without_old_coordinates(self):
        old = raster("###..", "#.#..", "###..", ".....")
        new = raster(".....", "..###", "..#.#", "..###")
        ref = old.crop(0, 0, 3, 3)
        self.assertNotEqual(new.crop(0, 0, 3, 3), ref)
        self.assertEqual(locate(new, ref), (2, 1, 3, 3))

    def test_duplicate_overlap_and_occlusion(self):
        self.assertIsNone(locate(raster("#####", "#.#.#", "#####"), ICON))
        self.assertIsNone(locate(raster("##.", "#.#", "###"), ICON))
        self.assertIsNone(locate(ICON, raster("...", "...", "...")))

    def test_never_wrap_over_row_boundary_or_shift_channels(self):
        wrapped = raster("..##", "#.#.", "####", "#...")
        self.assertIsNone(locate(wrapped, ICON))
        shifted = Frame(3, 4, b"x" + ICON.pixels + b"y"*11)
        self.assertIsNone(locate(shifted, ICON))

    def test_invalid_frame_and_crop(self):
        with self.assertRaises(ValueError):
            Frame(True, 1, b"1234")
        with self.assertRaises(ValueError):
            Frame(3, 3, b"tiny")
        with self.assertRaises(ValueError):
            ICON.crop(-1, 0, 3, 3)
        self.assertNotIn("pixels", repr(ICON))

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS") == "Linux", "ChromeDriver unavailable")
    def test_local_crm_screenshot(self):
        def fixture(call, element, folder, case):
            return inspect_fixture(call, element, folder)

        with patch("pilots.form_workspace.run", fixture):
            self.assertTrue(_session("audit-form", batch_data="crm"))

    def test_fixture_requires_unique_selection_and_no_interaction(self):
        for fault in ("", "foreign", "duplicate", "lookalike", "changed", "clicked"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as root:
                folder = Path(root)
                original = raster("###....", "#.#....", "###....")
                moved = raster("....###", "....#.#", "....###")
                duplicate = raster("###.###", "#.#.#.#", "###.###")
                blank = raster(".......", ".......", ".......")
                screens = iter([original, moved, moved if fault == "duplicate" else duplicate,
                                original if fault == "lookalike" else moved,
                                moved if fault == "changed" else blank])
                bounds = iter([(0, 0, 3, 3), (4, 0, 3, 3), (4, 0, 3, 3)])

                def call(method, path, data=None):
                    if path == "/url":
                        if method == "GET":
                            return "about:blank" if fault == "foreign" else (folder/"crm.html").as_uri()
                    elif path == "/execute/sync":
                        if "getBoundingClientRect" in data["script"]:
                            return next(bounds)
                        if ".hidden" in data["script"]:
                            return fault != "clicked"
                    elif path == "/screenshot":
                        return "fixture"
                    elif path == "/execute/async":
                        frame = next(screens)
                        return frame.width, frame.height, base64.b64encode(frame.pixels)
                    else:
                        self.fail(path)

                if fault:
                    with self.assertRaises(ValueError):
                        inspect_fixture(call, None, folder)
                else:
                    self.assertTrue(inspect_fixture(call, None, folder))
