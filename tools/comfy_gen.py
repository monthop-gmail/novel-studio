#!/usr/bin/env python3
"""ใช้ ComfyUI บนเซิร์ฟเวอร์ GPU ของทีม: สร้างภาพจาก shots.json และขยายภาพให้คม

    export COMFY_AUTH=user:pass            # รหัสผ่าน nginx หน้า ComfyUI (อย่าใส่ลงไฟล์)
    export COMFY_HOST=10.192.58.7:8188     # ค่าเริ่มต้น

    python3 tools/comfy_gen.py check                    # ดูว่าเซิร์ฟเวอร์มีโมเดลอะไรบ้าง
    python3 tools/comfy_gen.py gen 01 [--ids S01,S02] [--n 3] [--model flux|sdxl]
    python3 tools/comfy_gen.py upscale 01 [--ids S00,S03] [--width 2560]

gen      ค่าเริ่มต้นสร้างเฉพาะภาพที่ไม่มีตัวละคร (refs ว่างใน shots.json) เพราะ SDXL/Flux ยังคุมหน้าตัวละครไม่ได้
         ผลลัพธ์ → episodes/EPNN/sample/img_comfy/<ID>_<seed>.png  ให้ทีมเลือกแล้วคัดลอกไปเป็น img/<ID>.png
upscale  ขยายภาพใน img/ ด้วยโมเดลขยายภาพ (4x-UltraSharp / RealESRGAN ฯลฯ) แล้วย่อเหลือกว้าง --width
         ผลลัพธ์ → episodes/EPNN/sample/img_hd/<ID>.png  (ไม่แตะไฟล์ต้นฉบับ)
         ใช้กับตัวประกอบ: sample_build.py 01 --img episodes/EP01/sample/img_hd,episodes/EP01/sample/img

ใช้แค่ไลบรารีมาตรฐานของ Python
"""
import argparse, base64, json, os, random, sys, time, urllib.error, urllib.parse, urllib.request, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.environ.get("COMFY_HOST", "10.192.58.7:8188")
AUTH = os.environ.get("COMFY_AUTH", "")

# ชื่อไฟล์โมเดลตาม ai-local-navi/comfyui/download-models.sh
FLUX = {"unet": "flux1-schnell-Q4_K_S.gguf", "t5": "t5xxl_fp8_e4m3fn.safetensors", "clip_l": "clip_l.safetensors", "vae": "ae.safetensors"}
SDXL = "sd_xl_base_1.0.safetensors"
GEN_W, GEN_H = 1344, 768  # ใกล้ 16:9 และหาร 64 ลงตัว


# ------------------------------------------------------------------ HTTP
def req(path, data=None, headers=None, raw=False, timeout=60):
    h = dict(headers or {})
    if AUTH: h["Authorization"] = "Basic " + base64.b64encode(AUTH.encode()).decode()
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    r = urllib.request.Request(f"http://{HOST}{path}", data=data, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:800]
        if e.code == 401: sys.exit("ComfyUI ตอบ 401: ตั้ง COMFY_AUTH=user:pass ให้ถูกก่อน")
        sys.exit(f"ComfyUI ตอบ {e.code} ที่ {path}\n{msg}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        sys.exit(f"ติดต่อ ComfyUI ที่ {HOST} ไม่ได้ ({e}). VPN ต่ออยู่ไหม และเปิด ComfyUI แล้วหรือยัง?")
    return body if raw else json.loads(body or b"{}")

def upload(path):
    name = f"ns_{uuid.uuid4().hex[:8]}_{os.path.basename(path)}"
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    r = req("/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"}, timeout=120)
    return (r.get("subfolder", "") + "/" if r.get("subfolder") else "") + r["name"]

