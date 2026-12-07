"""Measure camera framing on the raw skeleton coordinates."""

from stagevocab.catalog.fields import number,schema,text
from stagevocab.movement.inspection import image_extent
from stagevocab.movement.timing import subsample
from stagevocab.motion import JOINTS,phases


def framing_defaults(clip):
    left,top,right,bottom=image_extent(clip)
    pad=max(3,(right-left)/10,(bottom-top)/10)
    return {"label":"课堂拍摄框","left":max(-10000,left-pad),"top":max(-10000,top-pad),
            "width":min(22000,right-left+pad*2),"height":min(22000,bottom-top+pad*2),
            "margin":min(1.5,pad/2),"stride":4}


def enclosure(raw):
    schema(raw,"label left top width height margin stride","拍摄框")
    width=number(raw["width"],1,24000,"取景宽度")
    height=number(raw["height"],1,24000,"取景高度")
    return {"label":text(raw["label"],"拍摄框名称",60),"left":number(raw["left"],-25000,25000,"画面起点 x"),
            "top":number(raw["top"],-25000,25000,"画面起点 y"),"width":width,"height":height,
            "margin":number(raw["margin"],0,min(width,height)/2,"安全边线"),
            "stride":number(raw["stride"],1,50,"每隔帧数",True)}


def zone(point,box):
    x,y=point
    left,top=box["left"],box["top"]
    right,bottom=left+box["width"],top+box["height"]
    limits={"左":x-left,"上":y-top,"右":right-x,"下":bottom-y}
    closest,value=min(limits.items(),key=lambda row:row[1])
    mark="出框" if value<0 else "近边" if value<box["margin"] else "框内"
    return mark,closest,value


def _phase_rows(clip,frames):
    rows=[]
    for step in phases(clip):
        span=frames[step.start:step.stop]
        warnings=[row["index"] for row in span if row["outside"]]
        close=[row["index"] for row in span if row["near"] and not row["outside"]]
        rows.append({"name":step.name,"start":step.start,"stop":step.stop,"frames":len(span),
                     "outside":len(warnings),"near":len(close),"first":next(iter(warnings),None)})
    return rows


def camera_check(clip,raw):
    crop=enclosure(raw)
    frames=[]
    totals={name:{"joint":name,"outside":0,"near":0,"worst_clearance":None} for name in JOINTS}
    for index,frame in enumerate(clip.frames):
        warnings=[]
        for name,point in zip(JOINTS,frame.points):
            decision,edge,clearance=zone(point,crop)
            info=totals[name]
            before=info["worst_clearance"]
            info["worst_clearance"]=clearance if before is None else min(clearance,before)
            if decision!="框内":
                warnings.append({"joint":name,"decision":decision,"edge":edge,"clearance":clearance})
                info["outside" if decision=="出框" else "near"]+=1
        frames.append({"index":index,"at":frame.at,"outside":sum(row["decision"]=="出框" for row in warnings),
                       "near":sum(row["decision"]=="近边" for row in warnings),"points":warnings})
    selected=[row["index"] for row in frames if row["outside"]]
    marked=[row["index"] for row in frames if row["outside"] or row["near"]]
    look=subsample(len(clip.frames),crop["stride"],marked)
    return {"box":crop,"extent":image_extent(clip),"phases":_phase_rows(clip,frames),"joints":list(totals.values()),
            "outside":len(selected),"near":sum(row["near"]>0 for row in frames),
            "samples":[frames[index] for index in look],"count":len(frames)}
