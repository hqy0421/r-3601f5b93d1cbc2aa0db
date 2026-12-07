"""Shared validation for StageVocab's teaching administration records."""

from datetime import date
import re


def schema(raw, fields, title):
    expected = set(fields.split())
    if not isinstance(raw, dict) or expected != set(raw):
        raise ValueError(title + "字段不全或存在未知值。")
    return raw


def text(raw, label, maxlen, optional=False):
    if not isinstance(raw,str) or len(raw)>maxlen or any(ord(char)<32 for char in raw):
        raise ValueError(label+"只能填写一行，最多 "+str(maxlen)+" 字。")
    value=raw.strip()
    if not value and not optional:
        raise ValueError("请填写"+label+"。")
    return value


def code(raw,label):
    if not isinstance(raw,str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}",raw):
        raise ValueError(label+"使用小写字母开头，最多 32 个字母、数字或短横线。")
    return raw


def sha(raw):
    if not isinstance(raw,str) or not re.fullmatch(r"[a-f0-9]{64}",raw):
        raise ValueError("需要完整的源片标识。")
    return raw


def number(raw,lo,hi,label,integer=False):
    if type(raw) not in (int,float) or not lo<=raw<=hi:
        raise ValueError(f"{label}须在 {lo} 至 {hi} 之间。")
    if integer and type(raw) is not int:
        raise ValueError(label+"需为整数。")
    return raw


def sequence(raw,limit,label):
    if not isinstance(raw,list) or len(raw)>limit:
        raise ValueError(label+"最多 "+str(limit)+" 项。")
    return raw


def local_day(raw):
    if not isinstance(raw,str) or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}",raw):
        raise ValueError("课次日期需采用 YYYY-MM-DD。")
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError("课次日期无效。") from exc


def minutes(raw):
    return number(raw,0,1440,"课堂本地分钟",True)


def unique(rows,what):
    result={}
    for row in rows:
        key=row["id"]
        if key in result:
            raise ValueError(what+"内编号 "+str(key)+" 重复。")
        result[key]=row
    return list(result.values())
