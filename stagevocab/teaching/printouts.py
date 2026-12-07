"""Printable studio inspection, observer, and classroom time sheets."""

from html import escape
from xml.etree import ElementTree as ET
from datetime import datetime, timezone

from stagevocab.movement.inspection import LINKS,image_extent
from stagevocab.movement.motion import clip_orientation


def plain(value):
    return escape(str(value) if value is not None else "—",quote=True)


def rows(title,data):
    def tr(items,tag):
        return "<tr>"+"".join("<"+tag+">"+plain(item)+"</"+tag+">" for item in items)+"</tr>"
    return "<table><thead>"+tr(title,"th")+"</thead><tbody>"+"".join(tr(row,"td") for row in data)+"</tbody></table>"


def page(title,body):
    css=(
        "body{margin:14mm;color:#21413a;font:11pt system-ui}h1{font-size:21pt}h2{margin-top:16px;font-size:14pt}"
        "table{width:100%;border-collapse:collapse;margin:9px 0 13px}th,td{border:1px solid #91a298;padding:4px 7px;text-align:left}"
        "th{background:#e9f1e9}tr,article,figure{break-inside:avoid}thead{display:table-header-group}"
        ".frames{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}figure{margin:0;padding:4px;border:1px solid #b5bdb4}"
        "svg{width:100%;display:block}figcaption{font-size:10pt}.line{border-bottom:1px solid;padding:5px}"
        "@media print{body{margin:0}}@media screen and (max-width:650px){.frames{grid-template-columns:repeat(2,1fr)}}"
    )
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+plain(title)+"</title><style>"+css+
            "</style><body><h1>"+plain(title)+"</h1>"+body+"</body></html>")


def minute(value):
    hours,amount=divmod(value,60)
    return f"{hours:02d}:{amount:02d}"


def clock(milliseconds):
    span=round(milliseconds/1000)
    hours,remainder=divmod(span,3600)
    minutes,seconds=divmod(remainder,60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def frame_plot(clip,index,extent=None):
    points=clip.frames[index]
    low,upper,right,bottom=extent or image_extent(clip)
    scale=min(135/max(1,right-low),105/max(1,bottom-upper))
    def pos(point):
        return 92+(point[0]-(low+right)/2)*scale,68+(point[1]-(upper+bottom)/2)*scale

    root=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox="0 0 184 135",role="img",
                    attrib={"aria-label":"原片第 "+str(index+1)+" 帧"})
    ET.SubElement(root,"rect",x="0",y="0",width="184",height="135",fill="#ecf3eb")
    for first,last in LINKS:
        a,b=pos(points.joint(first)),pos(points.joint(last))
        ink="#ab6346" if last=="right_wrist" else "#486f62"
        ET.SubElement(root,"line",x1=f"{a[0]:g}",x2=f"{b[0]:g}",y1=f"{a[1]:g}",y2=f"{b[1]:g}",
                      stroke=ink,attrib={"stroke-width":"3","stroke-linecap":"round"})
    for value in points.points:
        x,y=pos(value)
        ET.SubElement(root,"circle",cx=f"{x:g}",cy=f"{y:g}",r="2.8",fill="#466c5b")
    return ET.tostring(root,encoding="unicode")


def finite(value):
    if value is None:
        return "—"
    return round(value,3)


