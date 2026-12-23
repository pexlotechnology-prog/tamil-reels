import asyncio, json, os, subprocess, sys, time

VOICE = "ta-IN-PallaviNeural"

def run(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout

def stamp(s):
    return f"0:{int(s//60):02d}:{s%60:05.2f}"

async def speak(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE).save(path)

def make():
    topics = json.load(open("topics.json", encoding="utf-8"))
    i = int(os.getenv("GITHUB_RUN_NUMBER", "1")) - 1
    if i >= len(topics):
        sys.exit("No new topics left. Add more to topics.json")
    t, clock, events = topics[i], 0.0, []
    for n, line in enumerate(t["lines"]):
        asyncio.run(speak(line, f"v{n}.mp3"))
        d = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"v{n}.mp3"))
        events.append(f"Dialogue: 0,{stamp(clock)},{stamp(clock+d)},Body,,0,0,0,,{{\\fad(300,200)\\move(540,1100,540,1000,0,500)}}{line}")
        clock += d
    events.append(f"Dialogue: 0,{stamp(0)},{stamp(clock)},Head,,0,0,0,,{t['title']}")
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, Bold, BorderStyle, Outline, Alignment, MarginL, MarginR, MarginV
Style: Head,Noto Sans Tamil,90,&H0000E5FF,&H00000000,1,1,4,8,80,80,260
Style: Body,Noto Sans Tamil,72,&H00FFFFFF,&H00000000,1,1,4,5,100,100,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open("text.ass", "w", encoding="utf-8").write(head + "\n".join(events) + "\n")
    n = len(t["lines"])
    inputs = [x for k in range(n) for x in ("-i", f"v{k}.mp3")]
    joined = "".join(f"[{k+1}:a]" for k in range(n))
    run("ffmpeg", "-y", "-f", "lavfi", "-i", f"gradients=s=1080x1920:c0=0x14003c:c1=0x005f73:speed=0.02:r=30:d={clock:.2f}",
        *inputs, "-filter_complex", f"[0:v]ass=text.ass,format=yuv420p[v];{joined}concat=n={n}:v=0:a=1[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", "-shortest", "reel.mp4")
    open("caption.txt", "w", encoding="utf-8").write(f"{t['title']} 🤔\n#tamil #techfacts #tamilreels")

def post():
    import requests
    api = "https://graph.instagram.com/v25.0"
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
