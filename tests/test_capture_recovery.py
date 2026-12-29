"""针对慢窗口、截图不可见、异常后的下一次截图做回归测试。"""
import os
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import snap


class CaptureRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = snap.App()
        cls.app.create_main()

    @classmethod
    def tearDownClass(cls):
        cls.app.quit()

    def tearDown(self):
        if self.app.capturing:
            self.app._cancel_capture()
        self.app.auto_enabled = True

    def test_hung_window(self):
        a = self.app
        entered = threading.Event()
        release = threading.Event()
        timed_out = threading.Event()

        def hung(*args):
            entered.set()
            if not release.wait(8):
                timed_out.set()
            return 123, (10, 10, 300, 200)

        with patch.object(snap, "window_at", hung):
            try:
                a.start_capture()
                self.assertTrue(entered.wait(2))
                hwnd = a.hwnd_overlay
                self.assertTrue(snap.user32.IsWindowVisible(hwnd))
                a._on_overlay(hwnd, snap.WM_KEYDOWN, snap.VK_F2, 0)
                self.assertFalse(a.auto_enabled)
                a._ov_down(60, 50)
                a._ov_move(380, 210)
                a._ov_up()
                self.assertEqual(a.sel, (60, 50, 320, 160))
                snap.user32.ShowWindow(hwnd, snap.SW_HIDE)
                a.start_capture()
                self.assertEqual(a.hwnd_overlay, hwnd)
                self.assertTrue(snap.user32.IsWindowVisible(hwnd))
                self.assertEqual(a.sel, (60, 50, 320, 160))
                a._ov_escape()
                self.assertFalse(a.capturing)
                a.start_capture()
                self.assertTrue(a.capturing)
                self.assertIsNone(a.auto_rect)
                self.assertFalse(timed_out.is_set(), "UI waited for slow query")
            finally:
                release.set()

    def test_failed_first_frame_releases_resources(self):
        a = self.app
        with patch.object(a, "_present_overlay", return_value=False), patch.object(a, "_balloon") as notify:
            a.start_capture()
            notify.assert_called_once()
        self.assertFalse(a.capturing)
        self.assertIsNone(a.hwnd_overlay)
        self.assertIsNone(a.hdc_screen)
        self.assertIsNone(a.dc_shot)
        self.assertIsNone(a._excl_owner)
        a.start_capture()
        self.assertTrue(a.capturing)
        a._on_overlay(a.hwnd_overlay, snap.WM_CLOSE, 0, 0)
        self.assertFalse(a.capturing)

    def test_selection_stops_idle_work(self):
        a = self.app
        a.start_capture()
        a.sel = (30, 40, 400, 200)
        with patch.object(a.window_probe, "request") as request, patch.object(a, "_redraw_overlay") as redraw:
            for x in range(50, 250):
                a._ov_move(x, 100)
            request.assert_not_called()
            redraw.assert_not_called()


if __name__ == "__main__":
    unittest.main()
