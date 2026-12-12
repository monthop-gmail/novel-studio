#!/usr/bin/env python3
"""ทำภาพปก (thumbnail) และคลิปสั้นแนวตั้งฉบับร่าง จาก publish.md และ shorts.md

    python3 tools/render_extras.py 01 --img <โฟลเดอร์ภาพ> --deps <pylib> --fonts <ฟอนต์> [--short SH1] [--title "มือของแม่"]
"""
import argparse, asyncio, os, re, subprocess, sys, wave

ap = argparse.ArgumentParser()
ap.add_argument("ep"); ap.add_argument("--img", required=True); ap.add_argument("--deps", required=True)
ap.add_argument("--fonts", required=True); ap.add_argument("--short", default="SH1"); ap.add_argument("--title", default=None)
A = ap.parse_args()
sys.path.insert(0, A.deps)
import edge_tts, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

FF = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EP = f"{int(A.ep):02d}"; EPD = f"{ROOT}/episodes/EP{EP}"; OUT = f"{EPD}/render"; WORK = f"{OUT}/_work"
os.makedirs(WORK, exist_ok=True)
FB = f"{A.fonts}/Sarabun-Bold.ttf"; FSB = f"{A.fonts}/Sarabun-SemiBold.ttf"
VOICE = {"บรรยาย": ("th-TH-NiwatNeural", "-12%", "-2Hz"), "แม่": ("th-TH-PremwadeeNeural", "-14%", "-12Hz"),
         "พี่มวล": ("th-TH-PremwadeeNeural", "-2%", "+12Hz"), "หนุ่ย": ("th-TH-NiwatNeural", "-2%", "+38Hz")}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr[-1500:])

def img(sid):
    for c in (sid, re.match(r"S\d+", sid).group(0) if sid.startswith("S") else sid):
        p = f"{A.img}/{c}.jpg"
        if os.path.exists(p) and os.path.getsize(p) > 20000: return Image.open(p).convert("RGB")
    im = Image.new("RGB", (1280, 720), (58, 48, 40)); ImageDraw.Draw(im).text((40, 40), f"{sid} ภาพยังไม่พร้อม", font=ImageFont.truetype(FB, 60), fill="white"); return im

def outlined(d, xy, text, font, fill, stroke=(25, 18, 12), sw=6, anchor="la"):
    d.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke, anchor=anchor)

def wrap(d, text, font, maxw):
    lines, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) > maxw and cur: lines.append(cur); cur = w
        else: cur = t
    if cur: lines.append(cur)
    return lines

# ---------- ภาพปก ----------
def thumbnail():
    pub = open(f"{EPD}/publish.md", encoding="utf-8").read()
    title = A.title or re.search(r"1\. \*\*(.+?)\*\*", pub).group(1)
    im = img("THUMB").resize((1280, 720))
    im = ImageEnhance.Contrast(im).enhance(1.08)
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    for x in range(560, 1280):  # ไล่เฉดมืดด้านขวาให้ตัวหนังสืออ่านง่าย
        od.line([(x, 0), (x, 720)], fill=(30, 20, 12, int(170 * (x - 560) / 720)))
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB"); d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FB, 150); lines = wrap(d, title, f, 600)
    y = 360 - len(lines) * 85
    for ln in lines:
        outlined(d, (1230, y), ln, f, (255, 240, 214), sw=8, anchor="ra"); y += 170
    outlined(d, (1230, y + 10), "ฤดูกาลแห่งชีวิต", ImageFont.truetype(FSB, 52), (255, 214, 150), sw=4, anchor="ra")
    d.rounded_rectangle([30, 28, 190, 100], 14, fill=(150, 40, 30)); d.text((110, 64), f"EP.{int(EP)}", font=ImageFont.truetype(FB, 48), fill="white", anchor="mm")
    d.text((30, 690), "ภาพร่าง AI ชั่วคราว", font=ImageFont.truetype(FSB, 22), fill=(255, 255, 255))
    im.save(f"{OUT}/EP{EP}_thumbnail.png"); print("thumbnail OK")

