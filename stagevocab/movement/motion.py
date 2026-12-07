"""Canonical source frames, body-relative measurements, and phase bounds."""

from dataclasses import dataclass
import hashlib
import json
import math
from math import atan2, cos, degrees, radians, sin
from statistics import median

JOINTS = ("left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist", "hip")
PHASES = ("预备", "主动作", "收势")
METRICS = {
    "right_height": "右腕高度", "left_height": "左腕高度",
    "right_travel": "右腕横向位移", "left_travel": "左腕横向位移",
    "spread": "双腕平均间距", "right_path": "右腕运动长度",
    "left_path": "左腕运动长度",
}


@dataclass(frozen=True)
class Frame:
    at: int
    points: tuple

    def joint(self, name):
        return self.points[JOINTS.index(name)]

    def record(self):
        return {"at": self.at, "joints": dict(zip(JOINTS, self.points))}


@dataclass(frozen=True)
class Clip:
    frames: tuple

    @property
    def identity(self):
        return hashlib.sha256(self.encode().encode("utf-8")).hexdigest()

    def encode(self):
        return json.dumps(self.record(), separators=(",", ":"), sort_keys=True)

    def record(self):
        return {"frames": [frame.record() for frame in self.frames]}


@dataclass(frozen=True)
class Phase:
    name: str
    start: int
    stop: int
    values: dict
    orientation: float = 0.0

    def record(self):
        return {"name": self.name, "start": self.start, "stop": self.stop,
                "values": self.values, "orientation": round(self.orientation, 4)}


def parse_clip(payload):
    rows = payload.get("frames") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not 9 <= len(rows) <= 900:
        raise ValueError("源片须有 9 至 900 帧")
    frames = []
    previous = -1
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("每帧须包含时间和关节坐标")
        stamp, points = row.get("at"), row.get("joints")
        if type(stamp) is not int or not previous < stamp <= 60_000:
            raise ValueError("帧时间须为严格递增的毫秒整数，且位于 0 至 60000")
        if not isinstance(points, dict) or set(points) != set(JOINTS):
            raise ValueError("每帧须包含约定的七个关节")
        coords = []
        for joint in JOINTS:
            xy = points[joint]
            if not isinstance(xy, (list, tuple)) or len(xy) != 2 or any(
                type(x) not in (int, float) or not -10000 <= x <= 10000 for x in xy
            ):
                raise ValueError("关节须包含两个有限坐标，范围为 -10000 至 10000")
            coords.append(tuple(float(x) if x else 0.0 for x in xy))
        frame = Frame(stamp, tuple(coords))
        if math.dist(frame.joint("left_shoulder"), frame.joint("right_shoulder")) < .001:
            raise ValueError("两肩间距过小，无法确定身体尺度")
        frames.append(frame)
        previous = stamp
    return Clip(tuple(frames))


def frame_orientation(frame):
    """Visual tilt of the shoulder line in image axes, in degrees.

    Positive values mean the right shoulder sits higher than the left (the
    image is rotated counter-clockwise relative to the body). Zero means the
    shoulders are level on the image.
    """
    left, right = frame.joint("left_shoulder"), frame.joint("right_shoulder")
    return degrees(atan2(left[1] - right[1], right[0] - left[0]))


def clip_orientation(clip):
    """Whole-clip plane rotation: the median shoulder-line tilt.

    A single clip-level angle absorbs a camera that was rotated once for the
    whole take, while genuine torso motion between frames stays measurable.
    """
    return median(frame_orientation(frame) for frame in clip.frames)


def body_points(frame, orientation=0.0):
    """Normalize to body axes: shoulder midpoint origin, shoulder width unit.

    The optional ``orientation`` (degrees, see :func:`clip_orientation`) is
    undone first, so a camera rotated in the image plane yields the same body
    coordinates as a level camera. Rotation never mirrors the body, so the
    signed wrist directions keep their real left/right and up/down meaning.
    """
    left, right = frame.joint("left_shoulder"), frame.joint("right_shoulder")
    scale = math.dist(left, right)
    mid_x, mid_y = ((a + b) / 2 for a, b in zip(left, right))
    angle = radians(orientation)
    cosine, sine = cos(angle), sin(angle)
    points = []
    for x, y in frame.points:
        bx, by = (x - mid_x) / scale, (mid_y - y) / scale
        points.append((bx * cosine + by * sine, -bx * sine + by * cosine))
    return tuple(points)


def measures(frames, orientation=0.0):
    left, right = [], []
    for frame in frames:
        points = body_points(frame, orientation)
        left.append(points[4])
        right.append(points[5])

    def mean(values):
        return sum(values) / len(values)

    def path(points):
        return sum(math.dist(a, b) for a, b in zip(points, points[1:]))

    return {
        "right_height": mean([p[1] for p in right]),
        "left_height": mean([p[1] for p in left]),
        "right_travel": right[-1][0] - right[0][0],
        "left_travel": left[-1][0] - left[0][0],
        "spread": mean([math.dist(a, b) for a, b in zip(left, right)]),
        "right_path": path(right), "left_path": path(left),
    }


def phases(clip):
    count = len(clip.frames)
    bounds = (0, count // 3, 2 * count // 3, count)
    orientation = clip_orientation(clip)
    return tuple(Phase(name, start, stop, measures(clip.frames[start:stop], orientation), orientation)
                 for name, start, stop in zip(PHASES, bounds, bounds[1:]))
