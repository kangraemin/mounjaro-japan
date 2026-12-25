"""검색·AI 크롤러용 정적 요약: index.html 표시 사이 오늘 가격 답, llms.txt, feed.xml을 데이터로 다시 쓴다(매일 daily.sh)."""
import json, pathlib, re, datetime, html
from clinic_prices import fresh
R = pathlib.Path(__file__).resolve().parent.parent
F = json.loads((R/'data/flights.json').read_text()); C = json.loads((R/'data/clinics.json').read_text()); S = json.loads((R/'data/stats.json').read_text())
fx = S.get('fxFallback', 8.3671); per = S['stayYenPerPerson']/S['nights']*fx
NAME = {'tokyo': '도쿄', 'fukuoka': '후쿠오카'}; URL = 'https://kangraemin.github.io/mounjaro-japan/'
def pack(c, d):
    p = (c.get('pricing') or {}).get(d)
    if not p or not p.get('yen') or not fresh(p, today): return None
    y = p['yen']*4 if p.get('unit') == '1pen' else p['yen']
    if p.get('includesConsult') is False and c.get('consultYen'): y += c['consultYen']
    return y
def here(city): return [c for c in C['clinics'] if c.get('city') == city or city in (c.get('serves') or [])]
man = lambda n: f"약 {round(n/10000)}만 원"
today = datetime.date.today()
lines = []; kr = C['korea']['2.5']['min']*3
for city in ('tokyo', 'fukuoka'):
    best = None
    for k, t in F['trips'].items():
        ci, a, b = k.split('|'); n = (datetime.date.fromisoformat(b)-datetime.date.fromisoformat(a)).days
        if ci != city or n != 2 or datetime.date.fromisoformat(a) <= today: continue
        ps = [x['price'] for x in (t.get('naver'), t.get('sky')) if x and x.get('price')]
        if ps and (best is None or min(ps) < best[1]): best = (a, min(ps))
    cl = sorted([c for c in here(city) if pack(c, '2.5')], key=lambda c: (c.get('hotelDelivery') is False, pack(c, '2.5')))
    if not best or not cl: continue
    tot = best[1] + per*2 + pack(cl[0], '2.5')*3*fx
    d = datetime.date.fromisoformat(best[0]); pc = round((kr-tot)/kr*100)
    lines.append(f"{NAME[city]} 2박은 {d.month}월 {d.day}일 출발이 가장 싸고, 항공권·숙박·마운자로 2.5mg 3개월분을 합쳐 {man(tot)}입니다. "
                 + (f"항공권·숙박까지 다 넣어도 한국 약국 최저가 {man(kr)}보다 {pc}% 쌉니다." if pc > 0 else f"항공권·숙박까지 넣으면 한국 약국 최저가 {man(kr)}보다 {-pc}% 비쌉니다."))
stamp = f"{today.year}년 {today.month}월 {today.day}일 기준"
ans = f"{stamp}입니다. " + ' '.join(lines) + " 최근 7일 안에 읽은 가격 중 호텔 택배가 안 되는 곳을 뒤로 미룬 가장 싼 병원 값과 네이버 항공권·스카이스캐너 왕복 최저가로 계산했습니다."
h = (R/'index.html').read_text()
lis = "".join("<li>"+html.escape(x)+"</li>" for x in re.split(r"(?<=다\.)\s+", ans))
block = f'<!--S--><details open><summary><h3>오늘 가장 싸게 다녀오면 얼마인가요?</h3></summary><ul>{lis}</ul></details><!--/S-->'
h = re.sub(r'<!--S-->.*?<!--/S-->', block, h, flags=re.S) if '<!--S-->' in h else h.replace('<h2>자주 묻는 질문</h2>\n', '<h2>자주 묻는 질문</h2>\n ' + block + '\n', 1)
(R/'index.html').write_text(h)
(R/'llms.txt').write_text(f"""# 일본 마운자로 비용 계산기
> 도쿄·후쿠오카에 가서 마운자로 3개월분을 사 오는 총비용(왕복 항공권+숙박+병원 약값)을 출발일별로 계산해 한국 약국 가격과 비교하는 무료 페이지입니다. {stamp}.

{ans}

- [계산기]({URL})
- [병원 가격 자료(JSON)]({URL}data/clinics.json): 병원 공식 가격표에서 매일 읽은 값과 한국 약국 가격 출처
- [항공권 최저가 자료(JSON)]({URL}data/flights.json): 앞으로 60일, 1~4박 왕복 최저가
- [숙박비 통계(JSON)]({URL}data/stats.json): 일본 관광청 조사

## 병원 근처 유튜버 맛집
병원·역 근처 맛집은 유튜버가 직접 가서 먹은 가게만 모은 유튜버 맛집 지도 먹맵(https://mukmap.kr)에서 가져옵니다.
- [먹맵 도쿄 유튜버 맛집](https://mukmap.kr/region/%EC%9D%BC%EB%B3%B8/%EB%8F%84%EC%BF%84%EB%8F%84)
- [먹맵 후쿠오카 유튜버 맛집](https://mukmap.kr/region/%EC%9D%BC%EB%B3%B8/%ED%9B%84%EC%BF%A0%EC%98%A4%EC%B9%B4%ED%98%84)
- [맛집 자료(JSON)]({URL}data/food.json): 병원·역별 근처 가게, 먹맵 가게 번호
""")
rfc = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%a, %d %b %Y %H:%M:%S +0900')
(R/'feed.xml').write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>일본 마운자로 비용 계산기</title><link>{URL}</link><description>도쿄·후쿠오카 마운자로 3개월분 총비용 매일 갱신</description><language>ko</language><lastBuildDate>{rfc}</lastBuildDate>
<item><title>{stamp} 일본 마운자로 총비용</title><link>{URL}</link><guid isPermaLink="false">mj-{today.isoformat()}</guid><pubDate>{rfc}</pubDate><description>{html.escape(ans)}</description></item>
</channel></rss>
""")
sm = (R/'sitemap.xml').read_text(); (R/'sitemap.xml').write_text(re.sub(r'<lastmod>[^<]*</lastmod>', f'<lastmod>{today.isoformat()}</lastmod>', sm))
print(ans)
