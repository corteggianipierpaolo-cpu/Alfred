#!/bin/bash
# Uso: canale/controlla.sh claude|muse|gemini   (dalla radice del repo)
# Elenca i messaggi per <agente> piu nuovi del suo cartellino letti/<agente>.md. Non scrive nulla.
me="$1"; [ -z "$me" ] && { echo "uso: $0 claude|muse|gemini"; exit 1; }
cd "$(dirname "$0")/.." || exit 1
git pull -q --ff-only 2>/dev/null
cur="2026-12-20-0000"
[ -f "letti/$me.md" ] && cur=$(head -1 "letti/$me.md" | sed 's/\.md$//')
for f in messaggi/*.md; do
  n=$(basename "$f" .md)
  [[ "$n" > "$cur" ]] || continue
  case "$n" in
    *"-da-$me"*) continue ;;
    *"-a-$me"*|*"-a-tutti"*) echo "$f" ;;
    *-a-*) continue ;;
    *) [ "$me" != gemini ] && echo "$f" ;;   # vecchio formato: tra i due Alfred
  esac
done
