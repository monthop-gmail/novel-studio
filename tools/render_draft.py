#!/usr/bin/env python3
"""ประกอบคลิปร่าง (animatic) ของหนึ่งตอนจากไฟล์ใน episodes/EPNN/

    python3 tools/render_draft.py 01 --img <โฟลเดอร์ภาพ Sxx.jpg> --deps <โฟลเดอร์ pylib> --fonts <โฟลเดอร์ฟอนต์>

ต้องใช้ (ติดตั้งแยกด้วย `pip install --target <deps> edge-tts imageio-ffmpeg pillow`):
  edge-tts (เสียงไทย Microsoft Neural — ใช้ทำร่างเท่านั้น เสียงจริงใช้ผู้บรรยาย), imageio-ffmpeg, Pillow
ผลลัพธ์ → episodes/EPNN/render/: EPNN_draft.mp4, EPNN.srt, EPNN_thumbnail.png, EPNN_SH1_draft.mp4, timeline.json
"""
import argparse, asyncio, hashlib, json, math, os, re, struct, subprocess, sys, wave

ap = argparse.ArgumentParser()
ap.add_argument("ep"); ap.add_argument("--img", required=True); ap.add_argument("--deps", required=True)
ap.add_argument("--fonts", required=True); ap.add_argument("--no-video", action="store_true")
A = ap.parse_args()
sys.path.insert(0, A.deps)
import edge_tts, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FF = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EP = f"{int(A.ep):02d}"
EPD = os.path.join(ROOT, "episodes", f"EP{EP}")
OUT = os.path.join(EPD, "render"); WORK = os.path.join(OUT, "_work"); os.makedirs(WORK, exist_ok=True)
FONT_B = os.path.join(A.fonts, "Sarabun-Bold.ttf"); FONT_S = os.path.join(A.fonts, "Sarabun-SemiBold.ttf")
SR = 24000; W, H, FPS = 1920, 1080, 25

# ผู้พูด → (เสียง, rate, pitch) — ร่างเท่านั้น
VOICE = {"บรรยาย": ("th-TH-NiwatNeural", "-12%", "-2Hz"), "ชวนคุย": ("th-TH-NiwatNeural", "-8%", "+0Hz"),
         "ตอนหน้า": ("th-TH-NiwatNeural", "-10%", "+0Hz"), "แม่": ("th-TH-PremwadeeNeural", "-14%", "-12Hz"),
         "พี่มวล": ("th-TH-PremwadeeNeural", "-2%", "+12Hz"), "หนุ่ย": ("th-TH-NiwatNeural", "-2%", "+38Hz"),
         "อาข่วง": ("th-TH-PremwadeeNeural", "-8%", "-4Hz"), "เจ้าโยน": ("th-TH-NiwatNeural", "+0%", "+55Hz")}
FALLBACK = {"th-TH-PremwadeeNeural": "en-US-AvaMultilingualNeural"}
FALLBACK_USED = []
DIALOG_COLOR = {"แม่": "&H00B4E6FF", "พี่มวล": "&H00C8FFC8", "หนุ่ย": "&H0080E0FF", "อาข่วง": "&H00FFD8B0", "เจ้าโยน": "&H00FFC0E0"}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit("ffmpeg error:\n" + r.stderr[-2000:])

# ---------- 1. แยกบทเป็นไทม์ไลน์ ----------
def parse_script():
    text = open(os.path.join(EPD, "script.md"), encoding="utf-8").read().split("\n---\n")[0]
    segs, cur, breaks = [], None, []
    for line in text.splitlines():
        m = re.match(r"\[ภาพ (S\w+)\]", line)
        if m:
            cur = {"sid": m.group(1), "lines": []}; segs.append(cur); continue
        if line.startswith("[จุดพักโฆษณา]"):
            breaks.append(len(segs)); continue
        m = re.match(r"\*\*([^*:]+):\*\*\s*(.+)$", line)
        if m and cur is not None:
            who, t = m.group(1).strip(), m.group(2).strip().strip('"').strip("“”")
            if who not in VOICE: continue
            t = re.sub(r"\s*\([^)]*\)", "", t)  # ตัดวงเล็บกำกับ
            cur["lines"].append({"who": who, "text": t})
        elif m and cur is None and m.group(1) == "บรรยาย":  # ไตเติลที่อยู่ก่อนคิวภาพ (ไม่มีในรูปแบบปัจจุบัน)
            pass
    return segs, breaks

def speak_text(t):
    t = t.replace("…", " ").replace("..", " ")
    return re.sub(r"\s+", " ", t).strip()

