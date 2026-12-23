import array, asyncio, base64, io, math, os, random, subprocess, time, wave
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
W, H, FPS, SR = 720, 1280, 24, 24000
CAST = {"Meera": ((230,80,140), "Kore", "ta-IN-PallaviNeural", "+0Hz"),
        "Arun": ((60,150,230), "Puck", "ta-IN-ValluvarNeural", "+25Hz"),
        "Voice": ((70,70,80), "Charon", "ta-IN-ValluvarNeural", "-35Hz")}
# speaker, Tanglish caption, Tamil script for the voice
LINES = [("Meera", "Ele Arun! Thatha-voda pazhaya phone adikku le.", "ஏலே அருண்! தாத்தாவோட பழைய போன் அடிக்கு லே.", "surprised", ""),
 ("Arun", "Yakka, adhula SIM card-e illa la!", "யக்கா, அதுல சிம் கார்டே இல்ல லா!", "surprised", ""),
 ("Meera", "Hello... yaaru pesuthiya?", "ஹலோ... யாரு பேசுதிய?", "normal", ""),
 ("Voice", "Meera... back door-a mattum thorakkaadha.", "மீரா... பின் கதவ மட்டும் தொறக்காத.", "scared", "thunder"),
 ("Arun", "Yakka... back door already thoranthu thaan kedakku.", "யக்கா... பின் கதவு ஏற்கனவே தொறந்து தான் கெடக்கு.", "scared", "eyes")]
API = "https://generativelanguage.googleapis.com/v1beta/"
KEY = {"x-goog-api-key": os.getenv("GEMINI_API_KEY", "")}

def samples(data):
    return array.array("h", data)

def gemini(text, who):
    models = requests.get(API + "models?pageSize=200", headers=KEY, timeout=60).json()["models"]
    model = sorted([m["name"] for m in models if "tts" in m["name"] and "flash" in m["name"]])[-1]
    body = {"contents": [{"parts": [{"text": "Say in a natural Tirunelveli Tamil accent, with emotion: " + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": CAST[who][1]}}}}}
    for attempt in range(3):
        r = requests.post(f"{API}{model}:generateContent", headers=KEY, json=body, timeout=120)
        if r.status_code != 429 or attempt == 2:
            break
        time.sleep(35)  # free tier: too many requests in one minute
    r.raise_for_status()
    return samples(base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]))

def edge(text, who):
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, CAST[who][2], pitch=CAST[who][3]).save("v.mp3"))
    raw = subprocess.run(["ffmpeg","-v","error","-i","v.mp3","-f","s16le","-ac","1","-ar",str(SR),"-"], capture_output=True, check=True).stdout
    return samples(raw)

def ring():
    return samples(array.array("h", (int(6000*math.sin(2*math.pi*(880 if int(i/SR*20)%2 else 700)*i/SR)) for i in range(SR))).tobytes())

S = 2  # draw at 2x and shrink, so edges are smooth
FEET = 1060
STARS = [(random.Random(k).randrange(W), random.Random(k+99).randrange(360), k) for k in range(70)]

def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)

