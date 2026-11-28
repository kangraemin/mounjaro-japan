"""매일 도쿄·후쿠오카 왕복 최저가를 네이버 항공권·스카이스캐너에서 읽어 data/flights.json에 쌓는다.
실제 맥 Chrome(Profile 1)으로 페이지를 열어 화면 글자만 읽는다. LLM 없음.
사용: python3 scripts/collect.py [--days 60] [--nights 1,2,3,4] [--cap 220] [--workers 4]
없는 일정 먼저, 2주 안 출발은 매일, 나머지는 2~3일마다 다시 읽는다.
"""
import sys, time, json, re, argparse, datetime as dt, pathlib, threading, queue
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

LOCK = threading.Lock()
BLOCK = {"sky": False, "naver": False}

class Worker:
    """탭 하나를 열어 두고 주소만 바꿔 가며 읽는다(동시에 new_tab을 부르면 새 탭 찾기가 섞인다)."""
    def __init__(self):
        with LOCK:
            self.tid = c.new_tab("about:blank", "Profile 1")
    def read(self, url, ready, wait=70):
        c.goto(self.tid, url)
        time.sleep(3)
        txt, t0 = "", time.time()
        while time.time() - t0 < wait:
            time.sleep(5)
            try:
                txt = c.run_js(self.tid, "document.body.innerText", timeout=20) or ""
            except Exception:
                continue
            if ready(txt):
                time.sleep(5)
                try: txt = c.run_js(self.tid, "document.body.innerText", timeout=20) or txt
                except Exception: pass
                break
        return txt
    def close(self):
        try: c.close_tab(self.tid)
        except Exception: pass

def blocked(txt):
    return any(w in txt for w in ("로봇이 아닙니다", "captcha", "Captcha", "비정상적인 접근", "Press & Hold", "길게 누르"))

def plan(data, days, nights, cities, cap):
    today = dt.date.today(); now = dt.datetime.now()
    jobs = []
    for city in cities:
        for off in range(1, days + 1):
            d1 = today + dt.timedelta(days=off)
            for n in nights:
                d2 = d1 + dt.timedelta(days=n)
                key = f"{city}|{d1.isoformat()}|{d2.isoformat()}"
                rec = data["trips"].get(key)
                if not rec or not (rec.get("naver") or rec.get("sky")):
                    pri = (0, off)                      # 아직 없음
                else:
                    age = (now - dt.datetime.fromisoformat(rec["at"])).total_seconds() / 3600
                    if off <= 14 and age >= 20: pri = (1, off)   # 2주 안 출발은 매일
                    elif age >= 60: pri = (2, -age)              # 나머지는 2~3일마다
                    else: continue
                jobs.append((pri, city, d1, d2, key))
    jobs.sort(key=lambda j: j[0])
    return jobs[:cap]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--nights", default="1,2,3,4")
    ap.add_argument("--cities", default="tokyo,fukuoka")
    ap.add_argument("--cap", type=int, default=220, help="한 번에 새로 읽을 일정 수")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    data = json.loads(OUT.read_text()) if OUT.exists() else {"trips": {}}
    today = dt.date.today().isoformat()
    data["trips"] = {k: v for k, v in data["trips"].items() if k.split("|")[1] > today}
    jobs = plan(data, a.days, list(map(int, a.nights.split(","))), a.cities.split(","), a.cap)
    print(f"jobs {len(jobs)}", flush=True)
    q = queue.Queue()
    for j in jobs: q.put(j)

    def run():
        w = Worker()
        try:
            while True:
                try: _, city, d1, d2, key = q.get_nowait()
                except queue.Empty: return
                n_code, s_code = CITY[city]
                nv = sk = None
                if not BLOCK["naver"]:
                    t = w.read(naver_url(n_code, d1, d2), lambda t: re.search(r"왕복\n[0-9,]{5,}", t) or "검색 결과가 없" in t)
                    if blocked(t): BLOCK["naver"] = True
                    nv = parse_naver(t)
                if not BLOCK["sky"]:
                    t = w.read(sky_url(s_code, d1, d2), lambda t: "총 금액 ₩" in t or "검색 결과가 없" in t)
                    if blocked(t): BLOCK["sky"] = True; print("sky blocked", flush=True)
                    sk = parse_sky(t)
                with LOCK:
                    rec = data["trips"].get(key, {})
                    if nv: rec["naver"] = nv
                    if sk: rec["sky"] = sk
                    if nv or sk: rec["at"] = dt.datetime.now().isoformat(timespec="minutes")
                    if rec: data["trips"][key] = rec
                    data["updated"] = dt.datetime.now().isoformat(timespec="minutes")
                    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
                print(key, nv and nv["price"], sk and sk["price"], flush=True)
        finally:
            w.close()

    ts = [threading.Thread(target=run) for _ in range(a.workers)]
    for t in ts: t.start(); time.sleep(2)
    for t in ts: t.join()
    print("done", len(data["trips"]), flush=True)

if __name__ == "__main__":
    main()
