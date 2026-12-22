#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Musiqashunos — "Tinglash" rejimi uchun o'zbekcha audio yaratish (bepul, edge-tts).

    python make_audio.py --estimate
    python make_audio.py --sample
    python make_audio.py --start 1 --limit 500          # 1-500-savollar
    python make_audio.py --start 501 --limit 500        # keyingi 500 tasi

Tayyor fayllar qayta yaratilmaydi, ish to'xtab qolsa qayta ishga tushirish mumkin.
Ovozni bir marta tanlang (madina) va oxirigacha o'zgartirmang.
"""
import asyncio, json, os, shutil, sys, time, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "audio")
VOICES = {"madina": "uz-UZ-MadinaNeural", "sardor": "uz-UZ-SardorNeural"}

async def compress(path, kbps):
    tmp = path + ".tmp.mp3"
    p = await asyncio.create_subprocess_exec("ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-b:a", "%dk" % kbps, tmp)
    await p.wait()
    if p.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 500:
        os.replace(tmp, path)
    elif os.path.exists(tmp):
        os.remove(tmp)

async def synth(text, path, voice, rate, sem, kbps):
    import edge_tts
    async with sem:
        for attempt in range(4):
            try:
                await edge_tts.Communicate(text, voice, rate=rate).save(path)
                if os.path.exists(path) and os.path.getsize(path) > 1000:
                    if kbps: await compress(path, kbps)
                    return True
            except Exception as e:
                print("   xato:", str(e)[:120], flush=True)
            if os.path.exists(path): os.remove(path)
            await asyncio.sleep(2 * (attempt + 1))
    return False

def folder_mb():
    t = 0
    for f in os.listdir(OUT):
        fp = os.path.join(OUT, f)
        if os.path.isfile(fp): t += os.path.getsize(fp)
    return t / 1e6

async def run(todo, a):
    voice = VOICES.get(a.voice.lower(), a.voice)
    kbps = a.bitrate if (a.bitrate and shutil.which("ffmpeg")) else 0
    if a.bitrate and not kbps: print("Ogohlantirish: ffmpeg topilmadi, siqilmaydi", flush=True)
    sem = asyncio.Semaphore(a.conc)
    t0 = time.time(); ok_ids = []; done = 0; stopped = False

    async def one(x):
        nonlocal done, stopped
        if time.time() - t0 > a.max_minutes * 60:
            stopped = True; return
        pq = os.path.join(OUT, x["id"] + ".mp3"); pa = os.path.join(OUT, x["id"] + "_a.mp3")
        good = True
        if not os.path.exists(pq): good = await synth(x["q_text"], pq, voice, a.rate, sem, kbps) and good
        if good and not os.path.exists(pa): good = await synth(x["a_text"], pa, voice, a.rate, sem, kbps) and good
        if good: ok_ids.append(x["id"])
        done += 1
        if done % 25 == 0: print("  %d/%d tayyor (%.0f daqiqa)" % (done, len(todo), (time.time() - t0) / 60), flush=True)

    await asyncio.gather(*[one(x) for x in todo])
    return ok_ids, stopped

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="madina")
    ap.add_argument("--rate", default="+10%")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--bitrate", type=int, default=32, help="kbps; 0 = siqmaslik")
    ap.add_argument("--conc", type=int, default=4)
    ap.add_argument("--max-minutes", type=float, default=300)
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--src", default=os.path.join(HERE, "listen_questions_all.json"))
    a = ap.parse_args()

    items = json.load(open(a.src, encoding="utf-8"))["items"]
    todo = [x for x in items if not x.get("skip") and x["n"] >= a.start]
    if a.limit > 0: todo = todo[:a.limit]
    chars = sum(len(x["q_text"]) + len(x["a_text"]) for x in todo)
    print("Jami savol: %d | shu safar: %d | belgilar: %d" % (len(items), len(todo), chars), flush=True)
    if a.estimate: return
    os.makedirs(OUT, exist_ok=True)

    if a.sample:
        import edge_tts
        it = ([x for x in items if not x.get("skip")][5])
        text = it["q_text"] + " ... " + it["a_text"]
        async def smp():
            sem = asyncio.Semaphore(1)
            for name, v in VOICES.items():
                ok = await synth(text, os.path.join(OUT, "sample_%s.mp3" % name), v, a.rate, sem, 0)
                print("Namuna:", name, "OK" if ok else "XATO")
        asyncio.run(smp()); return

    ok_ids, stopped = asyncio.run(run(todo, a))
    mpath = os.path.join(OUT, "manifest.json")
    old = []
    if os.path.exists(mpath):
        try: old = json.load(open(mpath, encoding="utf-8")).get("ids", [])
        except Exception: old = []
    ids = sorted(set(old) | set(ok_ids))
    json.dump({"v": 1, "ids": ids}, open(mpath, "w", encoding="utf-8"))
    print("Tayyor savollar (jami): %d | audio papka hajmi: %.1f MB" % (len(ids), folder_mb()), flush=True)
    if len(ok_ids) < len(todo):
        print("Eslatma: %d ta savol tugallanmadi%s — shu oraliqni qayta ishga tushiring." % (len(todo) - len(ok_ids), " (vaqt tugadi)" if stopped else ""), flush=True)

if __name__ == "__main__":
    main()
