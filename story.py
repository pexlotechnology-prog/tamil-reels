import array, asyncio, base64, math, os, random, subprocess, wave
import requests
from PIL import Image, ImageDraw, ImageFont
W, H, FPS, SR = 720, 1280, 24, 24000
CAST = {"Meera": ((230,80,140), "Kore", "ta-IN-PallaviNeural", "+0Hz"),
        "Arun": ((60,150,230), "Puck", "ta-IN-ValluvarNeural", "+25Hz"),
        "Voice": ((70,70,80), "Charon", "ta-IN-ValluvarNeural", "-35Hz")}
# speaker, Tanglish caption, Tamil script for the voice
LINES = [("Meera", "Ele Arun! Thatha-voda pazhaya phone adikku le.", "ஏலே அருண்! தாத்தாவோட பழைய போன் அடிக்கு லே."),
 ("Arun", "Yakka, adhula SIM card-e illa la!", "யக்கா, அதுல சிம் கார்டே இல்ல லா!"),
 ("Meera", "Hello... yaaru pesuthiya?", "ஹலோ... யாரு பேசுதிய?"),
 ("Voice", "Meera... back door-a mattum thorakkaadha.", "மீரா... பின் கதவ மட்டும் தொறக்காத."),
 ("Arun", "Yakka... back door already thoranthu thaan kedakku.", "யக்கா... பின் கதவு ஏற்கனவே தொறந்து தான் கெடக்கு.")]
API = "https://generativelanguage.googleapis.com/v1beta/"
KEY = {"x-goog-api-key": os.getenv("GEMINI_API_KEY", "")}

def samples(data):
    return array.array("h", data)

def gemini(text, who):
    models = requests.get(API + "models?pageSize=200", headers=KEY, timeout=60).json()["models"]
    model = sorted([m["name"] for m in models if "tts" in m["name"] and "flash" in m["name"]])[-1]
    body = {"contents": [{"parts": [{"text": "Say in a natural Tirunelveli Tamil accent, with emotion: " + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": CAST[who][1]}}}}}
    r = requests.post(f"{API}{model}:generateContent", headers=KEY, json=body, timeout=120)
    r.raise_for_status()
    return samples(base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]))

def edge(text, who):
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, CAST[who][2], pitch=CAST[who][3]).save("v.mp3"))
    raw = subprocess.run(["ffmpeg","-v","error","-i","v.mp3","-f","s16le","-ac","1","-ar",str(SR),"-"], capture_output=True, check=True).stdout
    return samples(raw)

def ring():
    return samples(array.array("h", (int(6000*math.sin(2*math.pi*(880 if int(i/SR*20)%2 else 700)*i/SR)) for i in range(SR))).tobytes())

def person(d, x, y, colour, mouth, blink, scared):
    d.rounded_rectangle((x-90, y+80, x+90, y+330), 60, fill=colour)
    d.ellipse((x-105, y-130, x+105, y+100), fill=(35,20,15))
    d.ellipse((x-90, y-100, x+90, y+100), fill=(198,134,90))
    for e in (x-35, x+35):
        if blink:
            d.line((e-18, y-15, e+18, y-15), fill="black", width=5)
        else:
            r = 22 if scared else 16
            d.ellipse((e-r, y-15-r, e+r, y-15+r), fill="white")
            d.ellipse((e-8, y-23, e+8, y-7), fill="black")
    d.ellipse((x-25, y+35, x+25, y+42+mouth), fill=(90,20,30))

def render(voice, name):
    clips = [(None, "", ring())] + [(w, c, voice(t, w)) for w, c, t in LINES]
    audio = array.array("h")
    big, small = [ImageFont.truetype("DejaVuSans-Bold.ttf", s) for s in (42, 30)]
    ff = subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-pix_fmt","yuv420p","silent.mp4"], stdin=subprocess.PIPE)
    frame, step = 0, SR // FPS
    stars = [(random.randrange(W), random.randrange(700)) for _ in range(60)]
    for n, (who, cap, pcm) in enumerate(clips):
        pcm.extend([0] * (step - len(pcm) % step + step * 6))
        audio.extend(pcm)
        for i in range(len(pcm) // step):
            part = pcm[i*step:(i+1)*step]
            loud = sum(map(abs, part)) / step
            img = Image.new("RGB", (W, H), (18, 14, 48))
            d = ImageDraw.Draw(img)
            for sx, sy in stars:
                d.point((sx, (sy + frame) % 700), fill="white")
            d.rectangle((0, 900, W, H), fill=(52, 34, 28))
            gap = 90 if n >= 5 else 8
            d.rectangle((285, 420, 435, 900), fill=(5, 5, 8))
            d.rectangle((285 + gap, 420, 435, 900), fill=(110, 70, 40))
            walk = max(0, 30 - frame) * 12
            for who2, x in (("Meera", 160 - walk), ("Arun", 560 + walk)):
                talk = who == who2
                y = 700 - (int(abs(math.sin(frame / 3)) * 14) if talk else 0)
                person(d, x, y, CAST[who2][0], min(45, int(loud / 90)) if talk else 0, (frame + x) % 80 < 4, n >= 4)
            if who is None:
                sh = 8 if frame % 4 < 2 else -8
                d.rounded_rectangle((325+sh, 760, 395+sh, 890), 14, fill=(240, 200, 40))
            if cap:
                words, rows = cap.split(), [""]
                for w in words[:max(1, int((i + 1) / (len(pcm) / step - 6) * len(words)) + 1)]:
                    if d.textlength(rows[-1] + " " + w, font=big) > W - 80:
                        rows.append("")
                    rows[-1] = (rows[-1] + " " + w).strip()
                d.text((W/2, 170), who.upper(), font=small, fill=CAST[who][0] if who != "Voice" else (255,70,70), anchor="mm")
                for k, row in enumerate(rows):
                    d.text((W/2, 230 + k*55), row, font=big, fill="yellow", anchor="mm", stroke_width=3, stroke_fill="black")
            z = 1 + min(i, 40) * 0.002
            dx = random.randint(-10, 10) if who == "Voice" else 0
            cw, ch = W / z, H / z
            img = img.crop((int((W-cw)/2)+dx, int((H-ch)/2), int((W+cw)/2)+dx, int((H+ch)/2))).resize((W, H))
            ff.stdin.write(img.tobytes())
            frame += 1
    ff.stdin.close()
    ff.wait()
    with wave.open("a.wav", "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes(audio.tobytes())
    subprocess.run(["ffmpeg","-y","-v","error","-i","silent.mp4","-i","a.wav","-c:v","copy","-c:a","aac","-af","loudnorm","-ar","48000","-shortest",name], check=True)

for voice, name in ((gemini, "story_gemini.mp4"), (edge, "story_edge.mp4")):
    try:
        render(voice, name)
    except Exception as e:
        print(name, "failed:", e)