# ---------- คลิปสั้นแนวตั้ง ----------
def parse_short():
    t = open(f"{EPD}/shorts.md", encoding="utf-8").read()
    blk = re.search(rf"## {A.short} — (.+?)\n(.*?)(?=\n---|\Z)", t, re.S)
    rows = []
    for r in re.findall(r"^\| (\d+:\d\d) \| (\S+)[^|]*\| ([^|]*) \| ([^|]*) \|$", blk.group(2), re.M):
        _, sid, onscreen, audio = r
        lines = [{"who": w, "text": x.strip().strip('"')} for w, x in re.findall(r"\*\*(บรรยาย|แม่|หนุ่ย|พี่มวล):\*\*\s*([^*]+)", audio)]
        rows.append({"sid": sid, "on": "" if onscreen.strip() in ("—", "-") else onscreen.strip(), "lines": lines})
    close = re.search(r"\*\*ปิด:\*\*.*?คำถาม: \*\*\"?(.+?)\"?\*\*", blk.group(2))
    return blk.group(1), rows, (close.group(1) if close else "")

async def tts(lines):
    for l in lines:
        v, rate, pitch = VOICE[l["who"]]; mp3 = f"{WORK}/sh_{abs(hash((v, rate, pitch, l['text'])))}.mp3"
        for a in range(6):
            try:
                await edge_tts.Communicate(l["text"].replace("…", " "), v, rate=rate, pitch=pitch).save(mp3)
                if os.path.getsize(mp3) > 1000: break
            except Exception: pass
            await asyncio.sleep(4)
        l["wav"] = mp3[:-4] + ".wav"; run([FF, "-y", "-i", mp3, "-ac", "1", "-ar", "24000", l["wav"]])
        with wave.open(l["wav"]) as w: l["dur"] = w.getnframes() / 24000

def vframe(sid, top, sub, path):
    W, H = 1080, 1920; src = img(sid)
    bg = src.resize((int(src.width * H / src.height), H)).filter(ImageFilter.GaussianBlur(28))
    bg = ImageEnhance.Brightness(bg.crop(((bg.width - W) // 2, 0, (bg.width - W) // 2 + W, H))).enhance(0.55)
    fg = src.resize((W, int(src.height * W / src.width))); bg.paste(fg, (0, 560)); d = ImageDraw.Draw(bg)
    if top:
        f = ImageFont.truetype(FB, 78); y = 300
        for ln in wrap(d, top, f, 960)[:2]: outlined(d, (540, y), ln, f, (255, 236, 200), anchor="ma"); y += 100
    if sub:
        f = ImageFont.truetype(FSB, 54); y = 560 + fg.height + 60
        for ln in wrap(d, sub, f, 960)[:4]: outlined(d, (540, y), ln, f, (255, 255, 255), sw=5, anchor="ma"); y += 72
    d.text((540, 1840), "ฤดูกาลแห่งชีวิต · ภาพร่าง AI ชั่วคราว", font=ImageFont.truetype(FSB, 34), fill=(230, 220, 200), anchor="ma")
    bg.save(path)

def short():
    name, rows, question = parse_short()
    asyncio.run(tts([l for r in rows for l in r["lines"]]))
    shots, audio = [], []
    for i, r in enumerate(rows):
        if not r["lines"]:
            p = f"{WORK}/sh{i}_0.png"; vframe(r["sid"], r["on"], "", p); shots.append((p, 2.5)); audio.append(("sil", 2.5)); continue
        for j, l in enumerate(r["lines"]):
            p = f"{WORK}/sh{i}_{j}.png"; vframe(r["sid"], r["on"], l["text"], p)
            shots.append((p, l["dur"] + 0.4)); audio.append((l["wav"], 0.4))
    end = f"{WORK}/sh_end.png"; vframe(rows[-1]["sid"], question, f"ดูตอนเต็ม EP.{int(EP)} ได้ที่ลิงก์ในโปรไฟล์", end); shots.append((end, 3.5)); audio.append(("sil", 3.5))
    lst = f"{WORK}/sh_v.txt"
    open(lst, "w").write("".join(f"file '{p}'\nduration {d:.3f}\n" for p, d in shots) + f"file '{shots[-1][0]}'\n")
    # เสียง: ต่อไฟล์ wav พร้อมช่วงเงียบ
    pcm = bytearray()
    for a, gap in audio:
        if a != "sil":
            with wave.open(a) as w: pcm += w.readframes(w.getnframes())
        pcm += b"\x00\x00" * int(gap * 24000)
    aw = f"{WORK}/sh_a.wav"
    with wave.open(aw, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(bytes(pcm))
    out = f"{OUT}/EP{EP}_{A.short}_draft.mp4"
    run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", aw, "-vf", "fps=25,format=yuv420p", "-af", "loudnorm=I=-14:TP=-1.5",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-shortest", out])
    print(A.short, "OK", out, f"{sum(d for _, d in shots):.0f}s")

thumbnail(); short()
