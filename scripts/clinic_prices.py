#!/usr/bin/env python3
"""clinics.json 의 scrape 규칙대로 병원 공식 가격표를 읽어 가격을 갱신한다. LLM 없음.
- readAt: 그 가격을 마지막으로 실제로 읽은 날짜. 화면·요약은 최근에 읽은 가격만 총액에 쓴다.
- scrape.raw: 태그를 지우지 않은 HTML 에서 찾는다(가격이 script 안 JSON 인 곳). scrape.holdIf: 이 정규식이 보이면
  (예: 기간 한정으로 가격표가 안 맞는다는 공지) 읽지 못한 것으로 둔다.
- 일반 페이지: requests(브라우저 UA, 타임아웃 20초). render:true 는 실제 Chrome(chromectl)으로 innerText.
- 못 읽은 병원·용량은 이전 값 유지 + stale:true. 읽은 시각 checkedAt.
- 이전 값과 50% 넘게 다르면 바꾸지 않고 stale + staleNote.
- scrape: {url, unit, render, currency(JPY|KRW), rate|rate_re, pattern:{dose: regex | {re, unit}}}
  regex 그룹1 = 숫자. 텍스트는 태그 제거·공백 1칸으로 합친 본문(DOTALL).
- unit(4pens|1pen|1month|30days|8pens|12pens|3months)은 저장 때 모두 4펜(4주분) 엔화로 맞춘다.
사용: python3 scripts/clinic_prices.py [--only id,id] [--dry]
"""
import sys, re, json, html, time, argparse, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "clinics.json"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
MAX_DIFF = 0.5
# 단위 -> 4펜 환산 배수
UNIT_MUL = {"4pens": 1, "1month": 1, "30days": 1, "28days": 1, "1pen": 4,
            "8pens": 0.5, "2months": 0.5, "12pens": 1 / 3, "3months": 1 / 3}

_cache = {}


def norm_html(h):
    h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def fetch_http(url, raw=False):
    import requests  # build_static.py 는 requests 없는 시스템 파이썬으로 돈다

    r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "ja,ko;q=0.8,en;q=0.5"}, timeout=20)
    r.raise_for_status()
    if r.encoding in (None, "ISO-8859-1"):
        r.encoding = r.apparent_encoding
    return html.unescape(r.text) if raw else norm_html(r.text)


def fetch_render(url, wait=8):
    sys.path.insert(0, "/Users/ram/.claude/skills/chrome-direct")
    import chromectl as c
    t = c.new_tab(url, "Profile 1")
    try:
        time.sleep(wait)
        txt = c.run_js(t, "document.body.innerText", timeout=30) or ""
    finally:
        try:
            c.close_tab(t)
        except Exception:
            pass
    return re.sub(r"\s+", " ", txt).strip()


FRESH_DAYS = 7  # index.html 의 fresh() 와 같은 기준


def fresh(p, today):
    r = p.get("readAt")
    return bool(r) and (today - dt.date.fromisoformat(r)).days <= FRESH_DAYS


def get_text(url, render, raw=False):
    key = (url, bool(render), bool(raw))
    if key not in _cache:
        try:
            _cache[key] = fetch_render(url) if render else fetch_http(url, raw)
        except Exception as e:
            _cache[key] = e
    v = _cache[key]
    if isinstance(v, Exception):
        raise v
    return v


def num(s):
    return float(s.replace(",", ""))


def update_clinic(c, now):
    sc = c.get("scrape")
    if not sc:
        return None
    res = {"ok": [], "stale": []}
    try:
        text = get_text(sc["url"], sc.get("render"), sc.get("raw"))
        err = None
        if sc.get("holdIf") and re.search(sc["holdIf"], text):
            text, err = None, "가격표를 믿을 수 없다는 공지가 있음"
    except Exception as e:
        text, err = None, f"{type(e).__name__}: {e}"[:160]
    rate = 1.0
    if text and sc.get("currency", "JPY") == "KRW":
        m = re.search(sc.get("rate_re", r"$^"), text)
        rate = num(m.group(1)) if m else sc.get("rate", 0.106)
    pricing = c.setdefault("pricing", {})
    notes = []
    for dose, spec in sc["pattern"].items():
        rx, unit = (spec, sc.get("unit", "4pens")) if isinstance(spec, str) else (spec["re"], spec.get("unit", sc.get("unit", "4pens")))
        p = pricing.get(dose)
        new = None
        why = err or "no text"
        if text:
            m = re.search(rx, text, re.S)
            if m:
                try:
                    new = round(num(m.group(1)) * rate * UNIT_MUL[unit])
                except Exception as e:
                    why = f"parse {e}"
            else:
                why = "pattern 불일치"
        if new is not None and p and p.get("yen"):
            diff = abs(new - p["yen"]) / p["yen"]
            if diff > MAX_DIFF:
                notes.append(f"{dose}mg {new}엔 vs 이전 {p['yen']}엔 ({diff:.0%} 차이) 반영 안 함")
                p["stale"] = True
                res["stale"].append(dose)
                continue
        if new is None:
            if p is not None:
                p["stale"] = True
            notes.append(f"{dose}mg {why}")
            res["stale"].append(dose)
            continue
        if p is None:
            p = pricing[dose] = {"includesConsult": None}
        p.update({"yen": new, "unit": "4pens", "perPenYen": round(new / 4), "readAt": now[:10]})
        p.pop("stale", None)
        res["ok"].append(dose)
    for drug, pats in (sc.get("drugPatterns") or {}).items():
        dp = c.setdefault("drugs", {}).setdefault(drug, {})
        for dose, rx in pats.items():
            m = re.search(rx, text, re.S) if text else None
            old = dp.get(dose, {}).get("yen")
            new = round(num(m.group(1)) * rate) if m else None
            if new is None or (old and abs(new - old) / old > MAX_DIFF):
                dp.setdefault(dose, {})["stale"] = True
                notes.append(f"{drug} {dose}mg {'pattern 불일치' if new is None else f'{new}엔 vs 이전 {old}엔 반영 안 함'}")
                res["stale"].append(f"{drug}:{dose}")
                continue
            dp[dose] = {"yen": new, "unit": "4pens", "includesConsult": True, "readAt": now[:10]}
            res["ok"].append(f"{drug}:{dose}")
    c["checkedAt"] = now
    c["stale"] = bool(res["stale"])
    if notes:
        c["staleNote"] = "; ".join(notes)
    else:
        c.pop("staleNote", None)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    d = json.loads(DATA.read_text())
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    ok = stale = 0
    for c in d["clinics"]:
        if only and c["id"] not in only:
            continue
        r = update_clinic(c, now)
        if r is None:
            print(f"{c['id']:24s} scrape 규칙 없음")
            continue
        flag = "STALE" if r["stale"] else "OK"
        ok += flag == "OK"
        stale += flag == "STALE"
        print(f"{c['id']:24s} {flag:5s} ok={','.join(r['ok']) or '-'} stale={','.join(r['stale']) or '-'} {c.get('staleNote','')}")
    d["priceCheckedAt"] = now
    if not a.dry:
        tmp = DATA.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n")
        tmp.replace(DATA)
    print(f"OK {ok} / STALE {stale}")


if __name__ == "__main__":
    main()
