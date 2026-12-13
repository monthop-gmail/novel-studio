#!/usr/bin/env python3
"""ประกอบคลิปตัวอย่างสั้น ๆ หลายแบบจากชุดภาพเดียวกัน เพื่อให้ทีมเทียบแนวทางตัดต่อ

    python3 tools/sample_build.py 01 --deps <pylib ที่มี edge_tts> --fonts <โฟลเดอร์ Sarabun-*.ttf> [--variant A|B|AB] [--music ไฟล์เพลง]

อ่าน episodes/EPNN/sample/shots.json  ภาพจาก episodes/EPNN/sample/img/<id>.(png|jpg|webp)
ผลลัพธ์ → episodes/EPNN/sample/out/EPNN_sample_A.mp4, _B.mp4

  A = แบบเดิมของ render_draft.py: 1 ภาพต่อคิว ซูมเข้าอย่างเดียว ตัดชนทื่อ ๆ เสียงตัวละครดัน pitch ดนตรีสังเคราะห์
  B = ตัดต่อใหม่: ช็อตถี่ขึ้น (ครอปภาพเดิมเป็นภาพใกล้) การเคลื่อนกล้องหลายแบบ ภาพเลื่อนซ้อน (crossfade)
      ปรับโทนอุ่น + เกรน + ขอบมืด + พื้นผิวกระดาษ ไฟกะพริบในฉากเตาไฟ โทนซีเปียในฉากย้อนความจำ
      เสียงบรรยาย Niwat ไม่ดัน pitch เว้นจังหวะตาม "…" บทพูดผู้หญิงใช้ Premwadee ไตเติลตัวอักษร
      ดนตรี: ถ้าให้ --music จะผสมและลดเสียงอัตโนมัติเมื่อมีบรรยาย ไม่งั้นใช้เสียงบรรยากาศเบา ๆ แทน

ภาพที่ยังไม่มีจะใช้กรอบข้อความแทน (เพื่อทดสอบจังหวะ)
"""
import argparse, asyncio, hashlib, json, math, os, random, re, struct, subprocess, sys, wave

ap = argparse.ArgumentParser()
ap.add_argument("ep"); ap.add_argument("--deps", required=True); ap.add_argument("--fonts", required=True)
ap.add_argument("--variant", default="AB"); ap.add_argument("--name", default="", help="ต่อท้ายชื่อไฟล์ผลลัพธ์ เช่น flux → EP01_sample_B_flux.mp4"); ap.add_argument("--music", default=None); ap.add_argument("--upto", default=None, help="ทำถึงคิวภาพนี้ เช่น S06"); ap.add_argument("--voice", default="plain", choices=["plain", "story"], help="story = ลีลานักเล่าเรื่อง: ช้าลง เสียงทุ้มขึ้น เว้นวรรคหายใจตามวลี เปิด/ปิดฉากช้า"); ap.add_argument("--tts", default="edge", choices=["edge", "minimax"], help="minimax = เสียงผู้บรรยายจากเสียงโคลนบน MiniMax (อ่าน MINIMAX_* จาก .env)"); ap.add_argument("--tts-only", action="store_true", help="สังเคราะห์เสียงลงแคชแล้วจบ (ใช้บนเครื่องที่มี key แล้วค่อยส่งแคชไปเรนเดอร์ที่อื่น)"); ap.add_argument("--jobs", type=int, default=1, help="เรนเดอร์ช็อตพร้อมกันกี่ตัว (ตามจำนวนคอร์)")
ap.add_argument("--img", default=None, help="โฟลเดอร์ภาพ คั่นด้วย , ได้ หาตามลำดับ (ค่าเริ่มต้น episodes/EPNN/sample/img)")
ap.add_argument("--vid", default=None, help="โฟลเดอร์คลิปวิดีโอ <ID>.webm/.mp4 (จาก comfy_gen.py i2v) ใช้แทนภาพนิ่งเมื่อมี")
ap.add_argument("--standins", default=None, help="โฟลเดอร์ภาพแทน ใช้เมื่อภาพจริงยังไม่มี")
A = ap.parse_args()
A.fonts = os.path.abspath(A.fonts)  # ffmpeg รันในโฟลเดอร์ _work: พาธสัมพัทธ์จะหาฟอนต์ไม่เจอ
sys.path.insert(0, A.deps)
import edge_tts
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EP = f"{int(A.ep):02d}"
SD = os.path.join(ROOT, "episodes", f"EP{EP}", "sample")
def _imgdir(d):  # พาธสัมพัทธ์: ลองในโฟลเดอร์ sample ก่อน แล้วค่อยนับจากราก repo
    if os.path.isabs(d): return d
    return next((p for p in (os.path.join(SD, d), os.path.join(ROOT, d)) if os.path.isdir(p)), None) or sys.exit(f"ไม่พบโฟลเดอร์ภาพ {d}")
