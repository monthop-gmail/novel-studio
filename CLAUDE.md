# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Always communicate with the user in Thai.**

## What this project is

This is a content-production studio, not a software project. It has no build or test suite. The goal is to adapt the team's own Thai novel *ฤดูกาลแห่งชีวิต*, Part 1, into monetized video: long-form narrated episodes for YouTube and Facebook, plus short vertical clips. The team owns the copyright. The author's pen name is ใบไผ่เขียว.

```
source/      original PDF (112 pages, WPS Writer export) — never edit
chapters/    clean text per chapter: 00.md (foreword) … 14.md — generated, don't hand-edit
bible/       story-bible.md (characters, places, คำเมือง, chapter synopses, clip-worthy scenes)
             style-guide.md (audience, narrator voice, art style, formats) — read by every skill
episodes/    EPNN/ per episode: script.md, then shorts.md, prompts.md, publish.md
tools/       extract_chapters.py
.claude/skills/  team skills (see pipeline below)
```

## Repositories

This folder holds two git repositories:
- `.git` → `monthop-gmail/novel-studio` (**public**): the system only — this file, `.claude/skills/`, `tools/`, `bible/style-guide.md`, `README.md`. `.gitignore` is an allowlist (`/*` plus exceptions). Never add novel text to it.
- `.git-content` → `monthop-gmail/novel-studio-content` (**private**): `source/`, `chapters/`, `bible/story-bible.md`, `bible/notes/`, `episodes/` (without `render/_work/`, `*.mp4`, `*.wav`, `*.mp3`). Use `tools/content-git.sh` (`sync [message]`, or any git subcommand, or `clone` on a new machine).

## Pipeline

1. `python3 tools/extract_chapters.py` regenerates `chapters/` from the PDF.
2. `/episode-script NN` turns `chapters/NN.md` into `episodes/EPNN/script.md`. The script has scene cue IDs `S00, S01…`, SFX and music cues, and ad-break markers.
3. `/scene-prompts NN` writes `prompts.md`: English image prompts with a fixed style prefix and the character "Prompt tag" strings from `bible/story-bible.md` §9, copied verbatim.
4. `/shorts-extractor NN` writes `shorts.md`: 3–5 vertical clips, 30–90 s, reusing the `S..` images.
5. `/publish-pack NN` writes `publish.md`: titles, description with timestamps estimated at about 600 chars/min plus 15 s, tags, and FB/LINE copy.
6. `/lanna-check NN` writes `check.md`. It is a QA report, and it must not edit work files unless asked.

`episodes/EP01/` is the reference episode, with all five files complete. Copy its format.

The quickest fidelity check is to compare every quoted line of dialogue against `chapters/NN.md` with whitespace stripped. Mismatches are allowed only for logged fixes: numerals spelled out for the narrator, or typos in the source.

Adaptation rules, which every skill must follow:
- Never invent plot events. You may cut, condense, or reorder material for a cold open. Log every added sentence in the script's "บันทึกการดัดแปลง" section.
- Keep คำเมือง (Northern Thai) dialogue as written. Gloss it, don't translate it into Central Thai.
- Names, ages, and relationships come from `bible/story-bible.md`.

## PDF text extraction gotcha

Use `pdftotext -raw`. The `-layout` mode and the default mode both scramble Thai combining marks, producing e.g. `ชีวติ`, `บา้ น`, `สํ าหรับ`. `-raw` keeps the correct order, with three known leftovers that `normalize()` in the extractor fixes:
- `นํ้า` decomposes to nikhahit + tone + sara aa. It is recomposed to `น้ำ`.
- Some ๋ (mai chattawa) marks get a stray space after them (`ปุ๋ ย`) or float to another line. On page 75, a lone `๋` line is dropped. `น้ำปู๋` is patched explicitly.
- `-raw` and `-layout` give the same number of non-empty lines per page. The extractor relies on this: it pairs the two outputs line by line and uses the indentation in `-layout` to detect paragraph starts. If the script aborts on a line-count mismatch, look for a raw line that contains only a combining mark.

PyMuPDF and pypdf are not installed. The poppler CLI tools (`pdftotext`, `pdfinfo`) are.

## เครื่องมือ AI ภายนอก

การใช้ Gemini Enterprise (Veo, Nano Banana), meta.ai และเครื่องมือภายนอกอื่น ๆ ต้องเป็นไปตาม `AI-RULES.md` (ทีมเห็นชอบ 14 ธ.ค. 2569) งานรายฉากเปิดเป็น issue แบบฟอร์ม "งานฉาก" ใน repo เนื้อหา (`.github/ISSUE_TEMPLATE/scene-task.yml` อยู่ใน repo เนื้อหา ไม่อยู่ใน repo นี้)
