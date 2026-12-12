---
name: scene-prompts
description: แปลงคิวภาพ [ภาพ Sxx] ในบทคลิป episodes/EPNN/script.md ของ "ฤดูกาลแห่งชีวิต" เป็นคำสั่งสร้างภาพ (image prompt) ภาษาอังกฤษที่ลายเส้นและหน้าตาตัวละครคงที่ทั้งเรื่อง พร้อมปกคลิป ใช้เมื่อผู้ใช้สั่ง /scene-prompts NN หรือขอ "prompt ภาพ/ทำภาพประกอบ" ของตอนใด
---

# scene-prompts — คิวภาพ → image prompts

อาร์กิวเมนต์: เลขตอน (เช่น `01`) ต้องมี `episodes/EPNN/script.md` อยู่แล้ว ถ้ายังไม่มีให้บอกผู้ใช้ให้รัน `/episode-script NN` ก่อน

## อ่านก่อน
1. `episodes/EPNN/script.md` — เก็บทุกบรรทัด `[ภาพ Sxx]` (รวม Sxxa/Sxxb) พร้อมบรรยายในฉากนั้นเพื่อจับอารมณ์
2. `bible/story-bible.md` หมวด 9 (Prompt tag ตัวละคร) และหมวด 6 (ยุคสมัย)
3. `bible/style-guide.md` หมวด "ภาพ"

## กติกา
- **STYLE PREFIX เดียวกันทุกภาพ** (ห้ามดัดแปลงรายภาพ ยกเว้นทีมแก้ใน style-guide):
  `Soft warm watercolor illustration, nostalgic memory feel, visible paper texture, loose brush edges, gentle natural light, rural northern Thailand (Lanna) in the 1970s,`
- ทุกตัวละครที่ปรากฏ ต้องใส่ **Prompt tag เต็ม** จาก bible ห้ามเรียบเรียงใหม่
- บรรยายภาพเป็นภาษาอังกฤษ: ใคร ทำอะไร ที่ไหน มุมกล้อง (wide / medium / close-up / over-the-shoulder) เวลา แสง อารมณ์
- **ห้าม:** หน้าพ่อ (ให้เห็นเฉพาะมือ หลัง หรือเงา) / ภาพศพหรือผู้เสียชีวิต / ข้อความหรือตัวอักษรในภาพ / ของสมัยใหม่ / ฉากโป๊หรือรุนแรง / เด็กในท่าทางที่ไม่เหมาะสม
- **NEGATIVE เดียวกันทุกภาพ:** `photorealistic, 3D render, anime, cartoon, text, watermark, logo, modern clothing, plastic chairs, motorbike, power lines, smartphone, asphalt road, deformed hands, extra fingers`
- อัตราส่วนภาพ 16:9 ส่วนภาพที่บทระบุว่าน่าทำคลิปสั้น ให้เขียนหมายเหตุ `9:16 safe` (วางจุดสนใจไว้กลางภาพ)
- ภาพที่บทเขียนว่า "= ภาพ Sxx" ให้ใช้ prompt เดิมพร้อมระบุมุมกล้องใหม่

## รูปแบบผลลัพธ์ → `episodes/EPNN/prompts.md`

```markdown
# EPNN — Image Prompts
STYLE PREFIX: ...
NEGATIVE: ...
ตัวละครในตอนนี้: <รายชื่อ + ชี้ไป bible หมวด 9>

## S00 — <ชื่อภาพภาษาไทย> (≈0:00, 16:9, 9:16 safe)
**ไทย:** <สรุปภาพ 1 บรรทัดให้ทีมตรวจ>
**Prompt:** <STYLE PREFIX> <character tags> <scene description>
...
## THUMB — ปกคลิป
**Prompt:** ... (ภาพใกล้ อารมณ์ชัด เว้นพื้นที่ว่างด้านขวา 40% ไว้วางตัวหนังสือ)
## ตรวจความต่อเนื่อง
| ตัวละคร | ภาพที่ปรากฏ |
```

## ตรวจก่อนส่ง
- [ ] ทุก Sxx ในบทมี prompt ครบ (นับเทียบด้วย grep)
- [ ] ไม่มีภาพใดแสดงหน้าพ่อหรือศพ
- [ ] สรุปให้ผู้ใช้เป็นภาษาไทย: จำนวนภาพ ตัวละครที่ต้องมีภาพอ้างอิง (`bible/refs/`) และภาพที่ควรให้นักวาดทำเองแทน AI