IMGS = [_imgdir(d) for d in A.img.split(",")] if A.img else [os.path.join(SD, "img")]
VIDS = [_imgdir(d) for d in A.vid.split(",")] if A.vid else []
OUT = os.path.join(SD, "out"); WORK = os.path.join(OUT, "_work")
os.makedirs(WORK, exist_ok=True)
SHOTS = json.load(open(os.path.join(SD, "shots.json"), encoding="utf-8"))
if A.upto:  # ตัดเฉพาะช่วงแรกจนถึงประโยคสุดท้ายของคิวภาพนี้ เช่น --upto S06
    last = max(i for i, b in enumerate(SHOTS["beats"]) if b["a"] == A.upto)
    SHOTS["beats"] = SHOTS["beats"][:last + 1]
W, H, FPS, SR = 1920, 1080, 25, 24000
XF = 0.6  # ความยาว crossfade ของแบบ B (วินาที)

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg error:\n" + " ".join(cmd)[:400] + "\n" + r.stderr[-2500:])

# ------------------------------------------------------------------ เสียงพากย์
VOICE_A = {"บรรยาย": ("th-TH-NiwatNeural", "-12%", "-2Hz"), "แม่": ("th-TH-PremwadeeNeural", "-14%", "-12Hz"),
           "พี่มวล": ("th-TH-PremwadeeNeural", "-2%", "+12Hz"), "หนุ่ย": ("th-TH-NiwatNeural", "-2%", "+38Hz")}
NARR_B = ("th-TH-NiwatNeural", "-10%", "+0Hz")
FEMALE_B = ("th-TH-PremwadeeNeural", "-6%", "+0Hz")
FEMALE = {"แม่", "พี่มวล", "อาข่วง", "พี่เรียม"}

def clean(t): return re.sub(r'["“”]', "", t).strip()

async def tts(text, voice, rate, pitch):
    key = hashlib.sha1(repr((text, voice, rate, pitch)).encode()).hexdigest()[:16]
    mp3, wav = f"{WORK}/{key}.mp3", f"{WORK}/{key}.wav"
    if not os.path.exists(wav):
        for attempt in range(6):  # บริการ edge-tts ตัดการเชื่อมต่อเป็นพัก ๆ
            try:
                await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(mp3); break
            except Exception:
                if attempt == 5: raise
                await asyncio.sleep(3 * (attempt + 1))
        run(["ffmpeg", "-y", "-i", mp3, "-ac", "1", "-ar", str(SR), wav])
    with wave.open(wav) as w: return w.readframes(w.getnframes())

def silence(sec): return b"\x00\x00" * int(sec * SR)
def dur(pcm): return len(pcm) / 2 / SR

# ---- ลีลานักเล่าเรื่อง (--voice story) ----
STORY_NARR = ("th-TH-NiwatNeural", -14, "-6Hz")   # ทุ้มขึ้น ช้าลงกว่าเดิม
STORY_FEMALE = ("th-TH-PremwadeeNeural", -8, "-2Hz")
STORY_MALE = ("th-TH-NiwatNeural", -4, "+6Hz")     # ตัวละครชาย (หนุ่ย อ้ายจั๋น ฯลฯ) ให้ต่างจากผู้เล่า
def _phrases(text, minlen=34):
    """แบ่งตามช่องว่างของประโยคไทย รวมวลีสั้นให้ยาวพอ จะได้หยุดหายใจเป็นช่วง ไม่ขาดทุกคำ"""
    out, cur = [], ""
    for w in text.split():
        cur = f"{cur} {w}".strip()
        if len(cur) >= minlen: out.append(cur); cur = ""
    if cur:
        if out and len(cur) < 12: out[-1] += " " + cur
        else: out.append(cur)
    return out

