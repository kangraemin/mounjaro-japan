# 일본 마운자로 비용 계산

- 페이지: https://kangraemin.github.io/mounjaro-japan/
- 도쿄·후쿠오카에 다녀오는 총비용(항공권 최저가, 숙박 통계, 약값 3개월분, 배송비)과 한국 약국 가격을 비교한다.
- 항공권: `scripts/collect.py`가 실제 맥 Chrome으로 네이버 항공권·스카이스캐너 왕복 최저가를 읽어 `data/flights.json`에 쌓는다.
- 매일 03:30 launchd `com.ram.mounjaro-japan` → `scripts/daily.sh`(앞으로 21일 출발, 2·3박) → 커밋·푸시.
- 병원 가격: `data/clinics.json`(공식 가격표, 손으로 확인). 숙박·식비: `data/stats.json`(일본 관광청 소비동향조사).
- 가격 정보만 모은다. 병원 제휴·예약 대행·효과 안내를 하지 않는다(약사법 광고 금지, 의료법 알선 금지).