def capture_sheet(clip,inspection,labels,notes):
    caption=(labels or {}).get("title","未命名源片")
    tilt=round(clip_orientation(clip),2)
    orientation=("<p>画面方向：相机整体倾角 "+str(tilt)+"°（画面右 +x、下 +y）；"
                 "身体方向已按肩线转回水平（身体右 +x、上 +y）后再判词义。</p>")
    overview=("<p>"+plain(caption)+" · "+str(inspection["frame_count"])+" 帧，中位间隔 "
              +str(inspection["timing"]["median"])+" ms。</p>"+orientation)
    data=[(row["frame"]+1,row["at"],row["kind"],finite(row["actual"]),finite(row["limit"]),row["unit"])
          for row in inspection["flags"]]
    detail=rows(("帧","时间 ms","检查项","实际","阈值","单位"),data)
    annotations=[(row["frame"]+1,row["at"],row["category"],row["author"],row["text"],"已复核" if row["reviewed"] else "待复核")
                 for row in notes]
    display_indexes=[item for item in inspection["samples"] if item["flags"]][0:8]
    if not display_indexes:
        display_indexes=inspection["samples"][:8]
    frames='<div class="frames">'+"".join(
        "<figure>"+frame_plot(clip,row["index"],inspection["bounds"])+"<figcaption>"+
        plain(row["phase"]+f" · 第 {row['index']+1} 帧 · {row['at']} ms")+"</figcaption></figure>" for row in display_indexes
    )+"</div>"
    return page("合成骨架采集观察",overview+"<h2>帧观察</h2>"+frames+"<h2>需要复核的读数</h2>"+detail+
                "<h2>课堂备注</h2>"+rows(("原帧","时间 ms","类别","记录人","备注","状态"),annotations))


def lesson_sheet(view):
    intro=("<p>"+plain(view["date"])+" · "+plain(view["teacher"])+" · "+plain(view["room"])+" · "+
           minute(view["start"])+"–"+minute(view["end"])+"</p>")
    report=[]
    for row in view["rows"]:
        example=row["recording"]
        evidence=(f"第 {example['start']+1} 至 {example['stop']} 帧" if example else "—")
        report.append((row["title"],row["kind"],clock(row["from_ms"]),clock(row["to_ms"]),
                       evidence,row["repeats"],row["note"],"已超时" if row["over"] else "当堂可用"))
    schedule=rows(("活动","类别","开始","结束","动作源片范围","播放轮数","提示","时间核对"),report)
    return page(view["name"],intro+"<h2>课堂时间表</h2>"+schedule+"<p class=line>场务复核 ____________________</p>")


def _ical(value):
    return value.replace("\\","\\\\").replace(",","\\,").replace(";","\\;").replace("\n","\\n")


def lesson_calendar(identity,view):
    date=view["date"].replace("-","")
    now=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    end = date+"T"+minute(view["end"]).replace(":","")+"00"
    if view["end"]==1440:
        from datetime import date as day,timedelta

        end=(day.fromisoformat(view["date"])+timedelta(days=1)).strftime("%Y%m%dT000000")
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//StageVocab//Teaching lesson//ZH","BEGIN:VEVENT",
           "UID:"+identity+"-"+date+"@stagevocab.local","DTSTAMP:"+now,
           "DTSTART:"+date+"T"+minute(view["start"]).replace(":","")+"00","DTEND:"+end,
           "SUMMARY:"+_ical(view["name"]),"LOCATION:"+_ical(view["room"]),
           "DESCRIPTION:"+_ical(view["teacher"]+" · "+str(len(view["rows"]))+" 个活动"),
           "END:VEVENT","END:VCALENDAR"]
    output=[]
    for line in lines:
        current=""
        for char in line:
            if len((current+char).encode("utf-8"))>75:
                output.append(current)
                current=" "
            current+=char
        if current:
            output.append(current)
    return "\r\n".join(output)+"\r\n"

def framing_sheet(data,labels=None):
    box=data["box"]
    title=(labels or {}).get("title","未命名源片")
    joint=rows(("关节","出框帧","近边帧","最近边界距离"),[
        (entry["joint"],entry["outside"],entry["near"],finite(entry["worst_clearance"])) for entry in data["joints"]
    ])
    limits=rows(("左界 x","上界 y","宽","高","缓冲"),[
        (finite(box["left"]),finite(box["top"]),finite(box["width"]),finite(box["height"]),finite(box["margin"]))
    ])
    clips=rows(("原片帧","时间 ms","出框点数","近边点数","关节"),[
        (row["index"]+1,row["at"],row["outside"],row["near"],
         "、".join(item["joint"]+" "+item["edge"] for item in row["points"]))
        for row in data["samples"] if row["points"]
    ])
    desc="<p>"+plain(title)+" · "+str(data["count"])+" 帧。有 "+str(data["outside"])+" 帧出现点位出框。</p>"
    return page(box["label"],desc+limits+"<h2>按关节累计</h2>"+joint+"<h2>需复核源片位置</h2>"+clips)