async def story_voice(b, prev_sec, nxt):
    narr = b["who"] == "บรรยาย"
    voice, rate, pitch = STORY_NARR if narr else (STORY_FEMALE if b["who"] in FEMALE else STORY_MALE)
    opening = narr and b["sec"] != prev_sec            # ประโยคเปิดฉาก: ช้าลง ให้คนดูตั้งหลัก
    closing = narr and (nxt is None or nxt["sec"] != b["sec"])  # ประโยคปิดฉาก: ช้าลง ทิ้งท้าย
    if opening or closing: rate -= 5
    if narr and A.tts == "minimax":
        seg = await tts_minimax(_mm_text(b["text"], True), 0.86 if (opening or closing) else 0.92)
        return seg + (silence(0.5) if closing else b"")
    seg = b""
    parts = [p.strip() for p in clean(b["text"]).split("…") if p.strip()]
    for i, p in enumerate(parts):
        if i: seg += silence(0.8)                       # "…" = เว้นจังหวะชวนลุ้น
        chunks = _phrases(p) if narr else [p]
        for j, c in enumerate(chunks):
            if j: seg += silence(0.22)                  # หายใจระหว่างวลี
            last = closing and i == len(parts) - 1 and j == len(chunks) - 1
            seg += await tts(c, voice, f"{rate - (6 if last else 0):+d}%", pitch)
    if closing: seg += silence(0.5)
    return seg

# ---- MiniMax (เสียงโคลน) ----
def _dotenv():
    env = {}
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for l in open(p, encoding="utf-8"):
            l = l.strip()
            if l and not l.startswith("#") and "=" in l:
                k, v = l.split("=", 1); env[k.strip()] = v.strip().strip('"').strip("'")
    return {k: os.environ.get(k) or v for k, v in env.items()}

