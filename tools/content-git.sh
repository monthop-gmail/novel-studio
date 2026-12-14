#!/usr/bin/env bash
# git สำหรับเนื้อหานิยาย (repo private: novel-studio-content)
# ใช้ .git-content คู่กับ .git ของระบบ (repo public) ในโฟลเดอร์เดียวกัน
#
#   tools/content-git.sh                 # sync: add เนื้อหาทั้งหมด → commit → push
#   tools/content-git.sh sync "ข้อความ"  # sync พร้อมข้อความ commit
#   tools/content-git.sh status|log|...  # คำสั่ง git อื่น ๆ กับ repo เนื้อหา
#   tools/content-git.sh clone           # เครื่องใหม่: ดึงเนื้อหาลงโฟลเดอร์นี้
#
# .gitignore ของระบบเป็นแบบ allowlist ที่กันเนื้อหาไว้ จึง add ด้วย -f และกำหนดไฟล์ด้วย pathspec ข้างล่างแทน
set -euo pipefail
cd "$(dirname "$0")/.."
REMOTE=https://github.com/monthop-gmail/novel-studio-content.git
G=(git --git-dir=.git-content --work-tree=.)
CONTENT=(source chapters bible/story-bible.md bible/notes bible/refs episodes .github)
EXCLUDE=(':(exclude,glob)episodes/*/render/_work/**' ':(exclude,glob)**/*.mp4' ':(exclude,glob)**/*.wav' ':(exclude,glob)**/*.mp3')

case "${1:-sync}" in
  clone)
    git clone -q --bare "$REMOTE" .git-content
    "${G[@]}" config core.bare false
    "${G[@]}" config remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'
    "${G[@]}" config status.showUntrackedFiles no
    "${G[@]}" checkout -- source chapters bible/story-bible.md bible/notes episodes
    ;;
  sync)
    "${G[@]}" add -f -A -- "${CONTENT[@]}" "${EXCLUDE[@]}"
    if "${G[@]}" diff --cached --quiet; then
      echo "เนื้อหาไม่มีอะไรเปลี่ยน"
    else
      "${G[@]}" commit -q -m "${2:-อัปเดตเนื้อหา $(date +%F)}"
      "${G[@]}" log --oneline -1
    fi
    "${G[@]}" push -q origin main
    ;;
  *)
    "${G[@]}" "$@"
    ;;
esac
