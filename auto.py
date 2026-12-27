"""Free Gemini writes a cartoon skit from today's trends; story.py animates it. No captions on screen."""
import array, asyncio, json, math, os, random, re, subprocess, sys, time, types
import xml.etree.ElementTree as ET
import requests

HISTORY = "episodes.json"
PLACES = ["village street", "tea shop", "paddy field", "temple front", "home"]

def load_story():
    code = open("story.py", encoding="utf-8").read()
    # remove the old phone-room props and the phone pose
    for old, new in (("holding = n >= pickup", "holding = False"), ("if not holding:", "if False:"),
                     ("for r in (150, 110, 70):", "for r in ():"), ("p.oval((83, 540, 107, 574), (255, 190, 60))", "pass"),
                     ("p.box((70, 570, 120, 586), (170, 120, 50), 6)", "pass")):
        assert code.count(old) == 1, "story.py has changed: " + old
        code = code.replace(old, new)
    module = types.ModuleType("story")
    exec(compile(code, "story.py", "exec"), module.__dict__)
    return module

story = load_story()

class Tight(array.array):
    def extend(self, items):  # keep only a short pause after each line
        super().extend(items[:max(0, len(items) - story.SR // story.FPS * 5)])

def speak(text, who):
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, story.CAST[who][2], rate="+12%", pitch=story.CAST[who][3]).save("v.mp3"))
    pcm = story.samples(subprocess.run(["ffmpeg", "-v", "error", "-i", "v.mp3", "-f", "s16le", "-ac", "1", "-ar", str(story.SR), "-"],
                                       capture_output=True, check=True).stdout)
    loud = [i for i, v in enumerate(pcm) if abs(v) > 300]
    return Tight("h", pcm[max(0, loud[0] - story.SR // 50):loud[-1] + story.SR // 20] if loud else pcm)

def trends():
    try:
        r = requests.get("https://trends.google.com/trending/rss?geo=IN", timeout=30)
        r.raise_for_status()
        return [x.findtext("title") for x in ET.fromstring(r.content).iter("item")][:20]
    except Exception as e:
        print("Trends not available:", e)
        return []

def write(used):
    r = requests.get(story.API + "models?pageSize=200", headers=story.KEY, timeout=60)
    r.raise_for_status()
    found = [m["name"] for m in r.json()["models"] if re.fullmatch(r"models/gemini-[\d.]+-flash-lite", m["name"])]
    if not found:
        sys.exit("No Flash-Lite model found for this key")
    model = max(found, key=lambda n: float(n.split("-")[1]))
    prompt = f"""Write a very funny 25 second cartoon skit in spoken Tirunelveli Tamil for Meera (elder sister) and Arun (younger brother).
Searches trending in India today: {", ".join(trends()) or "none available"}.
Take one light, harmless theme from them (technology, food, weather, sport, festival, daily life) or a relatable town-life trend.
Never mention real people, politics, crime, death, religion disputes or unverified news.
Strong first line, quick back and forth, surprise punchline. Do not repeat these titles: {", ".join(used[-40:]) or "none"}.
JSON only: {{"title": "short English title", "place": one of {json.dumps(PLACES)},
"lines": [{{"who": "Meera or Arun", "tamil": "line in Tamil script, under 12 words", "mood": "normal, surprised or scared"}}]}}. 6 to 8 lines."""
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    for attempt in range(3):
        try:
            r = requests.post(f"{story.API}{model}:generateContent", headers=story.KEY, json=body, timeout=120)
            r.raise_for_status()
            s = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            assert s["title"] and 4 <= len(s["lines"]) <= 9
            assert all(x["who"] in ("Meera", "Arun") and x["tamil"].strip() for x in s["lines"])
            return s
        except Exception as e:
            print("Writing failed:", e)
            time.sleep(30)
    sys.exit("Could not write a skit")

def scenery(place):
    img = story.Image.new("RGB", (story.W * story.S, story.H * story.S), (135, 196, 235))
    p = story.Pen(img)
    ground = {"paddy field": (90, 150, 60), "home": (140, 50, 40)}.get(place, (170, 130, 90))
    p.box((0, 900, story.W, story.H), ground)
    if place == "home":
        p.box((0, 0, story.W, 900), (235, 200, 140))
        p.box((90, 360, 260, 540), (90, 60, 40), 8); p.box((104, 374, 246, 526), (150, 210, 240))
        p.box((470, 640, 660, 900), (110, 75, 50), 10)
    elif place == "paddy field":
        for x in range(10, story.W, 36):
            for y in range(840, 900, 20):
                p.line([(x, y), (x - 8, y - 34)], (60, 130, 40), 5); p.line([(x, y), (x + 8, y - 30)], (110, 170, 50), 5)
        p.line([(620, 860), (610, 480)], (110, 80, 50), 26)
        for a, b in ((-110, -10), (-70, -80), (60, -90), (100, -20)):
            p.line([(610, 480), (610 + a, 480 + b)], (40, 120, 50), 24)
    elif place == "temple front":
        for i in range(6):
            w, y = 250 - i * 30, 790 - i * 90
            p.box((360 - w, y, 360 + w, y + 90), (200, 110, 60) if i % 2 else (225, 160, 80), 6)
        p.box((310, 790, 410, 900), (70, 35, 25), 40)
    else:
        for x, colour in ((0, (230, 150, 90)), (250, (120, 170, 150)), (500, (220, 190, 110))):
            p.box((x, 520, x + 220, 900), colour)
            p.poly([(x - 10, 520), (x + 110, 430), (x + 230, 520)], (150, 60, 45))
            p.box((x + 75, 740, x + 145, 900), (80, 50, 35), 6)
        if place == "tea shop":
            p.box((150, 470, 570, 540), (200, 40, 40), 10)
            for x in range(170, 560, 60):
                p.oval((x, 560, x + 30, 600), (240, 220, 170))
    return img

frame = [0]

def moving(p, openness, eyes):
    """Drawn every frame, behind the characters."""
    t = frame[0] / story.FPS
    frame[0] += 1
    if place == "home":
        for k in range(4):  # ceiling fan
            a = t * 9 + k * math.pi / 2
            p.line([(360, 300), (360 + 130 * math.cos(a), 300 + 28 * math.sin(a))], (90, 90, 100), 14)
        return
    for k in range(3):  # clouds and birds
        x = (t * (18 + 9 * k) + k * 300) % 900 - 90
        for dx, dy, r in ((0, 0, 38), (40, -16, 46), (85, 0, 36)):
            p.oval((x + dx - r, 180 + k * 75 + dy - r, x + dx + r, 180 + k * 75 + dy + r), (255, 255, 255, 210))
        bx, by, wing = (900 - t * 90 - k * 130) % 900 - 90, 370 + k * 30, 12 * math.sin(t * 12 + k)
        p.line([(bx - 20, by - wing), (bx, by), (bx + 20, by - wing)], (40, 40, 50), 4)
    if place in ("village street", "tea shop"):  # passing auto
        x = (t * 190) % 1300 - 250
        p.box((x, 790, x + 150, 872), (250, 200, 30), 30); p.box((x + 20, 800, x + 100, 838), (60, 80, 90), 10)
        for wx in (x + 35, x + 122):
            p.oval((wx - 18, 852, wx + 18, 888), (25, 25, 25))

saved = json.load(open(HISTORY, encoding="utf-8")) if os.path.exists(HISTORY) else []
skit = write([e["title"] for e in saved])
place = skit["place"] if skit.get("place") in PLACES else random.choice(PLACES)
print(skit["title"], place, *[x["who"] + ": " + x["tamil"] for x in skit["lines"]], sep="\n")
story.LINES = [(x["who"], "", x["tamil"], x["mood"] if x.get("mood") in ("normal", "surprised", "scared") else "normal", "")
               for x in skit["lines"]]
story.BG_PROMPT = f"2D cartoon background, {place} in a Tamil Nadu town, daytime, empty, no people, no text, flat bright colors, ground in the lower third"
story.background = lambda: scenery(place)
story.door, story.phone, story.ring = moving, lambda *a: None, lambda: story.samples(bytes(story.SR))
story.render(speak, "reel.mp4")
json.dump(saved + [{"title": skit["title"]}], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
open("caption.txt", "w", encoding="utf-8").write(skit["title"] + " 😂\n#tamil #tamilcomedy #tamilreels")
