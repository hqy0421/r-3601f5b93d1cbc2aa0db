"""Export a teacher's original coordinate readings with original timestamps."""

import csv
from io import StringIO

from stagevocab.movement.inspection import inspect_frame
from stagevocab.motion import JOINTS,phases


def coordinate_rows(clip,start,stop,which):
    if type(start) is not int or type(stop) is not int or not 0<=start<stop<=len(clip.frames):
        raise ValueError("导出区间须来自原片且至少包含一帧。")
    if not isinstance(which, str) or which and which not in JOINTS:
        raise ValueError("请选择七个已有的关节，或留空导出全部。")
    groups=phases(clip)
    rows=[]
    for index in range(start,stop):
        value=inspect_frame(clip,index)
        phase=next(part.name for part in groups if part.start<=index<part.stop)
        for joint in value["joints"]:
            if which and joint["id"]!=which:
                continue
            rows.append((index+1,value["at"],phase,joint["id"],joint["x"],joint["y"],joint["body_x"],joint["body_y"]))
    return rows


def coordinates_csv(clip,start,stop,which):
    target=StringIO(newline="")
    split=csv.writer(target)
    split.writerow(("frame","time_ms","phase","joint","image_x","image_y","shoulder_width_x","shoulder_width_y"))
    split.writerows(coordinate_rows(clip,start,stop,which))
    return "\ufeff"+target.getvalue()
