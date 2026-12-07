"""Bind room activities to real motion clips and schedule teacher-led run-throughs."""

from datetime import date

from stagevocab.catalog.fields import code, local_day, minutes, number, schema, sequence, sha, text, unique
from stagevocab.motion import PHASES,phases

ACTIVITIES=("活动准备","观察动作","口头讨论","伸展缓和")


def default_outline():
    return {"name":"动作观察课堂","teacher":"任课教师","room":"排练室","date":date.today().isoformat(),"start":600,"end":645,
            "items":[{"id":"begin","title":"准备教室","kind":"活动准备","clip":"","phase":"","repeats":1,"minutes":3,"note":"检查地面与座位"}]}


def _stage(library,row):
    schema(row,"id title kind clip phase repeats minutes note","课堂步骤")
    identity=code(row["id"],"步骤编号")
    activity=row["kind"]
    if activity not in ACTIVITIES:
        raise ValueError("请选择已有的课堂活动类型。")
    clip_id=row["clip"]
    slice_name=row["phase"]
    recording=None
    if clip_id:
        clip=library.get(sha(clip_id))
        if not isinstance(slice_name,str) or slice_name not in ("",*PHASES):
            raise ValueError("请选择全片或一个已有动作阶段。")
        start,stop=0,len(clip.frames)
        if slice_name:
            part=next(part for part in phases(clip) if part.name==slice_name)
            start,stop=part.start,part.stop
        recording={"clip":clip_id,"start":start,"stop":stop,"duration":clip.frames[stop-1].at-clip.frames[start].at,
                   "at":clip.frames[start].at,"end":clip.frames[stop-1].at}
    elif slice_name or activity=="观察动作":
        raise ValueError("动作观察需要一条已导入的源片。")
    repeats=number(row["repeats"],1,12,"播放轮数",True)
    frame=number(row["minutes"],0,50,"步骤预留分钟",True)
    if recording is None and frame==0:
        raise ValueError("不含源片的课堂步骤需安排时间。")
    return {"id":identity,"title":text(row["title"],"活动标题",58),"kind":activity,"clip":clip_id,
            "phase":slice_name,"repeats":repeats,"minutes":frame,"note":text(row["note"],"课堂提示",130,True),
            "recording":recording}


def prepare_outline(library,raw):
    schema(raw,"name teacher room date start end items","课堂流程")
    through=[_stage(library,row) for row in sequence(raw["items"],35,"课堂活动")]
    begin,end=minutes(raw["start"]),minutes(raw["end"])
    if end<=begin:
        raise ValueError("结束时间须晚于课堂开始。")
    unique(through,"课堂活动")
    total=begin*60_000
    rows=[]
    for row in through:
        play=row["recording"]["duration"]*row["repeats"] if row["recording"] else 0
        span=play+row["minutes"]*60_000
        rows.append({**row,"from_ms":total,"to_ms":total+span,"play_ms":play,"over":total+span>end*60_000})
        total+=span
    return {"name":text(raw["name"],"课堂主题",70),"teacher":text(raw["teacher"],"任课教师",58),
            "room":text(raw["room"],"使用教室",55),"date":local_day(raw["date"]).isoformat(),
            "start":begin,"end":end,"rows":rows,"through_ms":total,"available_ms":end*60_000,
            "motion_ms":sum(row["play_ms"] for row in rows),"over":max(0,total-end*60_000)}


def duplicate_slot(a,b):
    if a["date"]!=b["date"]:
        return None
    low,high=max(a["start"],b["start"]),min(a["end"],b["end"])
    match_room=a["room"].casefold()==b["room"].casefold()
    match_staff=a["teacher"].casefold()==b["teacher"].casefold()
    if low>=high or not (match_room or match_staff):
        return None
    return {"from":low,"to":high,"room":match_room,"teacher":match_staff}
