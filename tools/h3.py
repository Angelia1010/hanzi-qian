#!/usr/bin/env python3
"""调用 MiniMax-H3 生成片段。只用 Python 标准库。

  export MINIMAX_API_KEY=...
  python tools/h3.py C01 C04              # 768P 试片
  python tools/h3.py C01 --takes 3        # 同一片段出 3 条
  python tools/h3.py all --resolution 2K  # 全部出 2K
  python tools/h3.py C01 --dry-run        # 只检查，不花钱

其他剧集加 --ep，如 --ep shenshang-youguai/ep01-dagengren
国际站账号先设置 MINIMAX_BASE_URL=https://api.minimax.io
"""
import argparse, base64, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EP = ROOT / "ep01-qu"
BASE = os.environ.get("MINIMAX_BASE_URL", "https://api.minimax.cn").rstrip("/")


def call(method, path, body=None):
    req = urllib.request.Request(
        BASE + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['MINIMAX_API_KEY']}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"接口报错 {e.code}: {e.read().decode(errors='replace')}")


def image(item_id, frames, role):
    p = EP / frames[item_id]["file"]
    if not p.exists():
        sys.exit(f"缺少图片 {p}，请先生成 {item_id}")
    data = base64.b64encode(p.read_bytes()).decode()
    return {"type": "image_url", "role": role,
            "image_url": {"url": f"data:image/png;base64,{data}"}}


def main():
    global EP
    a = argparse.ArgumentParser()
    a.add_argument("--ep", default="ep01-qu", help="剧集文件夹，相对仓库根目录")
    a.add_argument("clips", nargs="+")
    a.add_argument("--resolution", default="768P", choices=["768P", "2K"])
    a.add_argument("--takes", type=int, default=1)
    a.add_argument("--dry-run", action="store_true")
    a = a.parse_args()
    EP = ROOT / a.ep
    ep = json.loads((EP / "shots.json").read_text(encoding="utf-8"))
    frames = {f["id"]: f for f in ep["frames"]}
    clips = {c["id"]: c for c in ep["clips"]}
    ids = list(clips) if a.clips == ["all"] else a.clips
    if bad := [i for i in ids if i not in clips]:
        sys.exit(f"没有这些片段: {bad}")
    if not a.dry_run and not os.environ.get("MINIMAX_API_KEY"):
        sys.exit("请先设置环境变量 MINIMAX_API_KEY")
    for i in ids:
        c = clips[i]
        content = [{"type": "text", "text": c["prompt"]}, image(c["first_frame"], frames, "first_frame")]
        if c["last_frame"]:
            content.append(image(c["last_frame"], frames, "last_frame"))
        body = {"model": ep["model"], "content": content, "resolution": a.resolution,
                "duration": c["duration"], "ratio": "adaptive", "generate_audio": True}
        if a.dry_run:
            print(i, f"{c['duration']}s", a.resolution, [x.get("role", "text") for x in content], "OK")
            continue
        for take in range(1, a.takes + 1):
            tid = call("POST", "/v2/video_generation", body)["task_id"]
            print(f"{i} 第{take}条 已提交 task_id={tid}", flush=True)
            while True:
                time.sleep(float(os.environ.get("H3_POLL", "10")))
                t = call("GET", f"/v2/query/video_generation/{tid}")["task"]
                if t["status"] in ("succeeded", "failed", "cancelled"):
                    break
            if t["status"] != "succeeded":
                print(f"{i} 第{take}条 {t['status']}: {json.dumps(t, ensure_ascii=False)}")
                continue
            out = EP / "clips" / f"{i}_{a.resolution}_{int(time.time())}_{take}.mp4"
            out.parent.mkdir(exist_ok=True)
            urllib.request.urlretrieve(t["content"]["url"], out)
            print(f"{i} 第{take}条 已保存 {out}")


if __name__ == "__main__":
    main()
