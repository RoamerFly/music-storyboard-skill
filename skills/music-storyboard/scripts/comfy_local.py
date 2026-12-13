"""Local, resumable batch for already-staged H3 API graphs. No remote endpoint."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid

import mix_video
import event_index
from score import source_digest

ALLOWED = set(("SaveVideo CreateVideo LoadImage LoadAudio RepeatImageBatch VAELoader VAEDecode "
               "KSamplerSelect BasicScheduler SamplerCustomAdvanced BasicGuider UNETLoader CLIPLoader "
               "RandomNoise MiniMaxLowVRAMAttention MiniMaxChunkFeedForward MiniMaxH3ReferenceToVideo "
               "MiniMaxH3AddGuide ImageScale ImageScaleBy EmptyImage").split())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError("本机队列不接受重定向")


def request(port,endpoint,data=None):
    if not 1<=port<=65535:
        raise ValueError("端口无效")
    url = f"http://127.0.0.1:{port}/{endpoint}"
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req = urllib.request.Request(url,None if data is None else json.dumps(data).encode(),
                                 {"Content-Type":"application/json"})
    with op.open(req,timeout=15) as response:
        return json.load(response)


def checked(graph):
    if not isinstance(graph,dict) or not graph:
        raise ValueError("需要 ComfyUI API 格式的节点字典")
    sinks = []
    for key,node in graph.items():
        name = node["class_type"]
        if name not in ALLOWED:
            raise ValueError(f"仅支持本地 H3 工作流，未支持节点 {name}")
        if name in ("LoadImage","LoadAudio"):
            x = node["inputs"]["image" if name=="LoadImage" else "audio"]
            if not isinstance(x,str) or ".." in x or ":" in x or x.startswith(("/","\\")):
                raise ValueError("仅使用已放入本机 input 的素材相对路径")
        if name=="SaveVideo":
            sinks.append(key)
    if len(sinks)!=1:
        raise ValueError("每镜需要且仅需一个 SaveVideo")
    return sinks[0]


def save(path,state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf8")
    tmp.replace(path)


def assess(path,minimum,min_motion=0):
    if not path.is_file():
        return "missing"
    try:
        info = mix_video.video_info(path,1)
        subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),"-f","null","-"],
                       check=True)
    except (ValueError,subprocess.CalledProcessError):
        return "decode_failed"
    if info["duration_ms"]<minimum:
        return "too_short"
    if min_motion:
        motion,_,_ = mix_video.profile(path,info["stream"])
        if len(motion)<=2 or (motion[-1]-motion[1])/(len(motion)-2)<min_motion:
            return "low_motion"
    return "ok"


def inspect(record,sink,root,minimum,min_motion=0):
    if record["status"]["status_str"]!="success":
        return "engine_failed",None
    files = record.get("outputs",{}).get(sink,{}).get("images",[])
    if len(files)!=1 or files[0].get("type")!="output":
        return "missing",None
    item = files[0]
    path = (root/item.get("subfolder","")/item["filename"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("工作流输出超出指定目录")
    return assess(path,minimum,min_motion),str(path)


def run(args):
    if not args.root.is_dir() or args.min_ms<1 or args.timeout<=0 or not 0<=args.min_motion<=1:
        raise ValueError("检查本机 output 目录、最短时长与超时")
    jobs = []
    for source in args.graphs:
        graph = json.loads(source.read_text(encoding="utf-8-sig"))
        jobs.append((graph,checked(graph),source_digest(source)))
    args.work.mkdir(parents=True,exist_ok=True)
    config = dict(port=args.port,root=str(args.root.resolve()),min_ms=args.min_ms,
                  graphs=[j[2] for j in jobs],retry=args.retry,min_motion=args.min_motion)
    path = args.work/"queue.json"
    if path.exists():
        state = json.loads(path.read_text(encoding="utf8"))
        if state["config"]!=config:
            raise ValueError("工作流、任务顺序或运行参数已改变，请新建工作目录")
    else:
        state = dict(config=config,shots=[dict(attempts=[]) for _ in jobs])
        with path.open("x",encoding="utf8") as f:
            json.dump(state,f)
    deadline = time.monotonic()+args.timeout
    for number,(graph,sink,_) in enumerate(jobs,1):
        attempts = state["shots"][number-1]["attempts"]
        while True:
            if time.monotonic()>=deadline:
                raise TimeoutError("保留队列，原命令可续查")
            if attempts and attempts[-1]["status"]=="ok":
                if source_digest(Path(attempts[-1]["file"]))!=attempts[-1]["sha256"]:
                    raise ValueError("历史成片已改变")
                break
            if not attempts or (attempts[-1]["status"] in ("missing","decode_failed","too_short","low_motion")
                                and len(attempts)<=args.retry):
                # Persist the submission intent before network I/O. Never repeat an unknown POST.
                token = uuid.uuid4().hex
                graph[sink]["inputs"]["filename_prefix"] = "MusicStoryboard/"+token
                if attempts:
                    for node in graph.values():
                        if node["class_type"]=="RandomNoise":
                            node["inputs"]["noise_seed"] = int(token[:12],16)
                job = dict(token=token,status="submitting")
                # Two workers resuming the same directory must never submit twice.
                (args.work/f"{number}-{len(attempts)}.claim").touch(exist_ok=False)
                attempts.append(job)
                save(path,state)
                result = request(args.port,"prompt",dict(prompt=graph,client_id=token))
                job.update(prompt_id=str(uuid.UUID(result["prompt_id"])),status="pending")
                save(path,state)
            job = attempts[-1]
            if job["status"]=="submitting":
                raise ValueError("上次提交结果未知，先核对本机队列和历史，禁止重复提交")
            if job["status"]!="pending":
                break
            pid = str(uuid.UUID(job["prompt_id"]))
            entry = request(args.port,"history/"+pid).get(pid)
            if not entry:
                time.sleep(2)
                continue
            job["status"],job["file"] = inspect(entry,sink,args.root,args.min_ms,args.min_motion)
            if job["status"]=="ok":
                job["sha256"] = source_digest(Path(job["file"]))
            save(path,state)
        print(number,attempts[-1]["status"],attempts[-1].get("file"))
    if any(s["attempts"][-1]["status"]!="ok" for s in state["shots"]):
        raise ValueError("部分镜头失败，检查 queue.json 和 ComfyUI 日志")
    if args.index_fps and "index" not in state:
        videos = [Path(s["attempts"][-1]["file"]) for s in state["shots"]]
        state["index"] = str(event_index.build(videos,args.work/"frames",args.index_fps))
        save(path,state)
    return path


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("graphs",nargs="+",type=Path)
    p.add_argument("--root",required=True,type=Path,help="ComfyUI output folder")
    p.add_argument("--work",required=True,type=Path)
    p.add_argument("--port",type=int,default=8188)
    p.add_argument("--min-ms",type=int,default=500)
    p.add_argument("--min-motion",type=float,default=0,help="optional normalized motion floor for active scenes")
    p.add_argument("--index-fps",type=int,choices=range(1,121),metavar="FPS",help="index successful outputs")
    p.add_argument("--timeout",type=int,default=3600)
    p.add_argument("--retry",type=int,choices=[0,1,2],default=0)
    print(run(p.parse_args()))
