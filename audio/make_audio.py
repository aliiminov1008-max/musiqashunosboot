#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Musiqashunos — "Tinglash" rejimi uchun o'zbekcha audio yaratish (ElevenLabs).

Ishlatish:
    pip install requests
    export ELEVENLABS_API_KEY="sizning_kalitingiz"     # Windows: set ELEVENLABS_API_KEY=...
    python make_audio.py --estimate                    # faqat belgilar sonini ko'rsatadi, pul sarflamaydi
    python make_audio.py                               # audio yaratadi

Natija: audio/ papkasi (har savol uchun <id>.mp3 va <id>_a.mp3 + manifest.json).
Shu audio/ papkani GitHub'dagi index.html turgan joyga yuklang.

Skript to'xtab qolsa — qayta ishga tushiring: tayyor fayllar o'tkazib yuboriladi.
"""
import json, os, sys, time, argparse
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE_ID = os.environ.get("VOICE_ID", "cfWx14ZbaEUT4BjIA5tH")   # Mirjalol Professional Voice
MODEL_ID = os.environ.get("MODEL_ID", "eleven_v4")
OUT = os.path.join(HERE, "audio")

def synth(text, path, key):
    url = "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=mp3_44100_64" % VOICE_ID
    headers = {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"}
    for with_lang in (True, False):
        body = {"text": text, "model_id": MODEL_ID}
        if with_lang: body["language_code"] = "uz"
        for attempt in range(4):
            r = requests.post(url, headers=headers, data=json.dumps(body), timeout=120)
            if r.status_code == 200:
                with open(path, "wb") as f: f.write(r.content)
                return True
            if r.status_code in (429, 500, 502, 503):
                time.sleep(3 * (attempt + 1)); continue
            if with_lang and r.status_code in (400, 422):   # model language_code'ni qabul qilmasa
                break
            print("   Xato %s: %s" % (r.status_code, r.text[:200])); return False
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--src", default=os.path.join(HERE, "listen_questions_bilet1.json"))
    a = ap.parse_args()
    items = json.load(open(a.src, encoding="utf-8"))["items"]
    todo = [x for x in items if not x.get("skip")]
    chars = sum(len(x["q_text"]) + len(x["a_text"]) for x in todo)
    print("Savollar: %d, audio yaratiladi: %d, o'tkaziladi: %d" % (len(items), len(todo), len(items) - len(todo)))
    print("Jami belgilar: %d (taxminan shuncha kredit)" % chars)
    if a.estimate: return
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key: sys.exit("ELEVENLABS_API_KEY o'rnatilmagan")
    os.makedirs(OUT, exist_ok=True)
    ok_ids = []
    for i, x in enumerate(todo, 1):
        pq = os.path.join(OUT, x["id"] + ".mp3"); pa = os.path.join(OUT, x["id"] + "_a.mp3")
        print("[%d/%d] savol %s" % (i, len(todo), x["n"]))
        good = True
        if not os.path.exists(pq): good = synth(x["q_text"], pq, key) and good
        if good and not os.path.exists(pa): good = synth(x["a_text"], pa, key) and good
        if good: ok_ids.append(x["id"])
    # manifest: oldingi tayyor fayllar bilan birlashtiriladi
    mpath = os.path.join(OUT, "manifest.json")
    old = []
    if os.path.exists(mpath):
        try: old = json.load(open(mpath, encoding="utf-8")).get("ids", [])
        except Exception: old = []
    ids = sorted(set(old) | set(ok_ids))
    json.dump({"v": 1, "ids": ids}, open(mpath, "w", encoding="utf-8"))
    print("Tayyor: %d ta savol. audio/ papkani GitHub'ga yuklang." % len(ids))

if __name__ == "__main__":
    main()
