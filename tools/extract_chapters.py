#!/usr/bin/env python3
"""แตกต้นฉบับ PDF เป็นไฟล์ Markdown รายตอนใน chapters/

ใช้ `pdftotext -raw` (ลำดับอักขระไทยถูกต้อง) ร่วมกับ `pdftotext -layout`
(ใช้แค่ดูย่อหน้าจากการเยื้องบรรทัด) — ทั้งสองโหมดให้จำนวนบรรทัดต่อหน้าเท่ากัน
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "source" / "ฤดูกาลชีวิต-ภาค1.pdf"
OUT = ROOT / "chapters"

HEADING = re.compile(r"^\s*ตอนที่\s*(\d+)\s*:\s*(.+?)\s*$")
FILLER = re.compile(r"^[\s.…]+$")


def pages(mode):
    txt = subprocess.run(["pdftotext", mode, str(PDF), "-"],
                         capture_output=True, text=True, check=True).stdout
    return txt.split("\f")


def normalize(s):
    # นิคหิต + (วรรณยุกต์) + สระอา  →  (วรรณยุกต์) + สระอำ   เช่น "นํ้า" → "น้ำ"
    s = re.sub("\u0e4d([\u0e48-\u0e4b]?)\u0e32", "\\1\u0e33", s)
    # ไม้จัตวาที่ -raw ตัดวรรคผิดหรือหลุดหาย (นับจำนวนครบ แต่ไปลอยอยู่บรรทัดอื่น)
    s = re.sub("๋ (?=[ะ-ฺๅยวนม])", "๋", s)  # ปุ๋ ย, กระเป๋ า
    s = re.sub("น้ำปู(?!๋)", "น้ำปู๋", s)
    s = re.sub(r"[ \t]+", " ", s).replace(" ”", "”")
    return s.strip()


def main():
    raw, lay = pages("-raw"), pages("-layout")
    paras = []  # (is_heading, text)
    for pno, (r, l) in enumerate(zip(raw, lay), start=1):
        # บางหน้า -raw คายวรรณยุกต์ลอยออกมาเป็นบรรทัดเดี่ยว (เช่นหน้า 75) — ทิ้งบรรทัดที่ไม่มีตัวอักษรหลัก
        rl = [x for x in r.splitlines() if re.search(r"[ก-ฮะ-ฺเ-ๆฯ0-9๐-๙A-Za-z“”\"'.…]", x)]
        ll = [x for x in l.splitlines() if x.strip()]
        if len(rl) != len(ll):
            sys.exit(f"หน้า {pno}: จำนวนบรรทัด raw/layout ไม่ตรงกัน ({len(rl)}/{len(ll)})")
        for rline, lline in zip(rl, ll):
            text = normalize(rline)
            if text == str(pno) or FILLER.match(text):
                continue
            m = HEADING.match(text)
            if m:
                paras.append((True, f"ตอนที่ {int(m.group(1))} : {m.group(2)}"))
                continue
            indented = len(lline) - len(lline.lstrip()) >= 4
            if indented or not paras or paras[-1][0]:
                paras.append((False, text))
            else:  # ต่อบรรทัดที่ถูกตัดเพราะความกว้างหน้า (ภาษาไทยไม่เว้นวรรคระหว่างคำ)
                prev = paras[-1][1]
                sep = " " if prev.endswith(("”", "!", "?")) or text.startswith("“") else ""
                paras[-1] = (False, prev + sep + text)

    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*.md"):
        f.unlink()
    name, title, body = "00", "บทนำและบทรำลึก", []

    def flush():
        (OUT / f"{name}.md").write_text(f"# {title}\n\n" + "\n\n".join(body) + "\n", encoding="utf-8")

    for is_head, text in paras:
        if is_head:
            flush()
            name, title, body = f"{int(text.split()[1]):02d}", text, []
        else:
            body.append(text)
    flush()
    for f in sorted(OUT.glob("*.md")):
        t = f.read_text(encoding="utf-8")
        print(f"{f.name}: {len(t):>7} ตัวอักษร  {t.splitlines()[0]}")


if __name__ == "__main__":
    main()
