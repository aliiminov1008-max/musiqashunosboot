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
import asyncio, json, os, re, shutil, sys, time, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "audio")
VOICES = {"madina": "uz-UZ-MadinaNeural", "sardor": "uz-UZ-SardorNeural"}

ROMAN = {"I": "birinchi", "II": "ikkinchi", "III": "uchinchi", "IV": "to'rtinchi", "V": "beshinchi",
         "VI": "oltinchi", "VII": "yettinchi", "VIII": "sakkizinchi", "IX": "to'qqizinchi", "X": "o'ninchi",
         "XI": "o'n birinchi", "XII": "o'n ikkinchi", "XIII": "o'n uchinchi", "XIV": "o'n to'rtinchi",
         "XV": "o'n beshinchi", "XVI": "o'n oltinchi", "XVII": "o'n yettinchi", "XVIII": "o'n sakkizinchi",
         "XIX": "o'n to'qqizinchi", "XX": "yigirmanchi", "XXI": "yigirma birinchi"}
ROMAN_RE = re.compile(r"(?<![\w'‘’ʻ])([IVX]+)(?![\w'‘’ʻ])(?!\.\s?[A-Z])(\s?[-–—])?")
FLAT_RE = re.compile(r"(?<![\w'‘’ʻ])(do|re|mi|fa|sol|lya|si)\s?(bb|♭♭|b|♭)(?![\w'‘’ʻ])", re.I)

NUMS = ["nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz", "o'n", "o'n bir", "o'n ikki"]
TON_RE = re.compile(r"(?<![\d,.])(\d{1,2})([,.]5)?\s?(?:t(?![\w'‘’ʻ])|(?=ton))")
KEY_RE = re.compile(r"(?<![\w'‘’ʻ])([A-Ha-h])[-–](dur|moll)")
LETTERS = dict(zip("abcdefgh", ["a", "be", "se", "de", "e", "ef", "ge", "ha"]))

# ism bosh harfi xato "birinchi." bo'lib qolgan joylar (I. Mattezon, V. Uspenskiy, X. Hasanova)
INIT_RE = re.compile(r"\b(birinchi|beshinchi|o'ninchi)\.\s?(?![A-D] variant|Variant|To'g'ri|Umumiy)(?=[A-Z])")
INITIAL = {"birinchi": "i. ", "beshinchi": "ve. ", "o'ninchi": "xe. "}

def ton(m):
    n = int(m.group(1))
    if n >= len(NUMS):
        return m.group(0)
    if m.group(2):
        word = "yarim" if n == 0 else NUMS[n] + " yarim"
    else:
        word = NUMS[n]
    return word + " " + ("" if m.string.startswith("ton", m.end()) else "ton")

def normalize(t):
    """Yangi qoidalar: tonlar va B-dur kabi tonalliklar."""
    t = re.sub(r"\bnol(?=[,.]\d)", "0", t)
    t = INIT_RE.sub(lambda m: INITIAL[m.group(1)], t)
    t = TON_RE.sub(ton, t)
    t = KEY_RE.sub(lambda m: LETTERS[m.group(1).lower()] + " " + m.group(2), t)
    return normalize_old(t)

def changed(t):
    return normalize(t) != normalize_old(t)

def normalize_old(t):
    """Ovoz to'g'ri o'qishi uchun matnni tayyorlaydi."""
    def roman(m):
        word = ROMAN.get(m.group(1))
        return word + (" " if m.group(2) else "") if word else m.group(0)
    t = ROMAN_RE.sub(roman, t)
    # "Mib" -> "Mi bemol" ("si b" kabi ajratib yozilgani ham)
    t = FLAT_RE.sub(lambda m: m.group(1) + (" dubl bemol" if len(m.group(2)) == 2 else " bemol"), t)
    t = re.sub(r"[#♯]", " diyez", t)
    # vergul va nuqtali vergulda nafas olish uchun nuqta (2,5 kabi sonlarga tegilmaydi)
    t = re.sub(r"(?<!\d)\s*[,;]\s*|\s*[,;]\s*(?!\d)", ". ", t)
    t = re.sub(r"([.?!:])\s*\.", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()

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
    text = normalize(text)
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
        if changed(x["q_text"]) and not os.path.exists(pq): good = await synth(x["q_text"], pq, voice, a.rate, sem, kbps) and good
        if good and changed(x["a_text"]) and not os.path.exists(pa): good = await synth(x["a_text"], pa, voice, a.rate, sem, kbps) and good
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
    if not a.sample:
        todo = [x for x in todo if changed(x["q_text"]) or changed(x["a_text"])]
    chars = sum(len(x["q_text"]) + len(x["a_text"]) for x in todo)
    print("Jami savol: %d | shu safar: %d | belgilar: %d" % (len(items), len(todo), chars), flush=True)
    if a.estimate: return
    os.makedirs(OUT, exist_ok=True)

    if a.sample:
        texts = ["A variant: test.", "A variant: Testlar.", "A javobi. Test.", "A variant: Tes-t.", "A variant: birinchi. Mattezon va birinchi. Fuks."]
        async def smp():
            sem = asyncio.Semaphore(1)
            voice = VOICES.get(a.voice.lower(), a.voice)
            for i, text in enumerate(texts, 1):
                ok = await synth(text, os.path.join(OUT, "test_%d.mp3" % i), voice, a.rate, sem, 0)
                print("test_%d.mp3" % i, text, "OK" if ok else "XATO")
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
