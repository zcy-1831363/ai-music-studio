"""按四分音符拍数线性改变 BPM。节点从第 0 拍开始，秒数从 0 累计。

python tempo.py 0=74 16=88 32=70 --target 24
模块用法为 TempoMap([(0, 74), (16, 88), (32, 70)], target=24).seconds_at(8)
"""

import argparse
import bisect
import json
import math


def _positive(value, label):
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise ValueError(f"{label}须为有限正数")
    return x


def _span(beats, a, b):
    """对 60 / BPM 沿拍轴积分，相邻速度非常接近时用 log1p 减少误差。"""
    if a == b:
        return beats * (60.0 / a)
    delta = b - a
    ratio_log = math.log1p(delta / a) if abs(delta) < a / 2 else math.log(b) - math.log(a)
    return beats * (60 * ratio_log / delta)


def _times(points):
    times = [0.0]
    for (x, a), (y, b) in zip(points, points[1:]):
        t = times[-1] + _span(y - x, a, b)
        if not math.isfinite(t) or t <= times[-1]:
            raise ValueError("节点间隔或速度超出可计算范围")
        times.append(t)
    return tuple(times)


class TempoMap:
    """可选目标时长等比缩放所有速度。若结果超出指定速度边界则报错。"""

    def __init__(self, points, target=None, min_bpm=None, max_bpm=None):
        data = tuple((float(x), _positive(b, "BPM")) for x, b in points)
        if len(data) < 2 or data[0][0] != 0:
            raise ValueError("至少需要两个节点且首拍须为 0")
        self.beats = tuple(x for x, _ in data)
        for x, y in zip(self.beats, self.beats[1:]):
            if not math.isfinite(y) or y <= x:
                raise ValueError("拍数须有限并严格递增")
        lo = 0 if min_bpm is None else _positive(min_bpm, "最低速度")
        hi = math.inf if max_bpm is None else _positive(max_bpm, "最高速度")
        if lo > hi:
            raise ValueError("最低速度不能大于最高速度")
        target = None if target is None else _positive(target, "目标秒数")
        self.scale = 1.0 if target is None else _times(data)[-1] / target
        self.points = tuple((x, _positive(b * self.scale, "实际 BPM")) for x, b in data)
        for x, bpm in self.points:
            if not lo <= bpm <= hi:
                raise ValueError(f"第 {x:g} 拍需要 {bpm:.8g} BPM，超出指定范围")
        self.seconds = _times(self.points)
        if target is not None:
            if not math.isclose(self.seconds[-1], target, rel_tol=1e-12) or self.seconds[-2] >= target:
                raise ValueError("目标时长超出计算精度")
            self.seconds = (*self.seconds[:-1], target)

    def seconds_at(self, beat):
        """返回指定拍位的累计秒数，查询范围包括首尾节点。"""
        x = float(beat)
        if not 0 <= x <= self.beats[-1]:
            raise ValueError("拍位超出速度图范围")
        i = bisect.bisect_right(self.beats, x) - 1
        start, a = self.points[i]
        if x == start:
            return self.seconds[i]
        end, b = self.points[i + 1]
        current = a + (b - a) * ((x - start) / (end - start))
        return self.seconds[i] + _span(x - start, a, current)

    def as_dict(self):
        return {
            "scale": self.scale,
            "duration_seconds": self.seconds[-1],
            "points": [
                {"beat": x, "bpm": b, "seconds": t}
                for (x, b), t in zip(self.points, self.seconds)
            ],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("points", nargs="+", metavar="拍位=BPM")
    parser.add_argument("--target", type=float, help="末拍的目标秒数，等比调整全部 BPM")
    parser.add_argument("--min-bpm", type=float, help="实际 BPM 下限")
    parser.add_argument("--max-bpm", type=float, help="实际 BPM 上限")
    args = parser.parse_args()
    try:
        if any(item.count("=") != 1 for item in args.points):
            raise ValueError("节点格式为 拍位=BPM，例如 16=88")
        data = [item.split("=") for item in args.points]
        tempo = TempoMap(data, args.target, args.min_bpm, args.max_bpm)
    except (ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(tempo.as_dict(), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