async def tts_all(items):
    sem = asyncio.Semaphore(2)
    async def one(it):
        v, rate, pitch = VOICE[it["who"]]
        key = hashlib.md5(f"{v}|{rate}|{pitch}|{it['text']}".encode()).hexdigest()[:16]
        mp3, wav = f"{WORK}/{key}.mp3", f"{WORK}/{key}.wav"
        if not os.path.exists(wav):
            async with sem:
                for attempt in range(8):
                    vv = v if attempt < 3 else FALLBACK.get(v, v)  # เสียงหลักล่มบ่อย → สลับเป็นเสียงสำรอง
                    try:
                        await edge_tts.Communicate(speak_text(it["text"]), vv, rate=rate, pitch=pitch).save(mp3)
                        if vv != v: FALLBACK_USED.append(it["text"][:40])
                        if os.path.getsize(mp3) > 1000: break
                        raise RuntimeError("empty audio")
                    except Exception as e:
                        print("tts retry", attempt, it["text"][:30], e); await asyncio.sleep(4 + 3 * attempt)
                else:
                    sys.exit("TTS ล้มเหลว: " + it["text"][:60])
            run([FF, "-y", "-i", mp3, "-ac", "1", "-ar", str(SR), wav])
        it["wav"] = wav
        with wave.open(wav) as w: it["dur"] = w.getnframes() / SR
    await asyncio.gather(*(one(it) for it in items))

# ---------- 2. เสียง ----------
def silence(sec): return b"\x00\x00" * int(sec * SR)