def weekly_sheet(view):
    schedule=[]
    for day in view["days"]:
        for entry in day["schedule"]:
            schedule.append((day["day"],minute(entry["start"]),minute(entry["end"]),entry["room"],entry["teacher"],
                             entry["title"],entry["steps"],entry["version"]))
    classrooms=[(entry["room"],entry["classes"],entry["minutes"],"、".join(entry["teachers"]))
                for entry in view["rooms"]]
    return page("排练室本周安排", "<p>"+plain(view["start"])+" 至 "+plain(view["end"])+"</p>"+
                rows(("日期","开始","结束","教室","教师","内容","活动数","版次"),schedule)+
                "<h2>教室用量</h2>"+rows(("教室","课次","先后占用分钟","任课教师"),classrooms))

def observation_sheet(clip,view):
    chosen={}
    for row in view["checks"]:
        start,stop=row["range"]
        if row["assessment"]!="范围内" and start not in chosen:
            chosen[start]=row["phase"]
        if len(chosen)>=8:
            break
    if not chosen:
        for row in view["checks"][:5]:
            chosen[row["range"][0]]=row["phase"]
    context="<p>来源 "+plain(view["id"][:12])+" · "+str(len(view["checks"]))+" 项，"+str(view["outside"])+" 项需要复核。</p>"
    context += "<p>画面倾角 "+str(round(clip_orientation(clip),2))+"°；指标按肩线转回身体朝向后计算，原图坐标仍用于帧图。</p>"
    gallery=[]
    extent=image_extent(clip)
    for index,title in chosen.items():
        gallery.append("<figure>"+frame_plot(clip,index,extent)+"<figcaption>"+
                       plain(title+" · 第 "+str(index+1)+" 帧")+"</figcaption></figure>")
    data=[(row["name"],row["phase"],row["label"],finite(row["value"]),finite(row["lower"]),finite(row["upper"]),
           (str(row["range"][0]+1)+"–"+str(row["range"][1])),row["assessment"]) for row in view["checks"]]
    diagram='<div class="frames">'+"".join(gallery)+'</div>'
    content=rows(("名称","阶段","实际指标","读数","下限","上限","帧段","判定"),data)
    return page(view["name"],context+content+"<h2>核对起始帧</h2>"+diagram+
                "<p class=line>观察人 ____________________　复核人 ____________________</p>")


def lesson_cue_cards(view,load_clip):
    cards=[]
    diagram_cache={}
    for position,row in enumerate(view["rows"],1):
        recording=row["recording"]
        gallery=""
        if recording:
            identity=recording["clip"]
            if identity not in diagram_cache:
                clip=load_clip(identity)
                diagram_cache[identity]=clip,image_extent(clip)
            clip,bounds=diagram_cache[identity]
            first,last=recording["start"],recording["stop"]-1
            images=[]
            for index in sorted({first,last,(first+last)//2}):
                image=frame_plot(clip,index,bounds)
                images.append("<figure>"+image+"<figcaption>第 "+str(index+1)+" 帧 · "+
                              str(clip.frames[index].at)+" ms</figcaption></figure>")
            gallery='<div class="frames">'+"".join(images)+"</div>"
        item=("<article><h2>"+str(position)+" · "+plain(row["title"])+"</h2><p>"+
              plain(row["kind"])+" · "+clock(row["from_ms"])+"–"+clock(row["to_ms"])+"</p>"+
              gallery+"<p>"+plain(row["note"])+"</p></article>")
        cards.append(item)
    return page(view["name"]+" · 教师顺序提示卡","<p>"+plain(view["teacher"]+" · "+view["room"])+"</p>"+"".join(cards))
