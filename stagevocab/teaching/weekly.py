"""Produce a weekly allocation board from saved classroom outlines."""

import csv
from datetime import timedelta
from io import StringIO

from stagevocab.catalog.fields import local_day,text


def week_view(plans,date,room):
    base=local_day(date)
    start=base-timedelta(days=base.weekday())
    periods=[(start+timedelta(days=number)).isoformat() for number in range(7)]
    filter_room=text(room,"筛选教室",60,True).casefold()
    items=plans.list()
    groups=[]
    index={}
    for when in periods:
        found=[record for record in items if record["date"]==when and (not filter_room or record["room"].casefold()==filter_room)]
        found.sort(key=lambda entry:(entry["start"],entry["room"],entry["id"]))
        groups.append({"day":when,"rooms":len({item["room"].casefold() for item in found}),
                       "minutes":sum(item["end"]-item["start"] for item in found),"schedule":found})
        for record in found:
            room_key=record["room"].casefold()
            if room_key not in index:
                index[room_key]={"room":record["room"],"classes":0,"minutes":0,"teachers":set()}
            bucket=index[room_key]
            bucket["classes"]+=1
            bucket["minutes"]+=record["end"]-record["start"]
            bucket["teachers"].add(record["teacher"])
    details=sorted((dict(value,teachers=sorted(value["teachers"])) for value in index.values()),
                   key=lambda row:(-row["classes"],row["room"]))
    return {"start":periods[0],"end":periods[-1],"days":groups,"rooms":details,
            "choices":sorted({entry["room"] for entry in items if entry["date"] in periods}),
            "classes":sum(len(group["schedule"]) for group in groups),
            "minutes":sum(group["minutes"] for group in groups)}


def agenda_csv(view):
    def safe_cell(value):
        clean = value.lstrip()
        return "'" + value if clean.startswith(("=", "+", "-", "@")) else value

    def clock(minutes):
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    target = StringIO(newline="")
    writer = csv.writer(target)
    writer.writerow(("日期", "教室", "教师", "主题", "开始", "结束", "占用分钟"))
    for day in view["days"]:
        for item in day["schedule"]:
            writer.writerow((day["day"], safe_cell(item["room"]), safe_cell(item["teacher"]),
                             safe_cell(item["title"]), clock(item["start"]), clock(item["end"]),
                             item["end"] - item["start"]))
    return "\ufeff" + target.getvalue()
