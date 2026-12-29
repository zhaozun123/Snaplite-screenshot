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

    def test_window_then_element_without_pointer_motion(self):
        a = self.app
        ready = threading.Event()
        a.auto_enabled = False
        a.start_capture()
        hwnd = a.hwnd_overlay
        vx, vy = a.vs[:2]
        with patch.object(a.window_probe, "query", return_value=(123, (vx, vy, 640, 480))), \
             patch.object(a.probe, "query", return_value=(vx + 40, vy + 50, 100, 60)), \
             patch.object(a.window_probe, "notify", lambda target: ready.set()), \
             patch.object(a.probe, "notify", lambda target: ready.set()):
            a.auto_enabled = True
            a._update_auto(80, 80)
            self.assertTrue(ready.wait(2))
            a._on_overlay(hwnd, snap.WM_PROBE_READY, 0, 0)
            self.assertEqual(a.auto_rect, (0, 0, 640, 480))
            ready.clear()
            a._on_overlay(hwnd, snap.WM_TIMER, snap.TIMER_ELEMENT, 0)
            self.assertTrue(ready.wait(2))
            a._on_overlay(hwnd, snap.WM_PROBE_READY, 0, 0)
            self.assertEqual(a.auto_rect, (40, 50, 100, 60))
            a._ov_down(80, 80)
            a._ov_up()
            self.assertEqual(a.sel, (40, 50, 100, 60))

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

    def test_edit_history_and_interrupted_gestures(self):
        a = self.app
        a.start_capture()
        hwnd = a.hwnd_overlay

        def send(msg, x, y):
            a._on_overlay(hwnd, msg, 0, (y << 16) | x)

        send(snap.WM_LBUTTONDOWN, 40, 50)
        send(snap.WM_LBUTTONUP, 440, 350)
        self.assertEqual(a.sel, (40, 50, 400, 300))
        a.shapes = [dict(t="pen", pts=[(70, 80)], w=4, color=1)]
        original = a._snap()
        send(snap.WM_LBUTTONDOWN, 180, 180)
        send(snap.WM_LBUTTONUP, 210, 195)
        moved = a._snap()
        self.assertEqual(a.sel, (70, 65, 400, 300))
        self.assertEqual(a.shapes[0]["pts"], [(100, 95)])
        a._undo()
        self.assertEqual(a._snap(), original)
        a._redo()
        self.assertEqual(a._snap(), moved)
        send(snap.WM_LBUTTONDOWN, 470, 365)
        send(snap.WM_LBUTTONUP, 450, 305)
        self.assertEqual(a.sel, (70, 65, 380, 240))
        a._undo()
        self.assertEqual(a._snap(), moved)
        a._begin_mode("pen")
        send(snap.WM_LBUTTONDOWN, 150, 150)
        send(snap.WM_MOUSEMOVE, 190, 180)
        a._on_overlay(hwnd, snap.WM_CAPTURECHANGED, 0, 0)
        self.assertIsNone(a.pending)
        self.assertEqual(a._snap(), moved)
        a._redo()
        self.assertEqual(a.sel, (70, 65, 380, 240))

    def test_ellipse_handles_and_width(self):
        a = self.app
        a.start_capture()
        a.sel = (30, 30, 500, 400)
        a._begin_mode("ellipse")
        a.pen_width = 0
        a._ov_down(100, 120)
        a._ov_move(320, 280)
        a._ov_up()
        a.sel_shape = a.shapes[0]
        a._ov_down(320, 280)
        self.assertEqual(a.drag_mode, "box_resize")
        a._ov_move(360, 300)
        a._ov_up()
        a._ov_down(230, 120)
        a._ov_move(250, 100)
        a._ov_up()
        self.assertEqual(a._shape_origin(a.shapes[0]), (100, 100, 360, 300))
        self.assertEqual(len(a.shapes), 1)
        name, x, y, width, height = next(r for r in a._tool_layout()[2] if r[0] == "@penw2")
        a._on_tool(a.hwnd_tool, snap.WM_LBUTTONUP, 0,
                   (int(y + height / 2) << 16) | int(x + width / 2))
        self.assertEqual(a.shapes[0]["w"], a.px(snap.PEN_WIDTHS[2]))
        a._undo()
        self.assertEqual(a.shapes[0]["w"], a.px(snap.PEN_WIDTHS[0]))

    def test_mosaic_incremental(self):
        points = []
        grid = snap.MosaicGrid()
        with patch.object(grid, "_extend", wraps=grid._extend) as extend:
            for i in range(80):
                points.append((i * 4, (i * 11) % 63))
                cells = grid.cells(points, 12, 20)
                self.assertEqual(cells, snap.MosaicGrid().cells(points, 12, 20))
                self.assertEqual(extend.call_args[0][1], i)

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
