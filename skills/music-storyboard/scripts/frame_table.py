"""Convert prompt delivery schedules to frame ranges without touching any media."""
import argparse
import csv
from fractions import Fraction
from pathlib import Path
import re


def millis(stamp):
    match = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})",stamp)
    if not match:
        raise ValueError(f"时间格式错误 {stamp}")
    h,m,s,ms = map(int,match.groups())
    return ((h*60+m)*60+s)*1000+ms


def read_schedule(path):
    result = []
    end = 0
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        trim = {"时间线起点","时间线终点","生成毫秒","从头保留毫秒","去掉尾部毫秒"} <= fields
        if "文件" not in fields or not (trim or {"原曲起点","原曲终点","时长毫秒"} <= fields):
            raise ValueError("需要分段时间表或裁尾时间表")
        for i,row in enumerate(reader,1):
            name = row["文件"]
            if not name or not re.fullmatch(r"视频提示词(?:-\d+)?\.txt",name):
                raise ValueError(f"第 {i} 段提示词文件名无效")
            a = millis(row["时间线起点" if trim else "原曲起点"])
            b = millis(row["时间线终点" if trim else "原曲终点"])
            keep = int(row["从头保留毫秒" if trim else "时长毫秒"])
            generated = int(row["生成毫秒"]) if trim else None
            if a!=end or b<=a or b-a!=keep:
                raise ValueError(f"第 {i} 段时间不连续或时长不符")
            if trim and (generated<keep or generated-keep!=int(row["去掉尾部毫秒"])):
                raise ValueError(f"第 {i} 段裁尾数值不符")
            result.append((name,a,b,generated))
            end = b
    if not result:
        raise ValueError("时间表为空")
    return result


def frames(ms, fps):
    return (2*ms*fps.numerator+1000*fps.denominator)//(2000*fps.denominator)


def convert(schedule, rate):
    fps = Fraction(rate)
    if not 1<=fps<=240:
        raise ValueError("请检查帧率，支持 1–240 fps")
    separate = 0
    rows = []
    for name,a,b,generated in schedule:
        start,stop = frames(a,fps),frames(b,fps)
        count = stop-start
        if count<=0:
            raise ValueError(f"{name} 不足一帧，无法保留")
        estimate = frames(generated if generated is not None else b-a,fps)
        separate += frames(b-a,fps)
        error = (stop*1000/fps)-b
        rows.append([str(fps),name,start,stop,count,estimate,max(0,estimate-count),
                     max(0,count-estimate),round(float(error),4),separate-stop])
    return rows


def export(schedule_file, out, rates):
    schedule = read_schedule(schedule_file)
    groups = [convert(schedule,rate) for rate in dict.fromkeys(map(Fraction,rates))]
    if not groups:
        raise ValueError("需要至少一种帧率")
    with out.open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["帧率","文件","起始帧含","终止帧不含","从头保留帧数","按时长估算素材帧数",
                         "预计裁尾帧数","预计缺帧数","累计终点偏差毫秒","逐条取整相对累计多出帧数"])
        for rows in groups:
            writer.writerows(rows)
    return groups


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("schedule",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--fps",action="append",help="repeatable, e.g. 24 or 30000/1001")
    args = p.parse_args()
    try:
        for rows in export(args.schedule,args.out,args.fps or [24,25,30]):
            print(rows[0][0],"fps / 总帧",rows[-1][3],"逐条取整差",rows[-1][-1],
                  "末尾偏差毫秒",rows[-1][-2],"需核对素材帧数的片段",sum(r[7]>0 for r in rows))
    except (ValueError,TypeError,ZeroDivisionError,OSError,csv.Error) as exc:
        raise SystemExit(f"逐帧核对失败 / {exc}")
