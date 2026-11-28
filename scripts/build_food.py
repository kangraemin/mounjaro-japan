"""병원 근처·주요 역 근처 유튜버 맛집(먹맵 mukmap.kr 공개 핀) → data/food.json
  python3 scripts/build_food.py
병원 좌표는 clinics.json의 lat/lng(국토지리원 주소 검색으로 넣음)."""
import re, json, math, urllib.request, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R_CLINIC, R_STATION, TOP = 800, 600, 30
STATIONS = [  # 역 좌표(대략 역 중심)
    ("shinjuku", "신주쿠역", "tokyo", 35.6900, 139.7004),
    ("shibuya", "시부야역", "tokyo", 35.6580, 139.7016),
    ("ginza", "긴자역", "tokyo", 35.6717, 139.7650),
    ("tokyo", "도쿄역", "tokyo", 35.6812, 139.7671),
    ("ikebukuro", "이케부쿠로역", "tokyo", 35.7295, 139.7109),
    ("hakata", "하카타역", "fukuoka", 33.5902, 130.4206),
    ("tenjin", "텐진역", "fukuoka", 33.5913, 130.3989),
]
def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "mounjaro-japan-build"})
    return json.load(urllib.request.urlopen(req, timeout=60))
def dist(a, b, c, d):
    r = 6371000; p1, p2 = math.radians(a), math.radians(c)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(x))
pl = get("https://mukmap.kr/api/pins")
chs = get("https://mukmap.kr/api/channels")["channels"]
names = {c["id"]: c["name"] for c in chs}
faces = {c["id"]: re.sub(r"=s\d+(-|$)", r"=s120\1", c.get("thumbnail_url") or "") for c in chs}
pins = [p for p in pl["pins"] if p.get("region") == "일본"]
from collections import Counter
vidn = Counter(p.get("vid") for p in pl["pins"] if p.get("vid"))  # 한 영상에 가게가 여럿이면 표지가 다른 가게일 수 있다(먹맵 photosOf와 같은 기준)
shops = {}
def near(lat, lng, r):
    out = []
    for p in pins:
        m = dist(lat, lng, p["lat"], p["lng"])
        if m <= r:
            pid = str(p["id"])
            shops.setdefault(pid, {"id": p["id"], "n": p["name"], "lat": round(p["lat"], 5), "lng": round(p["lng"], 5),
                                   "cat": p.get("category") or "", "yt": [names.get(pl["channels"][i], "") for i in p["ch"]], "f": faces.get(pl["channels"][p["ch"][0]], "") if p["ch"] else "",
                                   "v": p.get("vid") or "", "solo": vidn.get(p.get("vid")) == 1, "menu": p.get("menu") or "", "line": p.get("line") or "", "rec": p.get("rec") or "", "city": p.get("city") or "", "vd": p.get("verdict") or "", "best": p.get("best") or "", "price": p.get("price") or ""})
            out.append((round(m), pid))
    out.sort()
    return [{"id": pid, "m": m} for m, pid in out[:TOP]]
clinics = json.load(open(os.path.join(ROOT, "data/clinics.json")))["clinics"]
res = {"source": "https://mukmap.kr", "clinics": {}, "stations": []}
for c in clinics:
    if c.get("lat"):
        res["clinics"][c["id"]] = near(c["lat"], c["lng"], R_CLINIC)
for sid, name, city, lat, lng in STATIONS:
    res["stations"].append({"id": sid, "name": name, "city": city, "lat": lat, "lng": lng, "near": near(lat, lng, R_STATION)})
res["shops"] = shops
json.dump(res, open(os.path.join(ROOT, "data/food.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print("shops", len(shops), {k: len(v) for k, v in res["clinics"].items()}, {s["id"]: len(s["near"]) for s in res["stations"]})

# index.html 안 정적 링크(구글이 JS 없이 따라가게). <!--food:start--> ~ <!--food:end--> 사이를 다시 쓴다
from urllib.parse import quote
from html import escape as E
idx = os.path.join(ROOT, "index.html"); h = open(idx).read()
CITYNAME = {"tokyo": "도쿄", "fukuoka": "후쿠오카"}
def ok(u):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, method="HEAD", headers={"User-Agent": "mounjaro-japan-build"}), timeout=20).status == 200
    except Exception:
        return False
parts = []
for city in ("tokyo", "fukuoka"):
    groups = [(s["name"], s["near"], s["lat"], s["lng"]) for s in res["stations"] if s["city"] == city and s["near"]]
    groups += [(c["name"], res["clinics"][c["id"]], c["lat"], c["lng"]) for c in clinics if c.get("city") == city and res["clinics"].get(c["id"])]
    seen = set(); body = []
    for name, near, lat, lng in groups:
        items = [n for n in near if n["id"] not in seen]
        if not items: continue
        seen.update(n["id"] for n in items)
        li = "".join(f'<li><a href="https://mukmap.kr/restaurant/{shops[n["id"]]["id"]}">{E(shops[n["id"]]["n"])}</a> {E(", ".join(shops[n["id"]]["yt"]))}</li>' for n in items)
        body.append(f'<h3>{E(name)} 근처</h3><p><a href="https://mukmap.kr/?at={lat},{lng}&amp;z=14&amp;mark={lat},{lng}&amp;label={quote(name)}">{E(name)} 근처 유튜버 맛집 지도</a></p><ul>{li}</ul>')
    if body:
        cs = [shops[i] for i in seen]
        rl = "".join(f'<li><a href="https://mukmap.kr/region/{quote("일본/" + r)}">{E(r)} 유튜버 맛집</a></li>' for r in sorted({x["city"] for x in cs if x.get("city")}) if ok("https://mukmap.kr/region/" + quote("일본/" + r)))
        yl = "".join(f'<li><a href="https://mukmap.kr/youtuber/{quote(y)}">{E(y)}가 다녀간 맛집</a></li>' for y in sorted({y for x in cs for y in x["yt"] if y}) if ok("https://mukmap.kr/youtuber/" + quote(y)))
        extra = (f"<h3>지역별로 보기</h3><ul>{rl}</ul>" if rl else "") + (f"<h3>유튜버별로 보기</h3><ul>{yl}</ul>" if yl else "")
        parts.append(f'<details class="more" data-city="{city}"><summary>{CITYNAME[city]} 유튜버 맛집 전체 목록</summary>' + "".join(body) + extra + "</details>")
a, b = h.index("<!--food:start-->"), h.index("<!--food:end-->")
h = h[:a] + "<!--food:start-->" + "".join(parts) + h[b:]
open(idx, "w").write(h); print("static links", h.count("mukmap.kr/"))
