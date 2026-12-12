# novel-studio — ระบบดัดแปลงนิยายเป็นคลิปเล่าเรื่อง

ชุดกฎและเครื่องมือสำหรับใช้กับ [Claude Code](https://claude.com/claude-code) เพื่อแปลงนิยายไทยเป็นคลิปเล่าเรื่องแบบยาว (YouTube/Facebook) และคลิปสั้นแนวตั้ง ต้นแบบใช้กับนวนิยาย *ฤดูกาลแห่งชีวิต* ภาค 1 ของ ใบไผ่เขียว ซึ่งทีมถือลิขสิทธิ์เอง

> repo นี้มีเฉพาะ **ระบบ** ส่วนเนื้อหานิยาย (ต้นฉบับ PDF, ข้อความแยกตอน, คัมภีร์เรื่อง, บทคลิป) เก็บแยกไว้เป็นส่วนตัวและไม่ได้อยู่ใน repo นี้

## เก็บเนื้อหาแยก
โฟลเดอร์ทำงานจริงมี git 2 ชุด: `.git` (ระบบ ส่งขึ้น repo นี้) และ `.git-content` (เนื้อหา ส่งขึ้น repo ส่วนตัว) ใช้ `tools/content-git.sh` เพื่อ sync เนื้อหา ถ้าเอาระบบไปใช้กับเรื่องของตัวเอง ให้แก้ `REMOTE` ในสคริปต์เป็น repo ส่วนตัวของคุณ

## สายการผลิต
| ขั้น | คำสั่ง | ผลลัพธ์ |
|---|---|---|
| 1 | `python3 tools/extract_chapters.py` | `chapters/NN.md` ข้อความสะอาดแยกตอนจาก PDF |
| 2 | `/episode-script NN` | `episodes/EPNN/script.md` บทบรรยาย พร้อมคิวภาพ `S..`, เสียงประกอบ, จุดพักโฆษณา |
| 3 | `/scene-prompts NN` | `prompts.md` image prompt ภาษาอังกฤษ ลายเส้นและหน้าตาตัวละครคงที่ทั้งเรื่อง |
| 4 | `/shorts-extractor NN` | `shorts.md` คลิปสั้นแนวตั้ง 3–5 ชิ้น |
| 5 | `/publish-pack NN` | `publish.md` ชื่อคลิป คำอธิบาย ไทม์สแตมป์ แท็ก โพสต์ |
| 6 | `/lanna-check NN` | `check.md` รายงาน QA (ชื่อ อายุ คำเมือง ยุคสมัย เหตุการณ์ที่แต่งเพิ่ม) |
| ร่าง | `python3 tools/render_draft.py NN …` / `render_extras.py` | คลิปร่าง (animatic) + ซับ + ภาพปก + คลิปสั้นร่าง (เสียง TTS ชั่วคราว) |

รายละเอียดกฎการดัดแปลงอยู่ใน [`CLAUDE.md`](CLAUDE.md) และคู่มือสไตล์ช่องอยู่ใน [`bible/style-guide.md`](bible/style-guide.md)

## โครงสร้างที่ระบบคาดหวัง
```
source/          PDF ต้นฉบับ                         (ไม่อยู่ใน repo)
chapters/        ข้อความแยกตอน — สร้างจาก extract_chapters.py   (ไม่อยู่ใน repo)
bible/
  story-bible.md ตัวละคร สถานที่ คำเมือง เรื่องย่อ Prompt tag    (ไม่อยู่ใน repo)
  style-guide.md คู่มือสไตล์ช่อง
episodes/EPNN/   ไฟล์งานของแต่ละตอน                    (ไม่อยู่ใน repo)
tools/           สคริปต์ Python
.claude/skills/  skill ของทีม
```

## ใช้กับนิยายเรื่องอื่น
1. วาง PDF ใน `source/` แล้วปรับ `tools/extract_chapters.py` ให้ตรงกับรูปแบบหัวตอนของเรื่อง (ดูหัวข้อ "PDF text extraction gotcha" ใน `CLAUDE.md` ก่อน — ข้อความไทยจาก PDF มีกับดักหลายจุด)
2. เขียน `bible/story-bible.md` ของเรื่อง (ตัวละคร อายุ ความสัมพันธ์ สถานที่ ศัพท์เฉพาะ และ "Prompt tag" ของตัวละครแต่ละตัว)
3. ปรับ `bible/style-guide.md`, `CLAUDE.md` และรายชื่อเสียงตัวละครใน `tools/render_*.py`

## เครื่องมือที่ต้องมี
- poppler (`pdftotext`, `pdfinfo`) สำหรับดึงข้อความ
- คลิปร่าง: `pip install --target <deps> edge-tts imageio-ffmpeg pillow` และฟอนต์ Sarabun — เสียง TTS ใช้ทำร่างภายในเท่านั้น เสียงจริงใช้ผู้บรรยาย
