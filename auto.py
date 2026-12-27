"""Free Gemini picks a new topic each run, then reel.py animates it into reel.mp4."""
import json, os, re, subprocess, sys, time
import requests

API = "https://generativelanguage.googleapis.com/v1beta/"
KEY = {"x-goog-api-key": os.getenv("GEMINI_API_KEY", "")}
HISTORY = "episodes.json"
KINDS = ["how a machine or vehicle part works (mechanic)", "a surprising science fact", "a useful phone or internet safety tip",
         "a strange true event from history", "a space fact", "an everyday money saving tip", "how an everyday electronic device works"]

def write(kind, used):
    r = requests.get(API + "models?pageSize=200", headers=KEY, timeout=60)
    r.raise_for_status()
    found = [m["name"] for m in r.json()["models"] if re.fullmatch(r"models/gemini-[\d.]+-flash-lite", m["name"])]
    if not found:
        sys.exit("No Flash-Lite model found for this key")
    model = max(found, key=lambda n: float(n.split("-")[1]))
    prompt = f"""Write a 25 second Tamil reel about {kind}. Only well established, accurate facts.
Do not repeat these topics: {", ".join(used[-60:]) or "none"}.
Spoken Tirunelveli Tamil in Tamil script, keeping common technical words in English. Line 1 is a curious hook question,
the last line is a memorable finish. 5 lines, each under 12 words, no emojis.
Reply with JSON only: {{"title": "short English title", "lines": ["...", "..."]}}"""
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    for attempt in range(3):
        try:
            r = requests.post(f"{API}{model}:generateContent", headers=KEY, json=body, timeout=120)
            r.raise_for_status()
            t = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            assert t["title"] and 3 <= len(t["lines"]) <= 7
            return t
        except Exception as e:
            print("Writing failed:", e)
            time.sleep(30)
    sys.exit("Could not write a reel")

def change(code, old, new):
    assert code.count(old) == 1, "reel.py has changed: " + old
    return code.replace(old, new)

saved = json.load(open(HISTORY, encoding="utf-8")) if os.path.exists(HISTORY) else []
kind = KINDS[sum("kind" in e for e in saved) % len(KINDS)]
topic = write(kind, [e["title"] for e in saved])
print(topic["title"], *topic["lines"], sep="\n")
if os.getenv("GITHUB_ACTIONS"):  # Tamil font for the captions
    subprocess.run("sudo apt-get install -y fonts-noto-core", shell=True, check=True)
json.dump([topic], open("topics.json", "w", encoding="utf-8"), ensure_ascii=False)
code = open("reel.py", encoding="utf-8").read()
# cut the silence around each spoken line, and switch off the beeping background notes
code = change(code, '.save(path)', '.save("raw.mp3")\n    run("ffmpeg", "-y", "-i", "raw.mp3", "-af", '
              '"silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.12", path)')
code = change(code, '0.05*sin', '0*sin')
os.environ["GITHUB_RUN_NUMBER"] = "1"
sys.argv = ["reel.py"]
exec(compile(code, "reel.py", "exec"), {"__name__": "__main__"})
json.dump(saved + [{"kind": kind, "title": topic["title"]}], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
