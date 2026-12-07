"""Review the coordinate continuity of a captured body without re-ranking words."""

from math import acos, degrees, dist, hypot

from stagevocab.movement.motion import (JOINTS, body_points, clip_orientation,
                                        frame_orientation, phases)
from stagevocab.movement.timing import limits, subsample, time_bins, time_intervals

LINKS=(("left_shoulder","right_shoulder"),("left_shoulder","left_elbow"),
       ("right_shoulder","right_elbow"),("left_elbow","left_wrist"),("right_elbow","right_wrist"),
       ("left_shoulder","hip"),("right_shoulder","hip"))


def shoulder_scale(frame):
    return dist(frame.joint("left_shoulder"),frame.joint("right_shoulder"))


def shoulder_change(first,second):
    before,after=shoulder_scale(first),shoulder_scale(second)
    return float(max(before,after)/min(before,after)-1)


def elbow_angle(frame,side):
    shoulder,elbow,wrist=(frame.joint(side+"_"+joint) for joint in ("shoulder","elbow","wrist"))
    a=shoulder[0]-elbow[0],shoulder[1]-elbow[1]
    b=wrist[0]-elbow[0],wrist[1]-elbow[1]
    divisor=hypot(*a)*hypot(*b)
    if divisor<1e-9:
        return None
    factor=max(-1,min(1,(a[0]*b[0]+a[1]*b[1])/divisor))
    return degrees(acos(factor))


def image_extent(clip):
    all_points=[point for frame in clip.frames for point in frame.points]
    return [min(row[0] for row in all_points),min(row[1] for row in all_points),
            max(row[0] for row in all_points),max(row[1] for row in all_points)]


def diagnostics(clip,raw):
    config=limits(raw)
    timing=time_intervals(clip,config["gap_factor"])
    flags=[]
    lookup={}
    for event in timing["gaps"]:
        index=event["to"]
        first=clip.frames[index-1]
        second=clip.frames[index]
        weight=shoulder_change(first,second)
        left,right=body_points(first),body_points(second)
        moved=[(name,dist(left[JOINTS.index(name)],right[JOINTS.index(name)]))
               for name in ("left_wrist","right_wrist")]
        row=[]
        if event["above"]:
            row.append({"kind":"不等间隔","actual":event["length"],"limit":timing["median"]*config["gap_factor"],"unit":"ms"})
        if weight>config["shoulder_change"]:
            row.append({"kind":"肩宽突变","actual":weight,"limit":config["shoulder_change"],"unit":"比例"})
        for name,length in moved:
            if length>config["max_span"]:
                row.append({"kind":"左腕跳动" if name=="left_wrist" else "右腕跳动","actual":length,
                            "limit":config["max_span"],"unit":"肩宽"})
        for item in row:
            issue={**item,"frame":index,"at":second.at}
            flags.append(issue)
            lookup.setdefault(index,[]).append(item["kind"])
    sections=phases(clip)
    extra=[point for arc in sections for point in (arc.start,arc.stop-1)]
    extra.extend(lookup.keys())
    printed=closest_samples(clip,config["stride"],extra)
    index_quality=[]
    for index in printed:
        frame=clip.frames[index]
        stage=next(arc.name for arc in sections if arc.start<=index<arc.stop)
        index_quality.append({"index":index,"at":frame.at,"phase":stage,"scale":shoulder_scale(frame),
                              "left_angle":elbow_angle(frame,"left"),"right_angle":elbow_angle(frame,"right"),
                              "flags":lookup.get(index,[])})
    return {
        "id":clip.identity,"frame_count":len(clip.frames),"bounds":image_extent(clip),"config":config,
        "timing":{key:value for key,value in timing.items() if key!="gaps"},"bins":time_bins(clip,timing),
        "flags":flags,"samples":index_quality,"links":LINKS,
    }


def closest_samples(clip,stride,required):
    return subsample(len(clip.frames),stride,tuple(required))


def inspect_frame(clip,index):
    if type(index) is not int or not 0<=index<len(clip.frames):
        raise ValueError("请选已有的源片帧。")
    frame=clip.frames[index]
    orientation=clip_orientation(clip)
    readings=body_points(frame,orientation)
    joints=[{"id":name,"x":point[0],"y":point[1],"body_x":local[0],"body_y":local[1]}
            for name,point,local in zip(JOINTS,frame.points,readings)]
    links=[{"start":a,"stop":b,"size":dist(frame.joint(a),frame.joint(b))} for a,b in LINKS]
    return {"index":index,"at":frame.at,"joints":joints,"links":links,
            "frame_tilt_deg":round(frame_orientation(frame),4),
            "orientation_deg":round(orientation,4),
            "image_axes":"画面右方为 +x、下方为 +y",
            "body_axes":"身体右方为 +x、上方为 +y，按整片肩线转回后按肩宽归一"}
