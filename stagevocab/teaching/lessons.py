"""Local schedule of teacher-led outlines with explicit version checks."""

import json

from stagevocab.catalog.collections import timestamp
from stagevocab.catalog.fields import code, number, schema, text
from stagevocab.practice_room.outline import duplicate_slot,prepare_outline

DRAFTS="""
CREATE TABLE IF NOT EXISTS teaching_outline (
 key TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL,
 label TEXT NOT NULL, date TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movement_rubrics (
 key TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL, updated TEXT NOT NULL
);
"""


class StaleOutline(ValueError):
    pass


class LessonPlans:
    def __init__(self,library):
        self.library=library
        with self.library.write() as db:
            db.executescript(DRAFTS)

    def list(self,term=""):
        term=text(term,"课堂筛选",60,True).casefold()
        with self.library.write() as db:
            found=db.execute("SELECT key,version,label,date,updated,body FROM teaching_outline ORDER BY date, key").fetchall()
        rows=[]
        for item in found:
            detail=json.loads(item["body"])
            captions=(item["label"],detail["teacher"],detail["room"],item["key"])
            if term and not any(term in f.casefold() for f in captions):
                continue
            rows.append({"id":item["key"],"version":item["version"],"title":item["label"],"date":item["date"],
                         "teacher":detail["teacher"],"room":detail["room"],"start":detail["start"],"end":detail["end"],
                         "updated":item["updated"],"steps":len(detail["items"])})
        return rows

    def get(self,identity):
        with self.library.write() as db:
            item=db.execute("SELECT version,body,updated FROM teaching_outline WHERE key=?",(code(identity,"课程编号"),)).fetchone()
        if not item:
            raise KeyError("课堂流程没有保存。")
        data=json.loads(item["body"])
        return {"id":identity,"version":item["version"],"updated":item["updated"],"data":data,
                "outline":prepare_outline(self.library,data)}

    def save(self,raw):
        schema(raw,"id version data","课堂流程提交")
        identity=code(raw["id"],"课堂编号")
        expected=number(raw["version"],0,2**31-1,"课堂编辑版本",True)
        view=prepare_outline(self.library,raw["data"])
        data={key:view[key] for key in ("name","room","teacher","date","start","end")}
        data["items"]=[{key:row[key] for key in ("id","title","kind","clip","phase","repeats","minutes","note")}
                       for row in view["rows"]]
        timed=timestamp()
        with self.library.write() as db:
            db.execute("BEGIN IMMEDIATE")
            active=db.execute("SELECT version FROM teaching_outline WHERE key=?",(identity,)).fetchone()
            if (active["version"] if active else 0)!=expected:
                raise StaleOutline("这份课堂安排已变更，请先重新读取。")
            found=db.execute("SELECT key,body FROM teaching_outline WHERE date=? AND key!=?",(view["date"],identity)).fetchall()
            for row in found:
                collision=duplicate_slot(view,json.loads(row["body"]))
                if collision:
                    raise StaleOutline("与 "+row["key"]+" 的教师或教室时间重叠。")
            db.execute(
                "INSERT INTO teaching_outline VALUES (?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET "
                "version=excluded.version,body=excluded.body,label=excluded.label,date=excluded.date,updated=excluded.updated",
                (identity,expected+1,json.dumps(data,ensure_ascii=False),view["name"],view["date"],timed),
            )
        return {"id":identity,"version":expected+1,"updated":timed,"data":data,"outline":view}

    def saved_rubric(self,key):
        identity=code(key,"观察卡编号")
        with self.library.write() as db:
            found=db.execute("SELECT version,body,updated FROM movement_rubrics WHERE key=?",(identity,)).fetchone()
        if not found:
            raise KeyError("没有这张观察卡。")
        return {"id":identity,"version":found["version"],"data":json.loads(found["body"]),"updated":found["updated"]}

    def rubrics(self):
        with self.library.write() as db:
            rows=db.execute("SELECT key,version,body FROM movement_rubrics ORDER BY key").fetchall()
        return [{"id":row["key"],"version":row["version"],"name":json.loads(row["body"])["name"]} for row in rows]

    def save_rubric(self,raw,validate):
        schema(raw,"id version data","观察卡提交")
        identity=code(raw["id"],"观察卡编号")
        revision=number(raw["version"],0,2**31-1,"观察卡编辑版本",True)
        saved=validate(raw["data"])
        updated=timestamp()
        with self.library.write() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT version FROM movement_rubrics WHERE key=?",(identity,)).fetchone()
            if (row["version"] if row else 0)!=revision:
                raise StaleOutline("观察卡已经变更，请重新读取后再修改。")
            db.execute(
                "INSERT INTO movement_rubrics VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET "
                "version=excluded.version,body=excluded.body,updated=excluded.updated",
                (identity,revision+1,json.dumps(saved,ensure_ascii=False),updated),
            )
        return {"id":identity,"version":revision+1,"data":saved,"updated":updated}
