"""Run teacher-authored quantitative checks alongside the offline suggestions."""

from stagevocab.catalog.fields import code, number, schema, sequence, text, unique
from stagevocab.motion import METRICS, PHASES, phases


def suggested_checks():
    return {"name":"课堂动作观察","checks":[
        {"id":"high","name":"主动作右腕","metric":"right_height","phase":"主动作","lower":-.9,"upper":.4},
        {"id":"arrival","name":"收势腕间距","metric":"spread","phase":"收势","lower":0.0,"upper":1.8},
    ]}


def normalize(raw):
    schema(raw,"name checks","观察卡")
    answers=[]
    for row in sequence(raw["checks"],35,"动作观察"):
        schema(row,"id name metric phase lower upper","观察指标")
        key,phase=row["metric"],row["phase"]
        if not isinstance(key,str) or key not in METRICS or phase not in PHASES:
            raise ValueError("动作观察须使用已支持的指标和阶段。")
        lo=number(row["lower"],-1000,1000,"最小读数")
        hi=number(row["upper"],lo,1000,"最大读数")
        answers.append({"id":code(row["id"],"检查编号"),"name":text(row["name"],"检查标题",62),
                        "metric":key,"phase":phase,"lower":lo,"upper":hi})
    return {"name":text(raw["name"],"观察卡标题",70),"checks":unique(answers,"观察卡")}


def report_checks(clip,raw):
    rubric=normalize(raw)
    part={row.name:row for row in phases(clip)}
    results=[]
    for row in rubric["checks"]:
        arc=part[row["phase"]]
        actual=arc.values[row["metric"]]
        lo,hi=row["lower"],row["upper"]
        result="偏低" if actual<lo else "偏高" if actual>hi else "范围内"
        results.append({**row,"range":[arc.start,arc.stop],"start_at":clip.frames[arc.start].at,
                        "end_at":clip.frames[arc.stop-1].at,"value":actual,"assessment":result,
                        "label":METRICS[row["metric"]]})
    return {"id":clip.identity,"name":rubric["name"],"checks":results,
            "outside":sum(row["assessment"]!="范围内" for row in results)}
