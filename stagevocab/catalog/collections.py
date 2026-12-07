"""Teacher's clip labels and frame-level session notes."""

from datetime import datetime, timezone
import json

from stagevocab.catalog.fields import code,number,schema,sequence,sha,text

SCHEMA="""
CREATE TABLE IF NOT EXISTS artwork (
 clip_id TEXT NOT NULL PRIMARY KEY REFERENCES clips(id), value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observation_notes (
 clip_id TEXT NOT NULL REFERENCES clips(id), sequence INTEGER NOT NULL,
 body TEXT NOT NULL, PRIMARY KEY (clip_id,sequence)
);
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def settings(raw):
    schema(raw,"title room camera tags remarks","源片标签")
    tags=[code(item,"搜索标签") for item in sequence(raw["tags"],8,"标签")]
    if len(tags)!=len(set(tags)):
        raise ValueError("源片标签不能重复。")
    return {"title":text(raw["title"],"课堂片名",68),"room":text(raw["room"],"录制区域",57,True),
            "camera":text(raw["camera"],"拍摄方式描述",52,True),"tags":tags,
            "remarks":text(raw["remarks"],"补充说明",130,True)}


def _note(raw,clip):
    schema(raw,"frame category author text","逐帧观察备注")
    category=raw["category"]
    if category not in ("机位","姿态","录制","课堂"):
        raise ValueError("请选择备注类别。")
    frame=number(raw["frame"],0,len(clip.frames)-1,"手动选帧",True)
    return {"frame":frame,"at":clip.frames[frame].at,"category":category,"author":text(raw["author"],"记录人",48),
            "text":text(raw["text"],"观察说明",160),"created":timestamp(),"reviewed":None}


class Collections:
    def __init__(self,library):
        self.library=library
        with library.write() as db:
            db.executescript(SCHEMA)

    def labels(self,clip_id):
        with self.library.write() as db:
            row=db.execute("SELECT value FROM artwork WHERE clip_id=?",(clip_id,)).fetchone()
        return json.loads(row["value"]) if row is not None else None

    def edit(self,clip_id,raw):
        identity=sha(clip_id)
        self.library.get(identity)
        stored={**settings(raw),"updated":timestamp()}
        with self.library.write() as db:
            db.execute("INSERT INTO artwork VALUES (?,?) ON CONFLICT(clip_id) DO UPDATE SET value=excluded.value",
                       (identity,json.dumps(stored,ensure_ascii=False)))
        return stored

    def clips(self,raw):
        keys={"q","tag","limit"}
        if set(raw)-keys:
            raise ValueError("未知的课堂源片筛选条件。")
        word=text(raw.get("q",""),"筛选文字",72,True).casefold()
        tag=raw.get("tag","")
        if tag:
            code(tag,"筛选标签")
        limit=raw.get("limit",60)
        number(limit,1,150,"显示数量",True)
        with self.library.write() as db:
            rows=db.execute("""
            SELECT c.id,c.payload,a.value,
                   (SELECT COUNT(1) FROM observation_notes WHERE clip_id=c.id) AS marks
            FROM clips c LEFT JOIN artwork a ON a.clip_id=c.id
            ORDER BY a.value IS NULL,c.rowid DESC
            """)
            results=[]
            for row in rows:
                caption=json.loads(row["value"]) if row["value"] else None
                if tag and (not caption or tag not in caption["tags"]):
                    continue
                source=caption or {"title":"未命名源片","room":"","camera":"","tags":[],"remarks":""}
                preserved=(source["title"],source["room"],source["camera"],source["remarks"],row["id"],*source["tags"])
                if word and not any(word in part.casefold() for part in preserved):
                    continue
                motion=json.loads(row["payload"])["frames"]
                results.append({"id":row["id"],"labels":caption,"duration":motion[-1]["at"]-motion[0]["at"],
                                "frames":len(motion),"observations":row["marks"]})
                if len(results)==limit:
                    break
            return results

    def create_note(self,clip_id,raw):
        clip=self.library.get(sha(clip_id))
        data=_note(raw,clip)
        with self.library.write() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT COALESCE(MAX(sequence),0),COUNT(*) FROM observation_notes WHERE clip_id=?",(clip_id,)).fetchone()
            if row[1]>=90:
                raise ValueError("每个源片最多保存 90 条观察。")
            index=row[0]+1
            db.execute("INSERT INTO observation_notes VALUES (?,?,?)",(clip_id,index,json.dumps(data,ensure_ascii=False)))
        return {"id":index,**data}

    def review_note(self,clip_id,raw):
        schema(raw,"id by","备注复核")
        identity=sha(clip_id)
        index=number(raw["id"],1,2**31-1,"备注编号",True)
        name=text(raw["by"],"复核人",48)
        with self.library.write() as db:
            db.execute("BEGIN IMMEDIATE")
            found=db.execute("SELECT body FROM observation_notes WHERE clip_id=? AND sequence=?",(identity,index)).fetchone()
            if found is None:
                raise KeyError("找不到这条源片备注。")
            data=json.loads(found["body"])
            if data["reviewed"] is None:
                data["reviewed"]={"by":name,"at":timestamp()}
                db.execute("UPDATE observation_notes SET body=? WHERE clip_id=? AND sequence=?",
                           (json.dumps(data,ensure_ascii=False),identity,index))
        return {"id":index,**data}

    def notes(self,clip_id):
        self.library.get(sha(clip_id))
        with self.library.write() as db:
            records=db.execute("SELECT sequence,body FROM observation_notes WHERE clip_id=? ORDER BY sequence",(clip_id,)).fetchall()
        return [{"id":row["sequence"],**json.loads(row["body"])} for row in records]
