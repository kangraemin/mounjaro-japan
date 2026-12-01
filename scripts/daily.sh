#!/bin/bash
# 매일 새벽: 병원 공식 가격표 다시 읽기 + 항공권 최저가 모으기 → 커밋·푸시 (launchd com.ram.mounjaro-japan)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"  # launchd엔 brew 경로가 없어 git-lfs push가 실패했다(11/29~12/1)
cd "$(dirname "$0")/.." || exit 1
/opt/homebrew/bin/python3 scripts/clinic_prices.py >> data/.clinic.log 2>&1
/usr/bin/python3 scripts/collect.py >> data/.collect.log 2>&1
/usr/bin/python3 scripts/build_food.py >> data/.collect.log 2>&1
/usr/bin/python3 scripts/build_static.py >> data/.collect.log 2>&1
git add index.html llms.txt feed.xml sitemap.xml data/flights.json data/clinics.json data/food.json && git commit -qm "data: 항공권·병원 가격 $(date +%F)" && git pull -q --no-rebase --no-edit && git push -q