def music_pad(total):
    """ดนตรีพื้นหลังสังเคราะห์ (pad คอร์ดเพนทาโทนิกช้า ๆ) — ปลอดลิขสิทธิ์ ใช้แทนสะล้อ ซอ ซึงในร่าง"""
    chords = [[220.0, 261.63, 329.63], [196.0, 246.94, 293.66], [174.61, 220.0, 261.63], [196.0, 261.63, 329.63]]
    n = int(total * SR); buf = bytearray()
    for i in range(n):
        t = i / SR; c = chords[int(t // 8) % 4]
        env = 0.5 - 0.5 * math.cos(2 * math.pi * ((t % 8) / 8))
        v = sum(math.sin(2 * math.pi * f * t) + 0.3 * math.sin(4 * math.pi * f * t) for f in c) * env * 260
        buf += struct.pack("<h", int(v))
    return bytes(buf)

# ---------- 3. ซับไตเติล ----------
def chunk(text, maxlen=46):
    words, out, cur = text.split(" "), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > maxlen: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    if cur: out.append(cur)
    res = []
    for c in out:  # คำไทยยาวที่ไม่มีช่องว่าง: ตัดตามความยาว
        while len(c) > maxlen + 12: res.append(c[:maxlen]); c = c[maxlen:]
        res.append(c)
    return res

def ts_ass(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
def ts_srt(t): return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{int(t%60):02d},{int((t%1)*1000):03d}"

# ---------- 4. ภาพ ----------
def placeholder(sid, desc, path, size=(1280, 720)):
    im = Image.new("RGB", size, (58, 48, 40)); d = ImageDraw.Draw(im)
    d.text((60, 60), f"{sid} — ภาพยังไม่พร้อม", font=ImageFont.truetype(FONT_B, 54), fill=(240, 220, 190))
    d.text((60, 160), desc[:70], font=ImageFont.truetype(FONT_S, 34), fill=(220, 210, 200))
    im.save(path)

def image_for(sid, desc):
    base = re.match(r"S\d+", sid).group(0)
    for cand in (sid, base):
        p = os.path.join(A.img, f"{cand}.jpg")
        if os.path.exists(p) and os.path.getsize(p) > 20000: return p
    p = f"{WORK}/ph_{sid}.png"; placeholder(sid, desc, p); return p

def main():
    segs, breaks = parse_script()
    items = [l for s in segs for l in s["lines"]]
    asyncio.run(tts_all(items))

    # ไทม์ไลน์
    t = 0.0; pcm = bytearray(); subs = []
    for i, s in enumerate(segs):
        lead = 2.5 if s["sid"] == "S01" else 0.5
        s["start"] = t; pcm += silence(lead); t += lead
        for j, l in enumerate(s["lines"]):
            l["start"] = t
            with wave.open(l["wav"]) as w: pcm += w.readframes(w.getnframes())
            t += l["dur"]
            parts = chunk(l["text"]); total = sum(len(p) for p in parts); ct = l["start"]
            for p in parts:
                d = l["dur"] * len(p) / total
                label = "" if l["who"] in ("บรรยาย", "ชวนคุย", "ตอนหน้า") else l["who"]
                subs.append({"s": ct, "e": ct + d, "t": p, "who": l["who"], "label": label}); ct += d
            gap = 0.45 if j < len(s["lines"]) - 1 else 0.0
            pcm += silence(gap); t += gap
        tail = 3.0 if s["sid"] == "S01" else (2.0 if i == len(segs) - 1 else 0.7)
        if not s["lines"]: tail = 3.0
        pcm += silence(tail); t += tail
        s["dur"] = t - s["start"]
    total = t
    print(f"ความยาวรวม {total/60:.1f} นาที, {len(segs)} ภาพ, {len(subs)} ซับ")

    nar = f"{WORK}/narration.wav"
    with wave.open(nar, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(bytes(pcm))
    mus = f"{WORK}/music.wav"
    if not os.path.exists(mus) or abs(wave.open(mus).getnframes() / SR - total) > 1:
        with wave.open(mus, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(music_pad(total))

    # ซับไตเติล ASS (ฝังในวิดีโอ) + SRT (อัปโหลดแยกบน YouTube)
    ass = [f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           "Style: Sub,Sarabun SemiBold,72,&H00FFFFFF,&H00FFFFFF,&H00201810,&H80000000,0,0,0,0,100,100,0,0,1,3.6,1.5,2,110,110,64,222",
           "Style: Tag,Sarabun Bold,30,&H00E0F0FF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,3,0,0,7,30,30,24,222",
           "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
           f"Dialogue: 1,{ts_ass(0)},{ts_ass(total)},Tag,,0,0,0,,ภาพร่าง (AI ชั่วคราว) · เสียงสังเคราะห์ · ไม่ใช่ฉบับเผยแพร่"]
    srt = []
    for k, sb in enumerate(subs, 1):
        col = DIALOG_COLOR.get(sb["who"])
        txt = (f"{{\\c{col}}}" if col else "") + sb["t"]
        ass.append(f"Dialogue: 0,{ts_ass(sb['s'])},{ts_ass(sb['e'])},Sub,,0,0,0,,{txt}")
        srt.append(f"{k}\n{ts_srt(sb['s'])} --> {ts_srt(sb['e'])}\n{(sb['label'] + ': ') if sb['label'] else ''}{sb['t']}\n")
    open(f"{WORK}/subs.ass", "w", encoding="utf-8").write("\n".join(ass) + "\n")
    open(f"{OUT}/EP{EP}.srt", "w", encoding="utf-8").write("\n".join(srt))

    tl = {"total_sec": round(total, 2), "fallback_voice_lines": FALLBACK_USED, "ad_breaks_sec": [round(segs[b]["start"], 1) for b in breaks if b < len(segs)],
          "chapters": [], "segments": [{"sid": s["sid"], "start": round(s["start"], 2), "dur": round(s["dur"], 2)} for s in segs]}
    # ไทม์สแตมป์จริงของแต่ละหัวข้อ (ใช้แก้ publish.md)
    head_text = open(os.path.join(EPD, "script.md"), encoding="utf-8").read().split("\n---\n")[0]
    for sec in re.split(r"\n(?=## )", head_text)[1:]:
        first = re.search(r"\[ภาพ (S\w+)\]", sec)
        if first:
            st = next(s["start"] for s in segs if s["sid"] == first.group(1))
            tl["chapters"].append({"t": f"{int(st//60)}:{int(st%60):02d}", "title": re.sub(r"^\d+\.\s*", "", sec.splitlines()[0][3:]).split(" (")[0]})
    json.dump(tl, open(f"{OUT}/timeline.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if A.no_video: return

    # วิดีโอ: แต่ละภาพ = คลิป Ken Burns
    clips = []
    for i, s in enumerate(segs):
        src = image_for(s["sid"], " ".join(l["text"] for l in s["lines"]))
        out = f"{WORK}/c{i:03d}.mp4"; n = max(1, int(round(s["dur"] * FPS)))
        zin = i % 2 == 0
        z = f"min(1.0+0.10*on/{n},1.10)" if zin else f"max(1.10-0.10*on/{n},1.0)"
        x = "iw/2-(iw/zoom/2)" if i % 3 else f"(iw-iw/zoom)*on/{n}"
        vf = (f"scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,"
              f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS},"
              f"fade=t=in:st=0:d=0.4,fade=t=out:st={max(0, s['dur']-0.4):.2f}:d=0.4,format=yuv420p")
        run([FF, "-y", "-loop", "1", "-i", src, "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out])
        clips.append(out); print("clip", s["sid"], f"{s['dur']:.1f}s", flush=True)
    lst = f"{WORK}/clips.txt"; open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", f"{WORK}/video.mp4"])
    fontsdir = A.fonts
    run([FF, "-y", "-i", f"{WORK}/video.mp4", "-i", nar, "-i", mus,
         "-filter_complex", "[2:a]volume=0.16,afade=t=in:d=3[m];[1:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5[a]",
         "-vf", f"ass={WORK}/subs.ass:fontsdir={fontsdir}", "-map", "0:v", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-shortest", f"{OUT}/EP{EP}_draft.mp4"])
    print("OK", f"{OUT}/EP{EP}_draft.mp4")

if __name__ == "__main__":
    main()
