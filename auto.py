"""Write the next episode with free Gemini, then animate it into reel.mp4."""
import json, os, re, sys, time
import requests
import story

HISTORY = "episodes.json"
MOODS, EFFECTS = ("normal", "surprised", "scared"), ("", "thunder", "door", "eyes")

def writer_model():
    r = requests.get(story.API + "models?pageSize=200", headers=story.KEY, timeout=60)
    r.raise_for_status()
    found = [m["name"] for m in r.json()["models"] if re.fullmatch(r"models/gemini-[\d.]+-flash-lite", m["name"])]
    if not found:
        sys.exit("No Flash-Lite model found for this key")
    return max(found, key=lambda n: float(n.split("-")[1]))

def prompt(past):
    before = "\n".join(f"Episode {e['episode']}: {e['title']}. {e['summary']}" for e in past[-8:]) or "None yet."
    return f"""You write a Tamil mystery-comedy serial for short reels, family friendly, Tirunelveli slang.
Characters: Meera (brave elder sister), Arun (funny younger brother), Voice (mysterious caller on their grandfather's old phone, which has no SIM).
Story so far:
{before}

Write episode {len(past)+1}. It continues from the last one, adds a new clue and ends on a cliffhanger. The phone has just rung.
The only set is one room with a back door.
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

def write(past):
    model = writer_model()
    body = {"contents": [{"parts": [{"text": prompt(past)}]}], "generationConfig": {"responseMimeType": "application/json"}}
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
    past = json.load(open(HISTORY, encoding="utf-8")) if os.path.exists(HISTORY) else []
    ep = write(past)
    ep["episode"] = len(past) + 1
    story.LINES = [(l["speaker"], l["caption"], l["tamil"], l["mood"], l["effect"]) for l in ep["lines"]]
    try:
        story.render(story.gemini, "reel.mp4")
    except Exception as e:
        print("Gemini voice failed, using Edge voices:", e)
        story.render(story.edge, "reel.mp4")
    # saved only after the video exists, so a failed run does not skip an episode
    json.dump(past + [ep], open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open("caption.txt", "w", encoding="utf-8").write(f"{ep['title']} | Episode {ep['episode']} 📞\n#tamil #tamilstory #tamilreels")

if __name__ == "__main__":
    main()