async def tts_minimax(text, speed):
    """ผู้บรรยายด้วยเสียงโคลน: text ใส่จุดหยุด <#x#> ได้ — เก็บแคชตาม (ข้อความ, voice, speed) ไม่ต้องใช้ key ถ้ามีแคชแล้ว"""
    env = _dotenv(); vid = env.get("MINIMAX_VOICE_ID", ""); model = env.get("MINIMAX_MODEL") or "speech-2.6-hd"
    tagf = f"{WORK}/minimax_voice.txt"  # เครื่องที่ไม่มี .env (เช่นเซิร์ฟเวอร์) ใช้แท็กนี้หาแคชเสียงเดิม
    if vid: open(tagf, "w").write(f"{vid[-6:]} {model}")
    tag = open(tagf).read().strip() if os.path.exists(tagf) else f"{vid[-6:]} {model}"
    key = hashlib.sha1(repr(("minimax", text, tag, speed)).encode()).hexdigest()[:16]
    mp3, wav = f"{WORK}/mm_{key}.mp3", f"{WORK}/mm_{key}.wav"
    if not os.path.exists(wav):
        import urllib.request
        if not env.get("MINIMAX_API_KEY"): sys.exit("ไม่มี MINIMAX_API_KEY ใน .env (หรือยังไม่ได้สังเคราะห์เสียงลงแคช)")
        body = {"model": model, "text": text, "stream": False, "language_boost": "Thai",
                "voice_setting": {"voice_id": vid, "speed": speed, "vol": 1.0, "pitch": 0},
                "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1}}
        for attempt in range(5):
            req = urllib.request.Request("https://api.minimax.io/v1/t2a_v2", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {env['MINIMAX_API_KEY']}"})
            try:
                r = json.load(urllib.request.urlopen(req, timeout=120))
            except Exception as e:
                if attempt == 4: raise
                await asyncio.sleep(3 * (attempt + 1)); continue
            br = r.get("base_resp") or {}
            if br.get("status_code") != 0:
                if br.get("status_code") in (1002, 1039) and attempt < 4: await asyncio.sleep(5 * (attempt + 1)); continue  # rate limit
                sys.exit(f"MiniMax ตอบ: {br.get('status_code')} {br.get('status_msg')}")
            open(mp3, "wb").write(bytes.fromhex(r["data"]["audio"])); break
        run(["ffmpeg", "-y", "-i", mp3, "-ac", "1", "-ar", str(SR), wav])
    with wave.open(wav) as w: return w.readframes(w.getnframes())

def _mm_text(text, story):
    """แปลงจังหวะเป็นจุดหยุดของ MiniMax: "…" = <#0.8#> และ (แบบเล่าเรื่อง) หายใจระหว่างวลี <#0.22#>"""
    parts = [p.strip() for p in clean(text).split("…") if p.strip()]
    if story: parts = [" <#0.22#> ".join(_phrases(p)) for p in parts]
    return f" <#{0.8 if story else 0.45}#> ".join(parts)

async def narration(variant):
    """คืน (pcm, [ (start, end) ต่อจังหวะ ])"""
    pcm, spans, t = b"", [], 0.6
    pcm += silence(0.6)
    prev_sec = None
    beats = SHOTS["beats"]
    for bi, b in enumerate(beats):
        nxt = beats[bi + 1] if bi + 1 < len(beats) else None
        if A.voice == "story" and variant == "B":
            gap = 1.4 if prev_sec is not None and b["sec"] != prev_sec else 0.75
        else:
            gap = 0.4 if variant == "A" else (1.0 if prev_sec is not None and b["sec"] != prev_sec else 0.55)
        if prev_sec is not None: pcm += silence(gap); t += gap
        start = t
        if variant == "A":
            v = VOICE_A.get(b["who"], VOICE_A["บรรยาย"])
            seg = await tts(clean(b["text"]), *v)
        elif A.voice == "story":
            seg = await story_voice(b, prev_sec, nxt)
        elif A.tts == "minimax" and b["who"] == "บรรยาย":
            seg = await tts_minimax(_mm_text(b["text"], False), 0.95)
        else:
            v = FEMALE_B if b["who"] in FEMALE else NARR_B
            parts = [p.strip() for p in clean(b["text"]).split("…") if p.strip()]
            seg = b""
            for i, p in enumerate(parts):
                if i: seg += silence(0.45)  # หยุดหายใจตรง "…"
                seg += await tts(p, *v)
        pcm += seg; t += dur(seg)
        if b.get("tail") and variant == "B": pcm += silence(b["tail"]); t += b["tail"]
        spans.append((start, t)); prev_sec = b["sec"]
    pcm += silence(1.5); t += 1.5
    return pcm, spans, t

def write_wav(path, pcm):
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)

def music_pad(total):
    """ดนตรีสังเคราะห์แบบเดิม (แบบ A)"""
    notes = [220.0, 261.63, 329.63, 392.0]; n = int(total * SR); out = bytearray()
    for i in range(n):
        t = i / SR; env = 0.5 + 0.5 * math.sin(2 * math.pi * t / 12)
        s = sum(math.sin(2 * math.pi * f * t) for f in notes) / len(notes)
        out += struct.pack("<h", int(1800 * env * s))
    return bytes(out)

# ------------------------------------------------------------------ ภาพ
def find_img(sid, folder=None):
    for d in ([folder] if folder else IMGS):
        for ext in ("png", "jpg", "jpeg", "webp"):
            p = os.path.join(d, f"{sid}.{ext}")
            if os.path.exists(p): return p
    return None

def trim_paper(path):
    """ตัดขอบกระดาษขาวที่ภาพสีน้ำจาก AI มักมี ไม่งั้นขอบขาวจะโผล่ตอนเลื่อนกล้อง"""
    out = f"{WORK}/trim_{hashlib.sha1(repr((path, os.path.getmtime(path))).encode()).hexdigest()[:12]}.png"
    if os.path.exists(out): return out
    im = Image.open(path).convert("RGB"); w, h = im.size
    # พิกเซล "กระดาษ" = สว่างมากและแทบไม่มีสี
    r_, g_, b_ = im.split()
    lo = ImageChops.darker(ImageChops.darker(r_, g_), b_); hi = ImageChops.lighter(ImageChops.lighter(r_, g_), b_)
    paper = ImageChops.multiply(lo.point(lambda v: 255 if v > 222 else 0),
                                ImageChops.subtract(hi, lo).point(lambda v: 255 if v < 26 else 0))
    def frac(box): return paper.crop(box).histogram()[255] / ((box[2] - box[0]) * (box[3] - box[1]))
    def edge(n, box_at):
        i = 0
        while i < int(n * 0.08) and frac(box_at(i)) > 0.2: i += 1
        return i
    l = edge(w, lambda i: (i, 0, i + 1, h)); r = edge(w, lambda i: (w - 1 - i, 0, w - i, h))
    t = edge(h, lambda i: (0, i, w, i + 1)); b = edge(h, lambda i: (0, h - 1 - i, w, h - i))
    pad = int(min(w, h) * 0.01)
    im.crop((l + pad, t + pad, w - r - pad, h - b - pad)).save(out)
    return out

def placeholder(sid):
    p = f"{WORK}/ph_{sid}.png"
    if os.path.exists(p): return p
    random.seed(sid)
    base = [random.randint(60, 160) for _ in range(3)]
    im = Image.new("RGB", (W, H), tuple(base)); d = ImageDraw.Draw(im)
    for i in range(0, W, 160): d.line([(i, 0), (i + 400, H)], fill=tuple(min(255, c + 25) for c in base), width=6)
    f = ImageFont.truetype(os.path.join(A.fonts, "Sarabun-Bold.ttf"), 120)
    d.text((W / 2, H / 2), f"ภาพ {sid}", font=f, fill=(255, 255, 255), anchor="mm")
    f2 = ImageFont.truetype(os.path.join(A.fonts, "Sarabun-Regular.ttf"), 40)
    d.text((W / 2, H / 2 + 110), "(รอภาพจากทีม)", font=f2, fill=(240, 240, 240), anchor="mm")
    im.save(p); return p

def video_path(sid):
    for d in VIDS:
        for ext in ("webm", "mp4"):
            p = os.path.join(d, f"{sid}.{ext}")
            if os.path.exists(p): return p

def image_path(sid):
    p = find_img(sid)
    if p: return trim_paper(p)
    return (A.standins and find_img(sid, A.standins)) or placeholder(sid)

def paper_texture():
    p = f"{WORK}/paper.png"
    if os.path.exists(p): return p
    random.seed(7)
    small = Image.effect_noise((W // 4, H // 4), 40).filter(ImageFilter.GaussianBlur(1.2)).resize((W, H))
    fine = Image.effect_noise((W, H), 18)
    tex = Image.blend(small, fine, 0.35).point(lambda v: 200 + (v - 128) * 0.35)
    Image.merge("RGB", (tex, tex.point(lambda v: v - 4), tex.point(lambda v: v - 14))).save(p)
    return p

def zoompan(move, frames, focus=(0.5, 0.5)):
    D = max(frames - 1, 1); fx, fy = focus
    cx = f"(iw-iw/zoom)*{fx}"; cy = f"(ih-ih/zoom)*{fy}"
    if move == "push":   z, x, y = f"1.0+0.14*on/{D}", cx, cy
    elif move == "pull": z, x, y = f"1.14-0.14*on/{D}", cx, cy
    elif move == "pan-r": z, x, y = "1.15", f"(iw-iw/zoom)*on/{D}", cy
    elif move == "pan-l": z, x, y = "1.15", f"(iw-iw/zoom)*(1-on/{D})", cy
    elif move == "tilt-up": z, x, y = "1.15", cx, f"(ih-ih/zoom)*(1-on/{D})"
    else: z, x, y = f"1.03+0.03*on/{D}", cx, cy  # hold: ขยับน้อยมาก
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS}"

def render_clip(path, out, seconds, move, focus=(0.5, 0.5), crop=None, fx=None, grade=False):
    frames = max(int(round(seconds * FPS)), 2)
    vf = []
    if crop:
        x, y, w, h = crop
        vf.append(f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}")
    # ขยาย 3 เท่าก่อน zoompan เพื่อให้การเคลื่อนลื่น ไม่สั่น
    # ช็อตครอปที่สูงกว่า 16:9: ตัดล่างมากกว่าบน (ใบหน้ามักอยู่บน)
    ay = "(ih-oh)*0.15" if crop else "(ih-oh)/2"
    vf.append(f"scale={W*3}:{H*3}:force_original_aspect_ratio=increase,crop={W*3}:{H*3}:(iw-ow)/2:{ay}")
    vf.append(zoompan(move, frames, focus))
    if grade:
        vf.append("eq=saturation=0.92:contrast=1.04:gamma=1.02,colorbalance=rs=0.04:gs=0.01:bs=-0.04")
        if fx == "sepia":
            vf.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131,eq=saturation=0.8")
        if fx == "flicker":
            vf.append("eq=brightness='0.025*sin(2*PI*t*1.3)+0.015*sin(2*PI*t*4.7)':eval=frame")
    vf.append("format=yuv420p")
    run(["ffmpeg", "-y", "-loop", "1", "-i", path, "-vf", ",".join(vf), "-frames:v", str(frames),
         "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])

def render_vid(path, out, seconds, crop=None, fx=None, grade=False):
    """คลิปจาก image-to-video: ยืดช้าลงได้ถึง 1.5 เท่าถ้าสั้นกว่าช็อต ที่เหลือค้างเฟรมสุดท้าย"""
    frames = max(int(round(seconds * FPS)), 2)
    vdur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                capture_output=True, text=True).stdout.strip() or 0) or seconds
    slow = min(max(seconds / vdur, 1.0), 1.5)
    vf = [f"setpts={slow:.4f}*PTS", f"fps={FPS}"]
    if crop:
        x, y, w, h = crop
        vf.append(f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}")
    vf.append(f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}")
    vf.append(f"tpad=stop_mode=clone:stop_duration={seconds:.2f}")
    if grade:
        vf.append("eq=saturation=0.92:contrast=1.04:gamma=1.02,colorbalance=rs=0.04:gs=0.01:bs=-0.04")
        if fx == "sepia":
            vf.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131,eq=saturation=0.8")
    vf.append("format=yuv420p")
    run(["ffmpeg", "-y", "-i", path, "-an", "-vf", ",".join(vf), "-frames:v", str(frames),
         "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])

# ------------------------------------------------------------------ ซับ
def chunk(text, maxlen=44):
    words, lines, cur = re.split(r"(\s+)", text), [], ""
    for w in words:
        if len(cur) + len(w) > maxlen and cur.strip(): lines.append(cur.strip()); cur = ""
        cur += w
    if cur.strip(): lines.append(cur.strip())
    return lines

def ts(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"

def write_ass(path, spans, variant, titles):
    if variant == "A":
        style = "Style: Sub,Sarabun SemiBold,46,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,3,2,0,2,80,80,50,1"
    else:
        style = "Style: Sub,Sarabun SemiBold,50,&H00F4F8FF,&H000000FF,&H00141A24,&H96000000,0,0,0,0,100,100,0.5,0,1,2.2,1.5,2,160,160,70,1"
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             style,
             "Style: Title,Sarabun Bold,110,&H00FFFFFF,&H000000FF,&H003A2A1A,&H64000000,1,0,0,0,100,100,2,0,1,3,3,8,80,80,190,1",
             "Style: Sub2,Sarabun SemiBold,52,&H00E8F2FF,&H000000FF,&H003A2A1A,&H64000000,0,0,0,0,100,100,1,0,1,2,2,8,80,80,330,1",
             "Style: Tag,Sarabun SemiBold,26,&H80FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,9,40,40,30,1",
             "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    total = spans[-1][1] + 1.5
    lines.append(f"Dialogue: 1,{ts(0)},{ts(total)},Tag,,0,0,0,,ตัวอย่างแบบ {variant} · ภาพและเสียงชั่วคราว")
    for b, (s, e) in zip(SHOTS["beats"], spans):
        if b.get("title") or any(sh.get("title") for sh in b.get("b", [])):
            pass
        speak_end = e - (b.get("tail", 0) if variant == "B" else 0)
        parts = chunk(clean(b["text"]).replace("…", "… "))
        n = sum(len(p) for p in parts) or 1; t = s
        for p in parts:
            d = (speak_end - s) * len(p) / n
            lines.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},Sub,,0,0,0,,{p}"); t += d
    for (s, e, t1, t2) in titles:
        lines.append(f"Dialogue: 2,{ts(s)},{ts(e)},Title,,0,0,0,,{{\\fad(900,900)}}{t1}")
        lines.append(f"Dialogue: 2,{ts(s + 0.6)},{ts(e)},Sub2,,0,0,0,,{{\\fad(900,900)}}{t2}")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")

# ------------------------------------------------------------------ ประกอบ
async def build(variant):
    print(f"== แบบ {variant}: สังเคราะห์เสียง…", flush=True)
    pcm, spans, total = await narration(variant)
    narr = f"{WORK}/narr_{variant}.wav"; write_wav(narr, pcm)
    if A.tts_only:
        print(f"   เสียงลงแคชแล้ว ({total:.1f} วินาที) — ส่งโฟลเดอร์ {os.path.relpath(WORK, ROOT)} ไปเรนเดอร์ต่อได้"); return

    # วางช็อตบนไทม์ไลน์
    shots = []
    beats = SHOTS["beats"]
    for i, (b, (s, e)) in enumerate(zip(beats, spans)):
        end = spans[i + 1][0] if i + 1 < len(beats) else total
        if i == 0: s = 0.0
        if variant == "A":
            shots.append({"img": b["a"], "move": "push", "s": s, "e": end})
            continue
        lst = b["b"]; ws = sum(sh.get("w", 1) for sh in lst); t = s
        for sh in lst:
            d = (end - s) * sh.get("w", 1) / ws
            shots.append({**sh, "s": t, "e": t + d}); t += d
    # A: ภาพเดียวกันติดกัน → รวมเป็นช็อตเดียว (แบบเดิม)
    if variant == "A":
        merged = []
        for sh in shots:
            if merged and merged[-1]["img"] == sh["img"]: merged[-1]["e"] = sh["e"]
            else: merged.append(sh)
        shots = merged

    print(f"   {len(shots)} ช็อต, ยาว {total:.1f} วินาที — เรนเดอร์ภาพ…", flush=True)
    clips, titles, todo = [], [], []
    for k, sh in enumerate(shots):
        d = sh["e"] - sh["s"] + (XF if variant == "B" and k < len(shots) - 1 else 0)
        src = video_path(sh["img"]) or image_path(sh["img"])
        args = (round(d, 3), sh.get("move", "push"), tuple(sh.get("focus", (0.5, 0.5))), sh.get("crop"), sh.get("fx"), variant == "B")
        sig = hashlib.sha1(repr((src, os.path.getmtime(src), args, "top" if args[3] else "")).encode()).hexdigest()[:12]
        out = f"{WORK}/clip_{sig}.mp4"  # จำคลิปไว้: เปลี่ยนภาพหรือค่าใดค่าหนึ่ง จะเรนเดอร์ใหม่เฉพาะช็อตนั้น
        if not os.path.exists(out) and out not in [t[1] for t in todo]: todo.append((src, out, args))
        clips.append((out, d))
        if sh.get("title"): titles.append((sh["s"] + 0.8, sh["e"] - 0.3, *sh["title"]))
    # zoompan ใช้คอร์เดียว: เรนเดอร์หลายช็อตพร้อมกันตาม --jobs
    from concurrent.futures import ThreadPoolExecutor
    def _one(t):
        src, out, a = t; tmp = out[:-4] + ".part.mp4"
        if src.endswith((".webm", ".mp4")): render_vid(src, tmp, a[0], a[3], a[4], grade=a[5])
        else: render_clip(src, tmp, a[0], a[1], a[2], a[3], a[4], grade=a[5])
        os.replace(tmp, out)
    with ThreadPoolExecutor(max(1, A.jobs)) as ex:
        for i, _ in enumerate(ex.map(_one, todo), 1):
            if i % 10 == 0 or i == len(todo): print(f"     {i}/{len(todo)} ช็อต", flush=True)

    # จำวิดีโอที่ต่อแล้ว: ช็อตเดิมทั้งหมด → ไม่ต้องต่อใหม่ (ขั้นนี้หนักสุดในคลิปยาว)
    video = f"{WORK}/video_{variant}_" + hashlib.sha1(repr([c for c, _ in clips]).encode()).hexdigest()[:10] + ".mp4"
    if variant == "A":
        lst = f"{WORK}/clips_A.txt"
        open(lst, "w").write("".join(f"file '{os.path.basename(c)}'\n" for c, _ in clips))
        if not os.path.exists(video): run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video])
    elif not os.path.exists(video):
        inputs, fc, off, last = [], [], 0.0, "0:v"
        for c, _ in clips: inputs += ["-i", c]
        for k in range(1, len(clips)):
            off += clips[k - 1][1] - XF
            lab = f"x{k}"
            fc.append(f"[{last}][{k}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}[{lab}]")
            last = lab
        fc.append(f"[{last}]fade=t=in:st=0:d=1.0,fade=t=out:st={total - 1.2:.3f}:d=1.2[v]")
        run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", video[:-4] + ".part.mp4"])
        os.replace(video[:-4] + ".part.mp4", video)

    # เสียงประกอบ
    mix = f"{WORK}/mix_{variant}.wav"
    if variant == "A":
        pad = f"{WORK}/pad_{variant}.wav"; write_wav(pad, music_pad(total))
        run(["ffmpeg", "-y", "-i", narr, "-i", pad, "-filter_complex",
             "[1:a]volume=0.35[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[a]", mix])
    elif A.music:
        run(["ffmpeg", "-y", "-i", narr, "-stream_loop", "-1", "-i", A.music, "-filter_complex",
             f"[1:a]aresample={SR},aformat=channel_layouts=mono,volume=0.32,afade=t=in:d=2,afade=t=out:st={total-3:.2f}:d=3[m];"
             "[m][0:a]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=600[md];"
             "[0:a][md]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[a]", "-t", f"{total:.2f}", mix])
    else:
        # ไม่มีเพลง: เสียงบรรยากาศ (ลมเบา ๆ) ให้ไม่เงียบสนิท
        run(["ffmpeg", "-y", "-i", narr, "-f", "lavfi", "-t", f"{total:.2f}", "-i",
             f"anoisesrc=color=brown:amplitude=0.05:sample_rate={SR}", "-filter_complex",
             "[1:a]lowpass=f=500,volume=0.5,afade=t=in:d=2[n];[0:a][n]amix=inputs=2:duration=first:normalize=0[a]",
             "-map", "[a]", mix])

    ass = f"{WORK}/subs_{variant}.ass"; write_ass(ass, spans, variant, titles)
    final = os.path.join(OUT, f"EP{EP}_sample_{variant}{'_' + A.name if A.name else ''}.mp4")
    vf = f"ass={os.path.basename(ass)}:fontsdir={A.fonts}"
    cmd = ["ffmpeg", "-y", "-i", os.path.basename(video), "-i", os.path.basename(mix)]
    if variant == "B":
        cmd += ["-loop", "1", "-i", "paper.png"]; paper_texture()
        fcx = (f"[2:v]format=gbrp,scale={W}:{H}[p];[0:v]format=gbrp[v0];"
               f"[v0][p]blend=all_mode=multiply:all_opacity=0.35,vignette=PI/5,noise=alls=3:allf=t,format=yuv420p,{vf}[v]")
        cmd += ["-filter_complex", fcx, "-map", "[v]", "-map", "1:a"]
    else:
        cmd += ["-vf", vf, "-map", "0:v", "-map", "1:a"]
    cmd += ["-shortest", "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", final]
    cwd = os.getcwd(); os.chdir(WORK)
    try: run(cmd)
    finally: os.chdir(cwd)
    missing = sorted({sh["img"] for sh in shots if not find_img(sh["img"])})
    print(f"   ✓ {os.path.relpath(final, ROOT)} ({total:.1f} วินาที)" + (f" — ยังไม่มีภาพ: {', '.join(missing)}" if missing else ""))

async def main():
    for v in A.variant.upper():
        if v in "AB": await build(v)

asyncio.run(main())