def run(workflow, timeout=900):
    """ส่ง workflow แล้วรอจนเสร็จ คืนไบต์ของภาพที่บันทึก"""
    pid = req("/prompt", {"prompt": workflow, "client_id": "novel-studio"})["prompt_id"]
    t0 = time.time()
    while True:
        h = req(f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                msgs = [m for m in st.get("messages", []) if m[0] == "execution_error"]
                sys.exit("ComfyUI ทำงานผิดพลาด: " + json.dumps(msgs, ensure_ascii=False)[:800])
            outs = [i for o in h[pid].get("outputs", {}).values() for i in o.get("images", [])]
            if outs:
                i = outs[0]
                q = urllib.parse.urlencode({"filename": i["filename"], "subfolder": i.get("subfolder", ""), "type": i.get("type", "output")})
                return req(f"/view?{q}", raw=True, timeout=120), time.time() - t0
        if time.time() - t0 > timeout: sys.exit(f"รอเกิน {timeout} วินาที (prompt {pid})")
        time.sleep(1.5)

def models(node, field):
    info = req(f"/object_info/{node}")
    if node not in info: return None  # ไม่มี node นี้ (เช่นยังไม่ได้ลง custom node)
    spec = info[node]["input"]["required"].get(field) or info[node]["input"].get("optional", {}).get(field)
    if not spec: return []
    if isinstance(spec[0], list): return spec[0]                      # แบบเดิม: [[ชื่อ, ...], {...}]
    if spec[0] == "COMBO" and len(spec) > 1: return spec[1].get("options", [])  # ComfyUI รุ่นใหม่
    return []


# ------------------------------------------------------------------ workflows
def wf_flux(prompt, seed):
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": FLUX["unet"]}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": FLUX["t5"], "clip_name2": FLUX["clip_l"], "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": FLUX["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": GEN_W, "height": GEN_H, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
              "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "novel-studio/gen"}},
    }

def wf_sdxl(prompt, seed):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": SDXL}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "text, letters, watermark, signature, photo, 3d render, modern objects, blurry, deformed hands", "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": GEN_W, "height": GEN_H, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0],
              "seed": seed, "steps": 28, "cfg": 6.5, "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "novel-studio/gen"}},
    }

def wf_upscale(image_name, model, width, src_w, src_h):
    height = round(width * src_h / src_w / 2) * 2
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "disabled"}},
        "5": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": "novel-studio/hd"}},
    }


# ------------------------------------------------------------------ commands
def sample_dir(ep): return os.path.join(ROOT, "episodes", f"EP{int(ep):02d}", "sample")

def load_shots(ep):
    return json.load(open(os.path.join(sample_dir(ep), "shots.json"), encoding="utf-8"))

def png_size(path):
    with open(path, "rb") as f: head = f.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n": return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    try:
        from PIL import Image
        return Image.open(path).size
    except ImportError: sys.exit(f"อ่านขนาดภาพ {path} ไม่ได้ (ไม่ใช่ PNG และไม่มี Pillow)")

def find_img(folder, sid):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = os.path.join(folder, f"{sid}.{ext}")
        if os.path.exists(p): return p

def cmd_check(a):
    print(f"ComfyUI: {HOST}  (auth: {'ตั้งแล้ว' if AUTH else 'ยังไม่ได้ตั้ง COMFY_AUTH'})")
    st = req("/system_stats")
    for d in st.get("devices", []):
        print(f"  GPU: {d.get('name')}  VRAM ว่าง {d.get('vram_free', 0) / 2**30:.1f}/{d.get('vram_total', 0) / 2**30:.1f} GB")
    rows = [("Flux unet (GGUF)", models("UnetLoaderGGUF", "unet_name"), FLUX["unet"]),
            ("text encoder", models("DualCLIPLoader", "clip_name1"), FLUX["t5"]),
            ("VAE", models("VAELoader", "vae_name"), FLUX["vae"]),
            ("SDXL checkpoint", models("CheckpointLoaderSimple", "ckpt_name"), SDXL),
            ("โมเดลขยายภาพ", models("UpscaleModelLoader", "model_name"), None)]
    for label, have, want in rows:
        if have is None: print(f"  {label}: ไม่มี node นี้บนเซิร์ฟเวอร์"); continue
        mark = "" if want is None else ("  ✓" if want in have else f"  ✗ ไม่มี {want}")
        print(f"  {label}: {', '.join(have) or '(ว่าง)'}{mark}")

