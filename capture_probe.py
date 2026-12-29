"""异步窗口和控件识别。仅依赖标准库，不持有任何截图像素。"""
import threading
from time import monotonic


class LatestProbe(threading.Thread):
    """每类查询一个后台线程，最多一个执行中、一个待执行、一个结果。

    调用系统接口时不持锁。切换截图、开始拖选或关闭识别只作废序号，
    永远不在 UI 线程等待慢窗口。通知只带信号，数据由 UI 主动取。
    """

    def __init__(self, query, notify, initialize=None, finalize=None):
        super().__init__(daemon=True)
        self.query = query
        self.notify = notify
        self.initialize = initialize
        self.finalize = finalize
        self._cv = threading.Condition()
        self._serial = 0
        self._pending = self._result = None
        self._stopped = False

    def request(self, target, point):
        with self._cv:
            self._serial += 1
            self._result = None
            self._pending = (self._serial, target, point, monotonic())
            self._cv.notify()

    def take(self, target, point, max_age=0.45):
        with self._cv:
            item, self._result = self._result, None
        if item is None:
            return None
        dest, pos, started, value = item
        if dest == target and pos == point and monotonic() - started <= max_age:
            return value
        return None

    def cancel(self):
        with self._cv:
            self._serial += 1
            self._pending = self._result = None

    def stop(self):
        with self._cv:
            self._stopped = True
            self._pending = self._result = None
            self._cv.notify()

    def run(self):
        if self.initialize and not self.initialize():
            return
        try:
            while True:
                with self._cv:
                    self._cv.wait_for(lambda: self._stopped or self._pending is not None)
                    if self._stopped:
                        return
                    serial, target, point, started = self._pending
                    self._pending = None
                try:
                    value = self.query(*point)
                except Exception:
                    value = None
                with self._cv:
                    if self._stopped or serial != self._serial:
                        continue
                    self._result = (target, point, started, value)
                self.notify(target)
        finally:
            if self.finalize:
                self.finalize()


def contains(rect, point):
    if not rect:
        return False
    x, y, width, height = rect
    return x <= point[0] < x + width and y <= point[1] < y + height


def pick_region(window, element, point, desktop, minimum):
    """拒绝过期或过大的控件，裁剪跨屏窗口，返回遮罩本地坐标。"""
    if not contains(window, point) or not contains(desktop, point):
        return None, ""
    x, y, width, height = window
    source = "窗口"
    if contains(element, point):
        ex, ey, ew, eh = element
        if (ex >= x - 2 and ey >= y - 2 and ex + ew <= x + width + 2
                and ey + eh <= y + height + 2 and min(ew, eh) >= minimum
                and ew * eh < width * height * 0.62):
            x, y, width, height = element
            source = "区域"
    vx, vy, vw, vh = desktop
    right, bottom = min(x + width, vx + vw), min(y + height, vy + vh)
    x, y = max(vx, x), max(vy, y)
    return (x - vx, y - vy, right - x, bottom - y), source
