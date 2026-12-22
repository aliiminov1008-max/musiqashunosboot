#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Musiqashunos — "Tinglash" rejimi uchun o'zbekcha audio yaratish.

Standart: edge-tts (bepul, kalit kerak emas), ovoz: uz-UZ-MadinaNeural / uz-UZ-SardorNeural.
Muqobil: --provider elevenlabs (ELEVENLABS_API_KEY kerak, pullik).

    python make_audio.py --estimate          # nechta belgi ekanini ko'rsatadi
    python make_audio.py --sample            # Madina va Sardor namunalarini yaratadi
    python make_audio.py --voice madina      # hamma savollarni yaratadi
    python make_audio.py --voice sardor --limit 5

Natija: audio/ papkasi (<id>.mp3, <id>_a.mp3, manifest.json). Tayyor fayllar qayta yaratilmaydi.
DIQQAT: ovozni bir marta tanlang. Keyin ovozni almashtirsangiz, eski fayllarni o'chirib qayta yaratish kerak.
"""
import json, os, sys, time, argparse, asyncio

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "audio")
VOICES = {"madina": "uz-UZ-MadinaNeural", "sardor": "uz-UZ-SardorNeural"}

def synth_edge(text, path, voice, rate):
    import edge_tts
    async def run():
        await edge_tts.Communicate(text, voice, rate=rate).save(path)
    for attempt in range(5):
        try:
            asyncio.run(run())
            if os.path.exists(path) and os.path.getsize(path) > 1000:
                return True
        except Exception as e:
            print("   xato:", str(e)[:150])
        if os.path.exists(path):
            os.remove(path)
        time.sleep(2 * (attempt + 1))
    return False

def synth_eleven(text, path, voice_id, key, model_id):
    import requests
    url = "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=mp3_44100_64" % voice_id
    headers = {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"}
    for with_lang in (True, False):
        body = {"text": text, "model_id": model_id}
        if with_lang: body["language_code"] = "uz"
        for attempt in range(4):
            r = requests.post(url, headers=headers, data=json.dumps(body), timeout=120)
            if r.status_code == 200:
                open(path, "wb").write(r.content); return True
            if r.status_code in (429, 500, 502, 503):
                time.sleep(3 * (attempt + 1)); continue
            if with_lang and r.status_code in (400, 422): break
            print("   Xato %s: %s" % (r.status_code, r.text[:200])); return False
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["edge", "elevenlabs"], default="edge")
    ap.add_argument("--voice", default="madina")
    ap.add_argument("--rate", default="-5%", help="o'qish tezligi, masalan -10% (sekinroq)")
    ap.add_argument("--limit", type=int, default=0, help="faqat dastlabki N ta savol (0 = hammasi)")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--src", default=os.path.join(HERE, "listen_questions_bilet1.json"))
    a = ap.parse_args()

    items = json.load(open(a.src, encoding="utf-8"))["items"]
    todo = [x for x in items if not x.get("skip")]
    if a.limit > 0: todo = todo[:a.limit]
    chars = sum(len(x["q_text"]) + len(x["a_text"]) for x in todo)
    print("Savollar: %d, audio yaratiladi: %d, o'tkaziladi: %d" % (len(items), len(todo), len(items) - len(todo)))
    print("Jami belgilar: %d" % chars)
    if a.estimate: return

    os.makedirs(OUT, exist_ok=True)

    if a.sample:
        it = ([x for x in todo if x["n"] == 6] or todo[:1])[0]
        text = it["q_text"] + " ... " + it["a_text"]
        for name, v in VOICES.items():
            p = os.path.join(OUT, "sample_%s.mp3" % name)
            print("Namuna:", name, "OK" if synth_edge(text, p, v, a.rate) else "XATO")
        return

    if a.provider == "edge":
        voice = VOICES.get(a.voice.lower(), a.voice)
        syn = lambda text, path: synth_edge(text, path, voice, a.rate)
        print("Ovoz:", voice)
    else:
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key: sys.exit("ELEVENLABS_API_KEY o'rnatilmagan")
        vid = os.environ.get("VOICE_ID", "cfWx14ZbaEUT4BjIA5tH"); mid = os.environ.get("MODEL_ID", "eleven_v4")
        syn = lambda text, path: synth_eleven(text, path, vid, key, mid)

    ok_ids = []
    for i, x in enumerate(todo, 1):
        pq = os.path.join(OUT, x["id"] + ".mp3"); pa = os.path.join(OUT, x["id"] + "_a.mp3")
        print("[%d/%d] savol %s" % (i, len(todo), x["n"]))
        good = True
        if not os.path.exists(pq): good = syn(x["q_text"], pq) and good
        if good and not os.path.exists(pa): good = syn(x["a_text"], pa) and good
        if good: ok_ids.append(x["id"])
        time.sleep(0.3)

    mpath = os.path.join(OUT, "manifest.json")
    old = []
    if os.path.exists(mpath):
        try: old = json.load(open(mpath, encoding="utf-8")).get("ids", [])
        except Exception: old = []
    ids = sorted(set(old) | set(ok_ids))
    json.dump({"v": 1, "ids": ids}, open(mpath, "w", encoding="utf-8"))
    print("Tayyor: %d ta savol." % len(ids))
    if len(ok_ids) < len(todo): print("Ogohlantirish: %d ta savol yaratilmadi — qayta ishga tushiring." % (len(todo) - len(ok_ids)))

if __name__ == "__main__":
    main()