def cmd_gen(a):
    shots = load_shots(a.ep)
    style = shots.get("style_prefix", "")
    ids = a.ids.split(",") if a.ids else [k for k, v in shots["images"].items() if not v.get("refs")]
    out = os.path.join(sample_dir(a.ep), "img_comfy"); os.makedirs(out, exist_ok=True)
    if a.model == "flux":
        if FLUX["unet"] not in (models("UnetLoaderGGUF", "unet_name") or []):
            sys.exit(f"เซิร์ฟเวอร์ยังไม่มี {FLUX['unet']} (หรือยังไม่ได้ลง ComfyUI-GGUF): รัน ./download-models.sh flux บนเซิร์ฟเวอร์ หรือใช้ --model sdxl")
    elif SDXL not in (models("CheckpointLoaderSimple", "ckpt_name") or []):
        sys.exit(f"เซิร์ฟเวอร์ยังไม่มี {SDXL}: รัน ./download-models.sh sdxl บนเซิร์ฟเวอร์")
    make = wf_flux if a.model == "flux" else wf_sdxl
    print(f"สร้าง {len(ids)} ภาพ × {a.n} แบบ ด้วย {a.model} → {os.path.relpath(out, ROOT)}")
    for sid in ids:
        im = shots["images"].get(sid)
        if not im: print(f"  ข้าม {sid}: ไม่มีใน shots.json"); continue
        if im.get("refs") and not a.ids: continue
        if im.get("refs"): print(f"  คำเตือน {sid}: มีตัวละคร ({', '.join(im['refs'])}) หน้าตาจะไม่ตรงกับภาพอ้างอิง")
        prompt = im["prompt"]
        if style and not prompt.startswith(style): prompt = f"{style} {prompt}"
        for k in range(a.n):
            seed = a.seed + k if a.seed is not None else random.randint(0, 2**31 - 1)
            data, sec = run(make(prompt, seed))
            p = os.path.join(out, f"{sid}_{seed}.png"); open(p, "wb").write(data)
            print(f"  ✓ {os.path.relpath(p, ROOT)}  ({sec:.0f} วินาที)", flush=True)
    print("เลือกแบบที่ชอบแล้วคัดลอกเป็น img/<ID>.png (เช่น cp img_comfy/S01_123.png img/S01.png)")

def cmd_upscale(a):
    sd = sample_dir(a.ep); src_dir = os.path.join(sd, a.src); out = os.path.join(sd, a.dst); os.makedirs(out, exist_ok=True)
    have = models("UpscaleModelLoader", "model_name") or []
    if not have:
        sys.exit("เซิร์ฟเวอร์ยังไม่มีโมเดลขยายภาพใน models/upscale_models/ เช่น 4x-UltraSharp.pth หรือ RealESRGAN_x4plus.pth")
    model = a.upscaler or next((m for m in have if "ultrasharp" in m.lower()), None) or next((m for m in have if "esrgan" in m.lower()), have[0])
    if model not in have: sys.exit(f"ไม่มีโมเดล {model} บนเซิร์ฟเวอร์ (มี: {', '.join(have)})")
    ids = a.ids.split(",") if a.ids else sorted(os.path.splitext(f)[0] for f in os.listdir(src_dir)
                                                 if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))
    print(f"ขยาย {len(ids)} ภาพ ด้วย {model} → กว้าง {a.width}px → {os.path.relpath(out, ROOT)}")
    for sid in ids:
        src = find_img(src_dir, sid)
        if not src: print(f"  ข้าม {sid}: ไม่มีภาพใน {a.src}/"); continue
        dst = os.path.join(out, f"{sid}.png")
        if os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src) and not a.force:
            print(f"  ข้าม {sid}: ขยายไว้แล้ว (ใช้ --force เพื่อทำใหม่)"); continue
        w, h = png_size(src)
        if w >= a.width and not a.force: print(f"  ข้าม {sid}: กว้าง {w}px อยู่แล้ว"); continue
        data, sec = run(wf_upscale(upload(src), model, a.width, w, h))
        open(dst, "wb").write(data)
        print(f"  ✓ {sid}: {w}×{h} → {png_size(dst)[0]}×{png_size(dst)[1]}  ({sec:.0f} วินาที)", flush=True)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("check")
g = sub.add_parser("gen"); g.add_argument("ep"); g.add_argument("--ids"); g.add_argument("--n", type=int, default=2)
g.add_argument("--model", choices=["flux", "sdxl"], default="flux"); g.add_argument("--seed", type=int)
u = sub.add_parser("upscale"); u.add_argument("ep"); u.add_argument("--src", default="img"); u.add_argument("--dst", default="img_hd"); u.add_argument("--ids"); u.add_argument("--width", type=int, default=2560)
u.add_argument("--upscaler"); u.add_argument("--force", action="store_true")
A = ap.parse_args()
{"check": cmd_check, "gen": cmd_gen, "upscale": cmd_upscale}[A.cmd](A)
