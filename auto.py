"""Write the next episode with free Gemini, then animate it into reel.mp4."""
import array, asyncio, json, os, re, subprocess, sys, time
import requests
import story

HISTORY = "episodes.json"
MOODS, EFFECTS = ("normal", "surprised", "scared"), ("", "thunder", "door", "eyes")
# name: (kind of story, colour tint of the room)
SERIES = {
    "mystery": ("mystery-comedy with clues and a shocking cliffhanger", (255, 255, 255)),
    "comedy": ("laugh-out-loud sister and brother comedy where a prank caller causes funny misunderstandings", (255, 215, 170)),
    "treasure": ("treasure hunt adventure where the caller gives riddles about the grandfather's hidden box", (185, 255, 200)),
}

class Tight(array.array):
    """story.render adds a quarter second of silence after each line. This keeps only a little of it."""
    def extend(self, items):
        super().extend(items[:max(0, len(items) - story.SR // story.FPS * 5)])

def speak(text, who):
    """One Edge voice per character, a little faster, with the silence around each line cut off."""
    import edge_tts
    voice, pitch = story.CAST[who][2], story.CAST[who][3]
    for attempt in range(3):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate="+12%", pitch=pitch).save("v.mp3"))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "v.mp3", "-f", "s16le", "-ac", "1", "-ar", str(story.SR), "-"],
                         capture_output=True, check=True).stdout
    pcm = story.samples(raw)
    loud = [i for i, v in enumerate(pcm) if abs(v) > 300]
    if not loud:
        return Tight("h", pcm)
    # keep a very small margin so words are not clipped
    return Tight("h", pcm[max(0, loud[0] - story.SR // 50):loud[-1] + story.SR // 20])

def writer_model():
    r = requests.get(story.API + "models?pageSize=200", headers=story.KEY, timeout=60)
    r.raise_for_status()
    found = [m["name"] for m in r.json()["models"] if re.fullmatch(r"models/gemini-[\d.]+-flash-lite", m["name"])]
    if not found:
        sys.exit("No Flash-Lite model found for this key")
    return max(found, key=lambda n: float(n.split("-")[1]))

def prompt(series, past):
    before = "\n".join(f"Episode {e['episode']}: {e['title']}. {e['summary']}" for e in past[-8:]) or "None yet."
    return f"""You write a Tamil serial for short reels: a {SERIES[series][0]}. Family friendly, Tirunelveli slang.
Characters: Meera (brave elder sister), Arun (funny younger brother), Voice (caller on their grandfather's old phone, which has no SIM).
Story so far:
{before}

Write episode {len(past)+1}. It continues from the last one. The first line must hook the viewer, something surprising happens in the middle,
and it ends on a twist that makes people want the next part. The phone has just rung. The only set is one room with a back door.
Write natural spoken dialogue that flows from line to line, without dots or long pauses.
Reply with JSON only:
{{"title": "...", "summary": "one or two English sentences of what happened",
"lines": [{{"speaker": "Meera|Arun|Voice", "caption": "Tanglish in English letters, max 10 words",
"tamil": "the same line in Tamil script", "mood": "normal|surprised|scared", "effect": "|thunder|door|eyes"}}]}}
Use 5 or 6 lines, at least one from Voice. Use effects rarely."""

def check(ep):
    lines = ep["lines"]
    assert ep["title"] and ep["summary"] and 4 <= len(lines) <= 7, "wrong shape"
    for l in lines:
        assert l["speaker"] in story.CAST and l["caption"].strip() and l["tamil"].strip(), "bad line"
        l["mood"] = l.get("mood") if l.get("mood") in MOODS else "normal"
        l["effect"] = l.get("effect") if l.get("effect") in EFFECTS else ""
    assert any(l["speaker"] == "Voice" for l in lines), "no Voice line"
    return ep

def write(series, past):
    model = writer_model()
    body = {"contents": [{"parts": [{"text": prompt(series, past)}]}], "generationConfig": {"responseMimeType": "application/json"}}
    for attempt in range(3):
        try:
            r = requests.post(f"{story.API}{model}:generateContent", headers=story.KEY, json=body, timeout=120)
            r.raise_for_status()
            return check(json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"]))
        except Exception as e:
            print("Writing failed:", e)
            time.sleep(30)
    sys.exit("Could not write an episode")

def main():
    saved = json.load(open(HISTORY, encoding="utf-8")) if os.path.exists(HISTORY) else []
    # the story lines take turns: pick the one with the fewest episodes
    series = min(SERIES, key=lambda s: sum(e.get("series", "mystery") == s for e in saved))
    past = [e for e in saved if e.get("series", "mystery") == series]
    ep = write(series, past)
    ep["episode"], ep["series"] = len(past) + 1, series
    story.LINES = [(l["speaker"], l["caption"], l["tamil"], l["mood"], l["effect"]) for l in ep["lines"]]
    # the creak and thunder noises sounded like screeching, so they are off
    story.creak = lambda: []
    story.noise = lambda *a: []
    drawn, tint = story.background, SERIES[series][1]
    story.background = lambda: story.Image.merge("RGB", [c.point(lambda v, k=k: v * k // 255) for c, k in zip(drawn().split(), tint)])
    story.render(speak, "reel.mp4")
    # saved only after the video exists, so a failed run does not skip an episode
    json.dump(saved + [ep], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open("caption.txt", "w", encoding="utf-8").write(f"{ep['title']} | Episode {ep['episode']} 📞\n#tamil #tamilstory #tamilreels")

if __name__ == "__main__":
    main()
