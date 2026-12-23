import asyncio, json, os, subprocess, sys, time

VOICE = "ta-IN-PallaviNeural"

def run(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout

def stamp(s):
    return f"0:{int(s//60):02d}:{s%60:05.2f}"

async def speak(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="+8%").save(path)

def make():
    topics = json.load(open("topics.json", encoding="utf-8"))
    i = int(os.getenv("GITHUB_RUN_NUMBER", "1")) - 1
    if i >= len(topics):
        sys.exit("No new topics left. Add more to topics.json")
    t, clock, events = topics[i], 0.0, []
    for n, line in enumerate(t["lines"]):
        asyncio.run(speak(line, f"v{n}.mp3"))
        d = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"v{n}.mp3"))
        events.append(f"Dialogue: 0,{stamp(clock)},{stamp(clock+d)},Body,,0,0,0,,{{\\fad(150,150)\\fscx60\\fscy60\\t(0,220,\\fscx108\\fscy108)\\t(220,360,\\fscx100\\fscy100)}}{line}")
        clock += d
    events.append(f"Dialogue: 0,{stamp(0)},{stamp(clock)},Head,,0,0,0,,{t['title']}")
    ms = int(clock * 1000)
    for k in range(18):
        x, y = (k * 397) % 1080, 500 + (k * 613) % 1500
        events.append(f"Dialogue: 0,{stamp(0)},{stamp(clock)},Dot,,0,0,0,,{{\\move({x},{y},{x},{y-450})\\p1}}m 0 0 l 14 0 14 14 0 14")
    events.append(f"Dialogue: 1,{stamp(0)},{stamp(clock)},Dot,,0,0,0,,{{\\pos(0,1900)\\1a&H00&\\1c&H00E5FF&\\fscx0\\t(0,{ms},\\fscx100)\\p1}}m 0 0 l 1080 0 1080 20 0 20")
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, Bold, BorderStyle, Outline, Alignment, MarginL, MarginR, MarginV
Style: Head,Noto Sans Tamil,90,&H0000E5FF,&H00000000,1,1,4,8,80,80,260
Style: Body,Noto Sans Tamil,72,&H00FFFFFF,&H00000000,1,1,4,5,100,100,0
Style: Dot,Noto Sans Tamil,20,&HA0FFFFFF,&H00000000,0,1,0,7,0,0,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open("text.ass", "w", encoding="utf-8").write(head + "\n".join(events) + "\n")
    n = len(t["lines"])
    inputs = [x for k in range(n) for x in ("-i", f"v{k}.mp3")]
    joined = "".join(f"[{k+1}:a]" for k in range(n))
    beat = "mod(floor(t*3),4)"
    tone = f"0.05*sin(2*PI*t*(262+68*eq({beat},1)+130*eq({beat},2)+68*eq({beat},3)))*exp(-5*mod(t,1/3))"
    run("ffmpeg", "-y", "-f", "lavfi", "-i", f"gradients=s=1080x1920:c0=0x14003c:c1=0x005f73:speed=0.08:r=30:d={clock:.2f}",
        *inputs, "-f", "lavfi", "-i", f"aevalsrc='{tone}':s=48000:d={clock:.2f}", "-filter_complex", f"[0:v]ass=text.ass,format=yuv420p[v];{joined}concat=n={n}:v=0:a=1,aresample=48000[s];[s][{n+1}:a]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", "-shortest", "reel.mp4")
    open("caption.txt", "w", encoding="utf-8").write(f"{t['title']} 🤔\n#tamil #techfacts #tamilreels")

def post():
    import requests
    api = "https://graph.facebook.com/v25.0"
    token, uid = os.environ["IG_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    def call(method, path, **p):
        r = requests.request(method, f"{api}/{path}", params=p, headers={"Authorization": f"Bearer {token}"}, timeout=60)
        if not r.ok:
            sys.exit(r.text)
        return r.json()
    c = call("POST", f"{uid}/media", media_type="REELS", video_url=os.environ["VIDEO_URL"],
             caption=open("caption.txt", encoding="utf-8").read(), is_ai_generated="true")["id"]
    for _ in range(60):
        s = call("GET", c, fields="status_code")["status_code"]
        if s == "FINISHED":
            call("POST", f"{uid}/media_publish", creation_id=c)
            return
        if s == "ERROR":
            break
        time.sleep(10)
    sys.exit("Instagram could not process the video")

post() if sys.argv[1:] == ["post"] else make()
