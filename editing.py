"""选区、标注和马赛克网格。无需 Windows 即可测试。"""
from math import hypot


def snapshot(selection, shapes):
    """选区与屏幕坐标标注必须同时回滚。临时缓存不进快照。"""
    copies = []
    for shape in shapes:
        data = {k: v for k, v in shape.items() if not k.startswith("_")}
        if "pts" in data:
            data["pts"] = list(data["pts"])
        copies.append(data)
    return selection, copies


def box_handles(origin):
    """保持四角编号 1..4，后四个为上、右、下、左。"""
    x1, y1, x2, y2 = origin
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    mx, my = (left + right) // 2, (top + bottom) // 2
    return ((left, top), (right, top), (right, bottom), (left, bottom),
            (mx, top), (right, my), (mx, bottom), (left, my))


def resize_box(origin, handle, point, minimum):
    """只移动相应的边，固定对边，避免宽高变成零使图形无法再选中。"""
    (left, top), _, (right, bottom) = box_handles(origin)[:3]
    x, y = point
    if handle in (1, 4, 8):
        left = min(x, right - minimum)
    if handle in (2, 3, 6):
        right = max(x, left + minimum)
    if handle in (1, 2, 5):
        top = min(y, bottom - minimum)
    if handle in (3, 4, 7):
        bottom = max(y, top + minimum)
    return left, top, right, bottom


class MosaicGrid:
    """绘制期间 pts 只追加，移动和撤销时换列表。每条笔迹只保留最新网格。"""

    def __init__(self):
        self._entries = {}

    def cells(self, pts, blk, r):
        key = (id(pts), blk, r)
        entry = self._entries.get(key)
        if entry and entry[0] is pts and entry[1] <= len(pts):
            _, start, cells = entry
            if start == len(pts):
                return cells
        else:
            if len(self._entries) >= 64:
                self._entries.clear()
            start, cells = 0, set()
        self._extend(pts, start, cells, blk, r)
        self._entries[key] = (pts, len(pts), cells)
        return cells

    @staticmethod
    def _extend(pts, start, cells, blk, r):
        rr = r * r
        step = max(1.0, blk * 0.45)

        def add(cx, cy):
            # 网格下标不能为负：负数会让后面的取色读到 buffer 尾部
            # （Python 负索引回绕），取到屏幕底部的像素当平均色
            gx0 = max(0, int((cx - r) // blk))
            gx1 = max(0, int((cx + r) // blk))
            gy0 = max(0, int((cy - r) // blk))
            gy1 = max(0, int((cy + r) // blk))
            for gy in range(gy0, gy1 + 1):
                for gx in range(gx0, gx1 + 1):
                    ddx = gx * blk + blk * 0.5 - cx
                    ddy = gy * blk + blk * 0.5 - cy
                    if ddx * ddx + ddy * ddy <= rr:
                        cells.add((gx, gy))

        for i in range(start, len(pts)):
            px_, py_ = pts[i]
            add(px_, py_)
            if i:
                qx, qy = pts[i - 1]
                seg = hypot(px_ - qx, py_ - qy)
                k = int(seg / step)
                for j in range(1, k):
                    t = j / float(k)
                    add(qx + (px_ - qx) * t, qy + (py_ - qy) * t)
