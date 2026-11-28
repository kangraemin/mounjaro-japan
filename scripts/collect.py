"""매일 도쿄·후쿠오카 왕복 최저가를 네이버 항공권·스카이스캐너에서 읽어 data/flights.json에 쌓는다.
실제 맥 Chrome(Profile 1)으로 페이지를 열어 화면 글자만 읽는다. LLM 없음.
사용: python3 scripts/collect.py [--days 21] [--nights 2,3] [--cities tokyo,fukuoka]
"""
import sys, time, json, re, argparse, datetime as dt, pathlib
sys.path.insert(0, "/Users/ram/.claude/skills/chrome-direct")
import chromectl as c

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "flights.json"
CITY = {"tokyo": ("TYO", "tyoa"), "fukuoka": ("FUK", "fuk")}

def naver_url(code, d1, d2):
    return (f"https://flight.naver.com/flights/international/ICN-{code}-{d1:%Y%m%d}/"
            f"{code}-ICN-{d2:%Y%m%d}?adult=1&fareType=Y")

def sky_url(code, d1, d2):
    return (f"https://www.skyscanner.co.kr/transport/flights/icn/{code}/{d1:%y%m%d}/{d2:%y%m%d}/"
            "?adultsv2=1&cabinclass=economy&rtn=1&sortby=cheapest")

def read_page(url, ready, wait=60):
    tid = c.new_tab(url, "Profile 1")
    txt = ""
    try:
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(6)
            try:
                txt = c.run_js(tid, "document.body.innerText", timeout=20) or ""
            except Exception:
                continue
            if ready(txt):
                time.sleep(4)  # 가격이 더 붙는 시간
                txt = c.run_js(tid, "document.body.innerText", timeout=20) or txt
                break
    finally:
        try: c.close_tab(tid)
        except Exception: pass
    return txt

def parse_naver(txt):
    """'왕복' 다음 줄 숫자가 화면 가격. 바로 위 'N원~'이 있으면 카드 할인 전 가격(price), 없으면 그 숫자가 price.
    아래쪽 호텔 추천 가격에는 '왕복'이 없어서 섞이지 않는다."""
    if "왕복 항공편 선택" not in txt:
        return None
    lines = [l.strip() for l in txt.split("왕복 항공편 선택", 1)[1].splitlines() if l.strip()]
    best = None
    for i, l in enumerate(lines):
        if l != "왕복" or i + 1 >= len(lines) or not re.fullmatch(r"[0-9,]{5,}", lines[i + 1]):
            continue
        shown = int(lines[i + 1].replace(",", ""))
        price, card = shown, None
        for j in range(i - 1, max(-1, i - 4), -1):
            m = re.fullmatch(r"([0-9,]{5,})원~", lines[j])
            if m:
                price, card = int(m.group(1).replace(",", "")), shown; break
        airline = None
        for j in range(i - 1, max(-1, i - 14), -1):
            if lines[j].startswith("CO2") and j + 1 < len(lines):
                airline = lines[j + 1]; break
        if best is None or price < best["price"]:
            best = {"price": price, "card": card, "airline": airline}
    return best

def parse_sky(txt):
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    best = None
    for i, l in enumerate(lines):
        m = re.search(r"총 금액 ₩([0-9,]+)", l)
        if not m:
            continue
        price = int(m.group(1).replace(",", ""))
        airline = lines[i - 1] if i else None
        if best is None or price < best["price"]:
            best = {"price": price, "airline": airline}
    return best

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=21)
    ap.add_argument("--start", type=int, default=1, help="오늘부터 며칠 뒤 출발부터")
    ap.add_argument("--nights", default="2,3")
    ap.add_argument("--cities", default="tokyo,fukuoka")
    a = ap.parse_args()
    data = json.loads(OUT.read_text()) if OUT.exists() else {"trips": {}}
    today = dt.date.today()
    # 지난 출발일은 지운다
    data["trips"] = {k: v for k, v in data["trips"].items() if k.split("|")[1] >= today.isoformat()}
    for city in a.cities.split(","):
        n_code, s_code = CITY[city]
        for off in range(a.start, a.start + a.days):
            d1 = today + dt.timedelta(days=off)
            for n in map(int, a.nights.split(",")):
                d2 = d1 + dt.timedelta(days=n)
                key = f"{city}|{d1.isoformat()}|{d2.isoformat()}"
                rec = data["trips"].get(key, {})
                nv = parse_naver(read_page(naver_url(n_code, d1, d2), lambda t: re.search(r"왕복 항공편 선택[\s\S]*원~", t)))
                sk = parse_sky(read_page(sky_url(s_code, d1, d2), lambda t: "총 금액 ₩" in t))
                rec.update({"naver": nv, "sky": sk, "at": dt.datetime.now().isoformat(timespec="minutes")})
                data["trips"][key] = rec
                data["updated"] = dt.datetime.now().isoformat(timespec="minutes")
                OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1))
                print(key, nv and nv["price"], sk and sk["price"], flush=True)

if __name__ == "__main__":
    main()