class Pen:
    """ImageDraw that takes 720x1280 coordinates."""
    def __init__(self, img): self.d = ImageDraw.Draw(img, "RGBA")
    def box(self, b, fill, r=0): self.d.rounded_rectangle([v*S for v in b], r*S, fill=fill)
    def oval(self, b, fill=None, outline=None, width=1): self.d.ellipse([v*S for v in b], fill=fill, outline=outline, width=width*S)
    def poly(self, pts, fill): self.d.polygon([(x*S, y*S) for x, y in pts], fill=fill)
    def arc(self, b, a, z, fill, width): self.d.arc([v*S for v in b], a, z, fill=fill, width=width*S)
    def line(self, pts, fill, width):
        self.d.line([(x*S, y*S) for x, y in pts], fill=fill, width=int(width*S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.oval((x-width/2, y-width/2, x+width/2, y+width/2), fill)

BG_PROMPT = ("2D cartoon background, inside an old Tamil Nadu village house at night, plain blue mud wall, "
             "small window with moonlight, brass lamp on a shelf, red oxide floor in the lower third, "
             "empty room, no people, no door, no text, flat colors, soft lighting")

def ai_background():
    """Free painted background from Cloudflare Workers AI. Returns None if not set up or it fails."""
    account, token = os.getenv("CF_ACCOUNT_ID"), os.getenv("CF_API_TOKEN")
    if not (account and token):
        print("Background: drawn (no Cloudflare keys)")
        return None
    try:
        r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell",
                          headers={"Authorization": f"Bearer {token}"}, json={"prompt": BG_PROMPT, "steps": 6}, timeout=120)
        r.raise_for_status()
        img = Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
        print("Background: Cloudflare AI")
        return ImageOps.fit(img, (W*S, H*S), Image.Resampling.LANCZOS)
    except Exception as e:
        print("Background: drawn, Cloudflare failed:", e)
        return None

def noise(seconds, smooth, volume, shape):
    out, v = [], 0.0
    rnd = random.Random(7)
    for i in range(int(SR*seconds)):
        v += (rnd.uniform(-1, 1) - v) * smooth
        out.append(int(v * volume * shape(i / SR / seconds)))
    return out

def creak():
    out, phase = [], 0.0
    for i in range(int(SR*1.4)):
        x = i / (SR*1.4)
        phase += (90 + 140*x + 25*math.sin(x*40)) / SR
        out.append(int(2600 * (2*(phase % 1) - 1) * math.sin(math.pi*x)))
    return out

def mix(pcm, effect):
    for i in range(min(len(pcm), len(effect))):
        pcm[i] = max(-32768, min(32767, pcm[i] + effect[i]))

def background():
    img = Image.new("RGB", (W*S, H*S))
    p = Pen(img)
    for y in range(0, 900, 6):
        k = y / 900
        p.box((0, y, W, y+6), (int(14+40*k), int(12+22*k), int(44+44*k)))
    p.oval((556, 366, 656, 466), (245, 240, 210))
    p.oval((584, 356, 684, 456), (30, 20, 58))
    p.box((0, 900, W, H), (58, 38, 32))
    for y in range(940, H, 60):
        p.line([(0, y), (W, y)], (44, 28, 24), 3)
    p.box((262, 396, 458, 900), (92, 62, 44), 8)
    return img

def door(p, openness, eyes):
    p.box((280, 414, 440, 900), (4, 3, 8))
    if eyes > 0:
        for x in (312, 338):
            p.oval((x-12, 560, x+12, 576), (255, 50, 40, int(60*eyes)))
            p.oval((x-5, 564, x+5, 572), (255, 90, 60, int(255*eyes)))
    left = 282 + 100 * openness
    p.poly([(left, 414+22*openness), (440, 414), (440, 900), (left, 900-22*openness)], (132, 84, 52))
    for y in (450, 660):
        p.box((left+18, y, 424, y+170), (112, 70, 44), 8)
    p.oval((left+12, 650, left+28, 666), (230, 190, 80))

def phone(p, x, y):
    p.box((x-24, y-44, x+24, y+44), (240, 196, 50), 10)
    p.box((x-16, y-34, x+16, y-8), (60, 90, 70), 4)
    for i in range(9):
        cx, cy = x-12 + 12*(i % 3), y+4 + 12*(i//3)
        p.oval((cx-3, cy-3, cx+3, cy+3), (90, 60, 20))

def person(p, x, name, t, mouth, mood, look, talk, walk, holding):
    girl = name == "Meera"
    colour = CAST[name][0]
    dark = tuple(int(c*0.65) for c in colour)
    skin, hair = (206, 142, 98), (30, 18, 16)
    side = 1 if girl else -1  # towards the middle
    breathe = math.sin(t*2.4 + side) * 3
    hop = abs(math.sin(t*9)) * 14 if walk else (mouth*8 if talk else 0)
    shake = math.sin(t*38) * 2.5 if mood == "scared" else 0
    x += shake
    base = FEET - hop
    p.oval((x-95, FEET-14, x+95, FEET+20), (0, 0, 0, 90))
    for s in (-1, 1):
        step = math.sin(t*9 + (0 if s > 0 else math.pi)) * 30 if walk else 0
        p.line([(x+s*32, base-170), (x+s*36+step, base-12)], (52, 44, 70), 34)
        p.oval((x+s*36+step-28, base-28, x+s*36+step+28, base+4), (25, 18, 20))
    hx = x + look*8 + (math.sin(t*7)*3 if talk else 0)
    hy = base - 430 + breathe
    if girl:
        p.box((hx-95, hy-80, hx+95, hy+110), hair, 80)
        for k in range(6):
            bx, by = hx - 84 - math.sin(t*3 + k*.6)*k*1.5, hy+70 + k*30
            p.oval((bx-20+k, by-20+k, bx+20-k, by+20-k), hair)
    top, bottom = base-342 + breathe, base-150
    p.poly([(x-62, top), (x+62, top), (x+(108 if girl else 72), bottom), (x-(108 if girl else 72), bottom)], colour)
    p.line([(x-58, top+10), (x+58, top+10)], colour, 34)
    p.box((x-18, hy+60, x+18, top+16), skin, 6)
    p.arc((x-30, top-28, x+30, top+22), 0, 180, dark, 9)
    # arms: s is -1 (left) or 1 (right)
    for s in (-1, 1):
        sh = (x+s*66, top+22)
        elbow, hand = (x+s*100, top+100), (x+s*96, top+178)
        if mood == "scared":
            elbow, hand = (x+s*104, top+80), (x+s*48, top+40)
        elif talk and s == side:
            w = math.sin(t*6)
            elbow, hand = (x+s*112, top+80), (x+s*(138+12*w), top+8-26*w-mouth*20)
        if holding and s == side:
            elbow, hand = (x+s*128, top+70), (hx+s*92, hy+22)
        p.line([sh, elbow], dark, 32)
        p.line([elbow, hand], skin, 24)
        p.oval((hand[0]-17, hand[1]-17, hand[0]+17, hand[1]+17), skin)
        if holding and s == side:
            phone(p, hand[0]-s*4, hand[1]-8)
    for s in (-1, 1):
        p.oval((hx+s*80-16, hy-12, hx+s*80+16, hy+28), skin)
        if girl:
            p.oval((hx+s*84-7, hy+24, hx+s*84+7, hy+38), (255, 205, 70))
    p.oval((hx-82, hy-92, hx+82, hy+86), skin)
    if girl:
        p.poly([(hx-86, hy-6), (hx-78, hy-70), (hx-30, hy-102), (hx+30, hy-102), (hx+78, hy-70), (hx+86, hy-6),
                (hx+56, hy-56), (hx, hy-72), (hx-56, hy-56)], hair)
        p.oval((hx-6, hy-42, hx+6, hy-30), (200, 30, 50))
    else:
        p.poly([(hx-86, hy-14), (hx-90, hy-72), (hx-44, hy-112), (hx+6, hy-102), (hx+38, hy-124), (hx+46, hy-98),
                (hx+84, hy-70), (hx+84, hy-16), (hx+58, hy-52), (hx-8, hy-62), (hx-60, hy-48)], hair)
    blink = (t + (0 if girl else 1.3)) % 3.2 < 0.13
    wide = {"scared": 25, "surprised": 23}.get(mood, 19)
    for s in (-1, 1):
        ex, ey = hx + s*34 + look*3, hy-6
        if blink:
            p.arc((ex-17, ey-16, ex+17, ey+4), 20, 160, hair, 5)
        else:
            p.oval((ex-18, ey-wide, ex+18, ey+wide), "white", outline=(70, 40, 30), width=2)
            r = 7 if mood == "scared" else 11
            ix, iy = ex + look*6, ey + 2
            p.oval((ix-r, iy-r, ix+r, iy+r), (45, 24, 14))
            p.oval((ix-r*.1, iy-r*.7, ix+r*.5, iy-r*.1), "white")
        lift = {"scared": (-16, 2), "surprised": (-14, -14)}.get(mood, (0, -3))
        inner, outer = (lift[0], lift[1]) if mood == "scared" else (lift[1], lift[0])
        p.line([(ex-s*17, ey-34+inner), (ex+s*17, ey-34+outer)], hair, 7)
    p.arc((hx-10, hy+2, hx+10, hy+28), 20, 160, (160, 98, 66), 4)
    for s in (-1, 1):
        p.oval((hx+s*52-15, hy+22, hx+s*52+15, hy+40), (230, 90, 90, 70))
    mx, my = hx + look*3, hy+50
    if mouth > 0.08:
        mw, mh = 24 - mouth*5, 4 + mouth*22
        p.oval((mx-mw, my-mh*.55, mx+mw, my+mh), (100, 22, 32))
        p.box((mx-mw*.6, my-mh*.4, mx+mw*.6, my-mh*.4+6), "white", 3)
        if mouth > 0.45:
            p.oval((mx-mw*.6, my+mh*.4, mx+mw*.6, my+mh*.95), (222, 96, 104))
    elif mood == "scared":
        p.line([(mx-22, my+8), (mx-11, my), (mx, my+8), (mx+11, my), (mx+22, my+8)], (110, 30, 35), 5)
    else:
        p.arc((mx-24, my-18, mx+24, my+12), 25, 155, (110, 30, 35), 5)

def caption(img, who, words, shown, age, big, small):
    d = ImageDraw.Draw(img)
    rows = [[]]
    for i, w in enumerate(words):
        if rows[-1] and d.textlength(" ".join([words[j] for j in rows[-1]] + [w]), font=big) > W - 100:
            rows.append([])
        rows[-1].append(i)
    y = 190 - int((1 - ease(age/0.2)) * -30)
    d.text((W/2, y-60), who.upper(), font=small, fill=CAST[who][0] if who != "Voice" else (255, 70, 70), anchor="mm", stroke_width=3, stroke_fill="black")
    space = d.textlength(" ", font=big)
    for k, row in enumerate(rows):
        x = (W - d.textlength(" ".join(words[j] for j in row), font=big)) / 2
        for j in row:
            if j < shown:
                d.text((x, y + k*58), words[j], font=big, fill="yellow" if j == shown-1 else "white", anchor="lm", stroke_width=4, stroke_fill="black")
            x += d.textlength(words[j], font=big) + space

def render(voice, name):
    clips = [(None, "", ring(), "surprised", "")] + [(w, c, voice(t, w), mood, fx) for w, c, t, mood, fx in LINES]
    pickup = next((k for k, clip in enumerate(clips) if clip[0] == "Voice"), 3) - 1  # Meera lifts the phone
    big, small = [ImageFont.truetype("DejaVuSans-Bold.ttf", s) for s in (44, 30)]
    ff = subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-crf","19","-pix_fmt","yuv420p","silent.mp4"], stdin=subprocess.PIPE)
    audio, step, frame = array.array("h"), SR // FPS, 0
    painted = ai_background()
    scene, cam = painted or background(), [360.0, 700.0, 1.0]
    mouth = {"Meera": 0.0, "Arun": 0.0}
    opened, dark = 0.04, False
    for n, (who, cap, pcm, mood_now, fx) in enumerate(clips):
        door_from = opened
        dark = dark or fx != "" and who is not None
        spoken = len(pcm) / step
        pcm.extend([0] * (step - len(pcm) % step + step * 6))
        total = len(pcm) // step
        louds = [sum(map(abs, pcm[i*step:(i+1)*step])) / step for i in range(total)]
        peak = max(sorted(louds)[int(total*0.9)], 1)
        # effects go in after louds, so they do not move the mouths
        if fx == "thunder": mix(pcm, noise(2.0, 0.02, 30000, lambda x: (1-x)**2))  # thunder
        if fx in ("door", "eyes"): mix(pcm, creak())
        audio.extend(pcm)
        for i in range(total):
            t, age, prog = frame / FPS, i / FPS, i / total
            img = scene.copy()
            p = Pen(img)
            for sx, sy, k in ([] if painted else STARS):
                a = int(130 + 120*math.sin(t*2 + k))
                p.oval((sx-2, sy-2, sx+2, sy+2), (255, 255, 255, a))
            if fx in ("door", "eyes"):
                opened = door_from + (0.89 - door_from)*ease(prog*1.6)
            door(p, opened, ease(prog*2 - 0.9) if fx == "eyes" else 0)
            glow = 1 + 0.12*math.sin(t*11) + 0.08*math.sin(t*23)
            for r in (150, 110, 70):
                p.oval((95-r*glow, 560-r*glow, 95+r*glow, 560+r*glow), (255, 170, 60, 16))
            p.oval((83, 540, 107, 574), (255, 190, 60))
            p.box((70, 570, 120, 586), (170, 120, 50), 6)
            for k in range(25):  # floating dust
                dx, dy = (k*137 + t*9) % W, 900 - (k*89 + t*(14 + k % 7)) % 600
                p.oval((dx-2, dy-2, dx+2, dy+2), (255, 235, 190, 70))
            holding = n >= pickup
            if not holding:
                p.box((322, 960, 398, 976), (150, 100, 60), 6)
                for lx in (330, 390):
                    p.line([(lx, 976), (lx, 1040)], (110, 72, 44), 10)
                sh = math.sin(t*70)*6 if who is None else 0
                phone(p, 360+sh, 914)
                if who is None:
                    for k in range(3):
                        g = (t*1.6 + k/3) % 1
                        r = 40 + 80*g
                        p.oval((360-r, 914-r, 360+r, 914+r), outline=(255, 225, 90, int(220*(1-g))), width=4)
            enter = ease((t - 0.1) / 1.3)
            for who2, home in (("Meera", 165), ("Arun", 555)):
                talk = who == who2
                target = min(1.0, louds[i] / peak) if talk else 0
                mouth[who2] += (target - mouth[who2]) * 0.65
                mood = mood_now
                toward = 1 if who2 == "Meera" else -1
                look = toward
                if fx == "thunder" and prog > 0.6: look = 0
                if fx in ("door", "eyes") and prog > 0.45: look = toward  # both turn to the door
                offset = -toward * 330 * (1 - enter)
                person(p, home + offset, who2, t, mouth[who2], mood, look, talk, enter < 1, holding and who2 == "Meera")
            if dark:
                p.box((0, 0, W, H), (10, 0, 40, 70))
            if fx == "thunder" and (age < 0.1 or 0.22 < age < 0.3):  # lightning
                p.box((0, 0, W, H), (215, 225, 255, 160))
            # camera: glide towards whoever matters
            goal = {None: (360, 760, 1.05), "Meera": (275, 700, 1.3), "Arun": (445, 700, 1.3), "Voice": (265, 630, 1.6)}[who]
            if fx in ("door", "eyes") and prog > 0.62: goal = (360, 690, 1.45)
            for k in range(3):
                cam[k] += (goal[k] - cam[k]) * 0.11
            z = cam[2] + 0.04*prog
            cw, ch = W / z, H / z
            jx = math.sin(t*43)*5 if who == "Voice" else 0
            left = min(max(cam[0] - cw/2 + jx, 0), W - cw)
            top = min(max(cam[1] - ch/2, 0), H - ch)
            out = img.resize((W, H), Image.Resampling.BILINEAR, box=(left*S, top*S, (left+cw)*S, (top+ch)*S), reducing_gap=2.0)
            if cap:
                words = cap.split()
                shown = max(1, min(len(words), int((i+1) / spoken * len(words)) + 1))
                caption(out, who, words, shown, age, big, small)
            fade = ease(t / 0.4)
            if fade < 1:
                out = Image.blend(Image.new("RGB", out.size), out, fade)
            ff.stdin.write(out.tobytes())
            frame += 1
    ff.stdin.close()
    ff.wait()
    with wave.open("a.wav", "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes(audio.tobytes())
    subprocess.run(["ffmpeg","-y","-v","error","-i","silent.mp4","-i","a.wav","-c:v","copy","-c:a","aac","-af","loudnorm","-ar","48000","-shortest",name], check=True)

if __name__ == "__main__":
    for voice, name in ((gemini, "story_gemini.mp4"), (edge, "story_edge.mp4")):
        try:
            render(voice, name)
        except Exception as e:
            print(name, "failed:", e)
