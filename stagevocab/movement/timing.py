"""Inspectable timing and capture characteristics of the original coordinate data."""

from statistics import median

from stagevocab.catalog.fields import number, schema


def limits(raw):
    schema(raw,"stride gap_factor shoulder_change max_span","采集检查条件")
    stride=number(raw["stride"],1,120,"展示间隔帧",True)
    factor=number(raw["gap_factor"],1.1,20,"相比中位间隔倍数")
    shoulder=number(raw["shoulder_change"],.05,2,"肩宽变化比例")
    span=number(raw["max_span"],.15,10,"最大相邻腕位移动（肩宽）")
    return {"stride":stride,"gap_factor":factor,"shoulder_change":shoulder,"max_span":span}


def configured():
    return {"stride":3,"gap_factor":2.25,"shoulder_change":.35,"max_span":1.1}


def time_intervals(clip,factor):
    steps=[b.at-a.at for a,b in zip(clip.frames,clip.frames[1:])]
    normal=median(steps)
    gaps=[
        {"from":index,"to":index+1,"start":clip.frames[index].at,"end":clip.frames[index+1].at,
         "length":length,"above":length>normal*factor}
        for index,length in enumerate(steps)
    ]
    return {"median":normal,"max":max(steps),"min":min(steps),"gaps":gaps,
            "cadence":1000/normal,"duration":clip.frames[-1].at-clip.frames[0].at}


def subsample(count,stride,extra=()):
    indexes=set(range(0,count,stride))
    indexes.update((0,count-1,*extra))
    return sorted(index for index in indexes if 0<=index<count)


def time_bins(clip,intervals,groups=12):
    start=clip.frames[0].at
    stop=clip.frames[-1].at
    if start==stop:
        return []
    bins=[{"start":start+i*(stop-start)/groups,"end":start+(i+1)*(stop-start)/groups,"points":0,"warnings":0}
          for i in range(groups)]
    for frame in clip.frames:
        index=min(groups-1,(frame.at-start)*groups//(stop-start))
        bins[index]["points"]+=1
    for gap in intervals["gaps"]:
        if not gap["above"]:
            continue
        index=min(groups-1,(gap["end"]-start)*groups//(stop-start))
        bins[index]["warnings"]+=1
    return bins
