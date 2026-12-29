"""只在 GitHub Windows runner 测试打包产物。只给测试进程的窗口发消息。"""
import ctypes
from ctypes import wintypes as w
import os
import subprocess
import time


user = ctypes.windll.user32
user.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
user.FindWindowW.restype = w.HWND
user.IsWindowVisible.argtypes = [w.HWND]
user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]


def find(name, owner=None):
    hwnd = user.FindWindowW(name, None)
    if hwnd and user.IsWindowVisible(hwnd):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if owner is None or owner == pid.value:
            return hwnd, pid.value
    return None


def wait_for(fn, label):
    until = time.monotonic() + 15
    while time.monotonic() < until:
        result = fn()
        if result:
            return result
        time.sleep(0.05)
    raise RuntimeError("Timeout: " + label)


def post(hwnd, msg, wp=0, lp=0):
    if not user.PostMessageW(hwnd, msg, wp, lp):
        raise ctypes.WinError()


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or user.FindWindowW("SnapLiteMain", None):
        raise RuntimeError("Run on a clean GitHub Actions Windows runner only")
    proc = subprocess.Popen([os.path.abspath("dist/SnapLite.exe")])
    panel = None
    try:
        panel, pid = wait_for(lambda: find("SnapLiteMain"), "start packaged app")
        for i in range(3):
            post(panel, 0x8001, 0, 0x0203)  # 托盘双击
            overlay, _ = wait_for(lambda: find("SnapLiteOverlay", pid), "show overlay")
            post(overlay, 0x0100, 0x71)  # F2
            post(overlay, 0x0201, 1, (60 << 16) | 60)
            post(overlay, 0x0202, 0, (320 << 16) | 420)
            wait_for(lambda: find("SnapLiteTool", pid), "show annotation toolbar")
            post(overlay, 0x0100, 0x1B)  # Esc
            wait_for(lambda: not find("SnapLiteOverlay", pid)
                     and not find("SnapLiteTool", pid), "close capture")
            print("Packaged capture cycle", i + 1, "OK")
    finally:
        if panel and find("SnapLiteMain", pid):
            post(panel, 0x0010)
        proc.wait(timeout=15)
    if proc.returncode:
        raise RuntimeError("Unexpected exit code %d" % proc.returncode)


if __name__ == "__main__":
    main()
