"""Teaching-side HTTP operations. Source ranking and exercise IDs stay read-only here."""

from dataclasses import dataclass

from stagevocab.catalog.collections import Collections
from stagevocab.catalog.fields import number,schema,sha
from stagevocab.matching.observation import normalize,report_checks,suggested_checks
from stagevocab.movement.export import coordinates_csv
from stagevocab.movement.framing import camera_check,framing_defaults
from stagevocab.movement.inspection import diagnostics,inspect_frame
from stagevocab.movement.timing import configured
from stagevocab.practice_room.outline import default_outline,prepare_outline
from stagevocab.teaching.lessons import LessonPlans
from stagevocab.teaching.printouts import capture_sheet,framing_sheet,lesson_calendar,lesson_cue_cards,lesson_sheet,observation_sheet,weekly_sheet
from stagevocab.teaching.weekly import agenda_csv,week_view


@dataclass(frozen=True)
class Document:
    mime:str
    data:str


def parameter(query,name,default=None):
    values=query.get(name,[default])
    if len(values)!=1:
        raise ValueError("查询参数不能重复。")
    return values[0]


class TeachingDesk:
    def __init__(self,library):
        self.library=library
        self.catalog=Collections(library)
        self.plans=LessonPlans(library)

    def words(self):
        from stagevocab.motion import METRICS,PHASES
        from stagevocab.practice_room.outline import ACTIVITIES
        return {"capture":configured(),"rubric":suggested_checks(),"outline":default_outline(),
                "metrics":METRICS,"phases":PHASES,"activities":ACTIVITIES}

    def media(self,method,clip_id,action,data):
        identity=sha(clip_id)
        if action=="labels":
            if method=="GET":
                return {"labels":self.catalog.labels(identity)}
            return {"labels":self.catalog.edit(identity,data)}
        if action=="remark":
            if method=="GET":
                return {"notes":self.catalog.notes(identity)}
            return self.catalog.create_note(identity,data)
        if action=="remark-review" and method=="POST":
            return self.catalog.review_note(identity,data)
        clip=self.library.get(identity)
        if action=="framing":
            return framing_defaults(clip) if method=="GET" else camera_check(clip,data)
        if action=="framing-print" and method=="POST":
            return Document("text/html",framing_sheet(camera_check(clip,data),self.catalog.labels(identity)))
        if action=="timeline":
            if method=="GET":
                return diagnostics(clip,configured())
            return diagnostics(clip,data)
        if action=="frame" and method=="POST":
            schema(data,"index","帧检查")
            return inspect_frame(clip,number(data["index"],0,len(clip.frames)-1,"帧序号",True))
        if action=="coordinates" and method=="POST":
            schema(data,"start stop joint","坐标导出")
            return Document("text/csv",coordinates_csv(clip,data["start"],data["stop"],data["joint"]))
        if action in ("observe","observe-print") and method=="POST":
            result=report_checks(clip,data)
            if action=="observe":
                return result
            return Document("text/html",observation_sheet(clip,result))
        if action=="capture.html" and method in ("GET","POST"):
            report=diagnostics(clip,data if method=="POST" else configured())
            return Document("text/html", capture_sheet(clip,report,self.catalog.labels(identity),self.catalog.notes(identity)))
        raise KeyError("找不到源片工具。")

    def lesson(self,method,path,query,data):
        if len(path)==1:
            if method=="GET":
                return {"rows":self.plans.list(parameter(query,"q",""))}
            return self.plans.save(data)
        if len(path)==2 and path[1]=="preview" and method=="POST":
            return prepare_outline(self.library,data)
        if method=="POST" and len(path)==2 and path[1] in ("print","cue-cards"):
            view=prepare_outline(self.library,data)
            report=lesson_sheet(view) if path[1]=="print" else lesson_cue_cards(view,self.library.get)
            return Document("text/html",report)
        if method=="GET" and len(path)==2:
            return self.plans.get(path[1])
        if method=="GET" and len(path)==3:
            row=self.plans.get(path[1])
            if path[-1]=="schedule.html":
                return Document("text/html",lesson_sheet(row["outline"]))
            if path[-1]=="cue-cards.html":
                return Document("text/html",lesson_cue_cards(row["outline"],self.library.get))
            if path[-1]=="calendar.ics":
                return Document("text/calendar",lesson_calendar(path[1],row["outline"]))
        raise KeyError("找不到课堂流程。")

    def routes(self,method,path,query,data):
        parts=path.strip("/").split("/")[2:]
        if not parts:
            raise KeyError("找不到教室工作台接口。")
        category=parts[0]
        if category=="defaults" and method=="GET":
            return self.words()
        if category=="clips" and len(parts)==1 and method=="GET":
            selection={key:parameter(query,key) for key in query}
            if "limit" in selection:
                value=selection["limit"]
                if not isinstance(value,str) or not value.isascii() or not value.isdecimal() or len(value)>3:
                    raise ValueError("源片查询数量无效。")
                selection["limit"]=int(value)
            return {"rows":self.catalog.clips(selection)}
        if category=="clips" and len(parts)==3:
            return self.media(method,*parts[1:],data)
        if category in ("week","week.html","week.csv") and len(parts)==1 and method=="GET":
            result=week_view(self.plans,parameter(query,"date"),parameter(query,"room",""))
            if category=="week.html":
                return Document("text/html",weekly_sheet(result))
            if category=="week.csv":
                return Document("text/csv",agenda_csv(result))
            return result
        if category=="lessons":
            return self.lesson(method,parts,query,data)
        if category=="rubrics":
            if len(parts)==1:
                return {"rows":self.plans.rubrics()} if method=="GET" else self.plans.save_rubric(data,normalize)
            if len(parts)==2 and method=="GET":
                return self.plans.saved_rubric(parts[1])
        raise KeyError("找不到教室工作台接口。")
