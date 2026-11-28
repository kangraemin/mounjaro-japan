#!/bin/bash
# 매일 새벽: 항공권 최저가 모으기 → 커밋·푸시 (launchd com.ram.mounjaro-japan)
cd "$(dirname "$0")/.." || exit 1
/usr/bin/python3 scripts/collect.py --days 21 --start 1 --nights 2,3 >> data/.collect.log 2>&1
git add data/flights.json && git commit -qm "data: 항공권 $(date +%F)" && git pull -q --no-rebase --no-edit && git push -q
