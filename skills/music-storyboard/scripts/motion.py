"""Advisory Chinese motion review. Never infer physical timing from text alone."""
import re

ORDER = re.compile(r"紧接着|接着|随后|然后|继而|随即|(?<!不)再(?!现|见|也不)|最后(?:向|转|落|将|把|抬|停|跳)|才(?:起身|放|开|收|落)|后(?:重新|缓缓|立刻)")
PARALLEL = re.compile(r"同时|一边.+一边|伴随|跟着|与此同步|一面.+一面")
FLOW = re.compile(r"持续|渐渐|逐渐|匀速|缓缓|慢慢|一直|继续|始终|保持|微微|轻摆|摇曳|飘动|漂移|渐变")
BODY = re.compile(r"转身|跳起|跃起|落地|奔跑|蹲下|站起|起身|挥手|放下|回头|接住|抛出|抬手|退后|转圈|"
                  r"抬起眼|挪动|伸手|伸出|收回|起跳|小跳|落进|站稳|转一圈|屈膝|下蹲|举起|弯腰|转头|"
                  r"低头|抬头|坐下|走出|跨步|翻身|放到|松开|捡起|跑向|转过身|停住|举手|转向|转回|打开伞")
DETAIL = re.compile(r"眨(?:一下)?眼|闭眼|睁眼|微启|收窄|靠近|分开|微拢|轻拢|轻合|张开|开合|抬眉|展宽|放低|抬眼|低垂|轻颤")
FINGERS = re.compile(r"捏起|捏住|捻起|捻动|指尖|食指|拇指|小指|手指|十指|弹指|比心|打响指|解开绳结")
ROUND = re.compile(r"圆手|无指|没有手指|不分指|圆形小手|球形手")


def classify(text, start, end, actor="", avoid=()):
    duration = end-start
    flow = bool(FLOW.search(text))
    parallel = bool(PARALLEL.search(text))
    order = ORDER.findall(text)
    verbs = BODY.findall(text)
    small = DETAIL.findall(text)
    # Explicit order is stronger evidence than a comma or an adverb.
    sequential = bool(order) or (not parallel and len(verbs)>=2)
    kind = ("first_frame" if duration==0 else "sequence" if sequential else "parallel" if parallel
            else "sustained" if flow else "single")
    issues = []
    if duration>0:
        if sequential and (len(order)>=2 and duration<1500 or
                           len(verbs)>=3 and duration<1800 or
                           len(verbs)>=2 and duration<850 or
                           order and len(small)>=2 and duration<550):
            issues.append(("sequence","短区间出现多个先后动作，保留主要结果，把准备姿势移到开场或前一段"))
        elif parallel and len(verbs)>=3 and duration<1100:
            issues.append(("parallel","多个肢体动作同时争夺注意力，核对主动作与背景运动"))
        elif not parallel and duration<550 and len(small)>=3:
            issues.append(("sequence","短区间包含多次细微变化，优先保留可辨认的嘴形或表情"))
    if ROUND.search(actor):
        conflict = FINGERS.search(text)
        if conflict:
            issues.append(("anatomy",f"圆手设定与「{conflict[0]}」可能冲突，考虑托、按、推或用双手夹住"))
    for term in avoid:
        if term in text:
            issues.append(("constraint",f"动作包含计划指定应避开的「{term}」，请复查角色能力"))
    return dict(start_ms=start,end_ms=end,duration_ms=duration,kind=kind,text=text,
                parallel=parallel,sustained=flow,order=order,actions=verbs+small,
                issues=[dict(code=code,message=message) for code,message in issues])


def review(plan, shots):
    avoid = plan.get("avoid_actions",[])
    if not isinstance(avoid,list) or not all(isinstance(t,str) and t.strip() for t in avoid):
        raise ValueError("avoid_actions 需要非空短语组成的数组")
    rows = []
    for i,(raw,shot) in enumerate(zip(plan["shots"],shots),1):
        actor = plan["lock"]+raw["scene"]
        last = shot["start"]
        def add(field,text,at,appearance=None):
            row = classify(text,last,at,appearance or actor,avoid)
            rows.append(dict(row,shot=i,field=field,role=shot["role"]))
        add("scene",raw["scene"],last)
        for n,event in enumerate(shot["events"],1):
            add(f"event-{n}",event["action"],event["ms"],raw["events"][n-1].get("actor_look"))
            last = event["ms"]
        add("ending",shot["ending"],shot["end"])
    return rows
