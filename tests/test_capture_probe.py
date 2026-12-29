"""模拟无响应窗口，不访问真实终端。"""
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from capture_probe import LatestProbe, pick_region


class ProbeTests(unittest.TestCase):
    def test_slow_client_does_not_queue_pointer_history(self):
        entered = threading.Event()
        release = threading.Event()
        ready = threading.Event()
        calls = []

        def query(x, y):
            calls.append((x, y))
            if x == 1:
                entered.set()
                release.wait(3)
            return x, y, 100, 100

        worker = LatestProbe(query, lambda target: ready.set())
        worker.start()
        try:
            worker.request(11, (1, 0))
            self.assertTrue(entered.wait(2))
            worker.cancel()
            for x in range(2, 100):
                worker.request(12, (x, 0))
            self.assertIsNone(worker.take(12, (99, 0)))
            self.assertEqual(calls, [(1, 0)])
            self.assertFalse(ready.is_set())
            release.set()
            self.assertTrue(ready.wait(2))
            self.assertEqual(calls, [(1, 0), (99, 0)])
            self.assertEqual(worker.take(12, (99, 0), 3), (99, 0, 100, 100))
            self.assertIsNone(worker.take(12, (99, 0)))
        finally:
            release.set()
            worker.stop()
            worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_stale_results(self):
        ready = threading.Event()
        worker = LatestProbe(lambda x, y: (1, 2, 3, 4), lambda target: ready.set())
        worker.start()
        try:
            for target, point, age in [(2, (4, 5), 3), (1, (8, 9), 3), (1, (4, 5), 0)]:
                ready.clear()
                worker.request(1, (4, 5))
                self.assertTrue(ready.wait(2))
                self.assertIsNone(worker.take(target, point, age))
        finally:
            worker.stop()
            worker.join(2)

    def test_clipping_and_element_fallback(self):
        desktop = (-1000, 0, 2000, 900)
        window = (-1020, -10, 800, 700)
        point = (-800, 140)
        for invalid in (None, window, (0, 0, 100, 80), (-802, 139, 4, 4)):
            self.assertEqual(pick_region(window, invalid, point, desktop, 24),
                             ((0, 0, 780, 690), "窗口"))
        self.assertEqual(pick_region(window, (-810, 115, 60, 70), point, desktop, 24),
                         ((190, 115, 60, 70), "区域"))
        self.assertEqual(pick_region(window, None, (123, 123), desktop, 24), (None, ""))


if __name__ == "__main__":
    unittest.main()
