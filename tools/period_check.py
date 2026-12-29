# -*- coding: utf-8 -*-
"""
배포 전 기간·숫자 자동 점검 (2026-12-23)
  python tools/period_check.py            ← 저장소 폴더(index.html, content/)를 점검
  python tools/period_check.py <폴더>     ← 다른 폴더(예: 옛 버전)를 점검
문제가 0건이면 끝에 "통과"를 찍고 0으로 끝난다. 1건이라도 있으면 목록을 찍고 1로 끝난다.

무엇을 보나
  [공통] 모든 화면: NaN·undefined·Infinity·빈 숫자칸
  [공통] 합계 줄 = 아래 칸들의 합 (전체 탭 구간별 상세)
  [공통] 퍼널: 업종 6 × 월간 5 · 주간 4 기간, 단계마다 시작일이 다르면 안 됨
  [P01~P12] 12/23 전수검사에서 나온 12건이 다시 생기지 않는지 하나씩 본다
  [P13] 덜 모인 자료 — 자료마다 마지막 날이 지난주 끝까지 왔는지, 업종 방문 마지막 주가 갑자기 작지 않은지
  [P14] 광고비가 아직 없는 주를 0으로 더하거나 상담으로 나누지 않는지 (광고 카드·퍼널 기준 날짜)
화면을 실제로 띄워(크롬, playwright) 사람이 보는 글자를 읽어 판단한다.
"""
import sys, os, re, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..'))
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
H.log_message = lambda *a: None
class Srv(http.server.ThreadingHTTPServer):
    def handle_error(self, *a): pass          # 브라우저가 끊은 연결은 조용히 넘긴다
srv = Srv(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}'

F = []                                         # 찾은 문제 [(규칙, 어디, 내용)]
def bad(rule, where, msg): F.append((rule, where, msg))
N = lambda s: int(s.replace(',', ''))
def md2(s):                                    # '12/6' → (12,6)
    m, d = s.split('/'); return (int(m), int(d))

STATES = [('주간요약>채널', "WK_SUB='ch';go('day')"), ('주간요약>업종', "WK_SUB='biz';go('day')"),
          ('주간요약>14일', "WK_SUB='d14';go('day')"), ('주간요약>월 리포트', "WK_SUB='rep';go('day')"),
          ('전체', "go('all')"), ('상담인입', "go('consult')"),
          ('광고>종합', "AD_VIEW='sum';KW_TAB='cv';go('ad')"), ('광고>종합(키워드 클릭 순)', "AD_VIEW='sum';KW_TAB='clk';go('ad')"),
          ('광고>채널별 상세', "AD_VIEW='ch';go('ad')"), ('콘텐츠', "go('content')"),
          ('공홈GA>지금', "GA_SUB='now';go('ga')"), ('공홈GA>페이지 속 행동', "GA_SUB='sec';go('ga')"),
          ('공홈GA>퍼널', "GA_SUB='fn';go('ga')")]

JUNK = re.compile(r'NaN|undefined|Infinity|\bnull\b|\[object')

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1400, 'height': 900})
    jserr = []; pg.on('pageerror', lambda e: jserr.append(str(e)))
    pg.goto(URL + '/index.html', wait_until='networkidle')
    T = {}
    for name, js in STATES:
        try: pg.evaluate(js); pg.wait_for_timeout(200)
        except Exception as e: bad('공통', name, '화면을 못 그림: ' + str(e)[:120]); continue
        T[name] = pg.inner_text('#app')
    G = pg.evaluate("""() => ({
        gsecLast: typeof GSEC!=='undefined' ? GSEC.last : null,
        nW: D.W.length,
        hasTfMon: typeof TFM_MON!=='undefined',
        fnBz: typeof FN_BZ!=='undefined' ? Object.keys(FN_BZ) : [],
        wkEnd: ymd(D.W[D.li] + 6),
        fresh: Object.fromEntries(Object.entries(D.F||{}).map(([k,v]) => [k, v.last])),
        adMiss: typeof adMissTx==='function' ? adMissTx() : '',
        adOk: typeof adWkOk==='function' ? adWkOk(D.li) : true,
        adOkEnd: ymd(D.W[D.li - 1] + 6),
        visEnd: (typeof GSEC!=='undefined' && GSEC.visW) ? ymd(GSEC.visW[GSEC.visW.length-1] + 6) : null,
        /* 업종 페이지: GSEC 사람 수 ÷ 페이지 현황 방문자, 마지막 주와 그 앞 3주 */
        ratio: (() => { if (typeof GSEC==='undefined') return {}; const M={'study-cafe':'스터디카페','pingpong':'탁구장'}, o={}, W=GSEC.weeks;
          for (const k in M){ const g=GSEC.pg[k], c=D.G.cards[M[k]]; if(!g||!c) continue;
            o[k]=[]; for(let j=W.length-4;j<W.length;j++){ const di=D.W.indexOf(W[j]); o[k].push(di>=0 && c.pv[di] ? g.uu[j]/c.pv[di] : null); } }
          return o; })() })""")

    # ── [공통] 퍼널 업종×기간 전부 ──
    combos = [('m', n) for n in (1, 3, 6, 12, 0)] + [('w', n) for n in (1, 4, 12, 0)]
    for bz in G['fnBz']:
        for u, n in combos:
            txt = pg.evaluate("""([bz,u,n]) => { GA_SUB='fn'; TAB='ga';
                PER.fn.bz=bz; PER.fn.u=u; PER.fn.n = n || perLen('fn'); PER.fn.e=null; PER.fn.cmp=false;
                render(); return document.getElementById('app').innerText; }""", [bz, u, n])
            where = f'공홈GA>퍼널 {bz} {"월" if u=="m" else "주"}{n or "전체"}'
            if JUNK.search(txt): bad('공통', where, '이상한 값: ' + JUNK.search(txt).group())
            # 단계 꼬리글의 시작일이 화면 기준 시작일과 다르면 기간이 섞인 것
            starts = set(re.findall(r'(\d{1,2}/\d{1,2})~\d{1,2}/\d{1,2}주만', txt))
            head = re.search(r'(\d{1,2}/\d{1,2})~\d{1,2}/\d{1,2} 기준', txt)
            if starts and (not head or starts != {head.group(1)}):
                bad('공통', where, f'단계마다 시작일이 다름: 단계 {sorted(starts)} / 화면 기준 {head.group(1) if head else "없음"}')
    pg.evaluate("PER.fn.bz='전체';PER.fn.u='m';PER.fn.n=6;PER.fn.e=null;GA_SUB='fn';TAB='ga';render()")
    T['공홈GA>퍼널'] = pg.inner_text('#app')

    # 콘텐츠 대시보드
    pg.goto(URL + '/content/index.html', wait_until='networkidle'); pg.wait_for_timeout(400)
    pg.click('button.tab[data-p=perf]'); pg.wait_for_timeout(400)
    T['콘텐츠 대시보드>상담인입 성과'] = pg.inner_text('body')
    b.close()
for e in jserr: bad('공통', '스크립트', '오류: ' + e[:150])

# ── [공통] 이상한 값 ──
for k, t in T.items():
    m = JUNK.search(t)
    if m: bad('공통', k, f'이상한 값 "{m.group()}": …{t[max(0,m.start()-30):m.end()+10]}…')

# ── [공통] 합계 줄 = 구간 줄의 합 (전체 탭) ──
t = T.get('전체', '')
rows = [r.split('\t') for r in t.split('\n') if '\t' in r]
hdr = next((r for r in rows if r[0] == '구간'), None)
if hdr:
    tot = next((r for r in rows if r[0].startswith('합계')), None)
    parts = [r for r in rows if re.match(r'\d+년 \d+월', r[0])]
    for c in range(1, len(hdr)):
        tv = re.match(r'[\d,]+', tot[c]) if tot and c < len(tot) else None
        vals = [re.match(r'[\d,]+', r[c]) for r in parts if c < len(r)]
        if tv and all(v or r[c] in ('–', '—') for v, r in zip(vals, parts)):
            s = sum(N(v.group()) for v in vals if v)
            if s != N(tv.group()): bad('공통', '전체>구간별 상세', f'{hdr[c]} 합계 {tv.group()} ≠ 구간 합 {s:,}')

# ── P01 페이지 속 행동: 화면 기간 끝 ≤ 버튼·방문 자료 끝(GSEC.last) ──
t = T.get('공홈GA>페이지 속 행동', '')
if G['gsecLast']:
    ly, lm, ld = map(int, G['gsecLast'].split('-'))
    ends = {e for _, e in re.findall(r'(\d{1,2}/\d{1,2}) ~ (\d{1,2}/\d{1,2})', t)}
    for e in ends:
        if md2(e) > (lm, ld): bad('P01', '공홈GA>페이지 속 행동', f'화면은 {e}까지라 적었지만 방문·버튼 자료는 {lm}/{ld}까지 — 기간이 섞임')

# ── P02 콘텐츠 성과 카드: 전환%에 분자(상담 N)가 같이 있고, 누적엔 시작달 ──
t = T['콘텐츠 대시보드>상담인입 성과']
for m in re.finditer(r'유입 ([\d,]+)( → 상담 ([\d,]+))? · 전환 ([\d.]+)%', t):
    if not m.group(2): bad('P02', '콘텐츠>상담인입 성과', f'"유입 {m.group(1)} · 전환 {m.group(4)}%" — 상담 수가 안 보여 기간을 못 맞춰봄')
    elif abs(N(m.group(3)) / N(m.group(1)) * 100 - float(m.group(4))) > 0.06:
        bad('P02', '콘텐츠>상담인입 성과', f'상담 {m.group(3)} ÷ 유입 {m.group(1)} ≠ {m.group(4)}%')
for m in re.finditer(r'누적 ([\d,]+)건(?! \d\d\.\d\d~)', t):
    nxt = t[m.end():m.end()+60].split('누적')[0]     # 다음 '누적'(다른 숫자) 앞까지만
    if '유입' in nxt:                            # 바로 밑에 기간 유입·전환이 붙은 카드만
        bad('P02', '콘텐츠>상담인입 성과', f'"누적 {m.group(1)}건"에 시작달이 없음 — 바로 밑 기간 숫자와 섞여 보임')

# ── P03 키워드: 두 탭이 같은 기간 고르개를 써야 함 ──
a, c = T.get('광고>종합', ''), T.get('광고>종합(키워드 클릭 순)', '')
if '탭마다 집계 기간이 다릅니다' in a: bad('P03', '광고>네이버 키워드', '"탭마다 집계 기간이 다릅니다" — 상담인입 순·클릭 순 기간이 따로 놂')
pa = re.search(r'※ 기간 ([^·\n]+)', a); pc = re.search(r'※ 기간 ([^·\n]+)', c)
lab = re.search(r'클릭 순 ([^\n]+)', a)
if lab and lab.group(1).strip() != '기간 선택' and pa and lab.group(1).strip() not in pa.group(1):
    bad('P03', '광고>네이버 키워드', f'클릭 순은 "{lab.group(1).strip()}" 고정, 상담인입 순은 "{pa.group(1).strip()}"')
if pa and pc and pa.group(1).split('주')[0] != pc.group(1).split('주')[0]:
    bad('P03', '광고>네이버 키워드', f'두 탭 기간 주석이 다름: {pa.group(1).strip()} / {pc.group(1).strip()}')

# ── P04 퍼널 달별 표: 폼 칸은 1일~말일 달 단위 자료여야 함 ──
t = T.get('공홈GA>퍼널', '')
fr = re.search(r'\n폼 시작\t([^\n]+)', t); hd = re.search(r'\n단계\t([^\n]+)', t)
if fr and hd:
    cols = hd.group(1).split('\t'); vals = fr.group(1).split('\t')
    filled = [cl for cl, v in zip(cols, vals) if re.match(r'[\d,]+$', v)]
    if filled and not G['hasTfMon']:
        bad('P04', '공홈GA>퍼널>달별 표', f'폼 칸 {filled[0]}은 주 단위 합(8/3~)인데 다른 줄은 1일부터 — 달 단위 폼 자료(TFM_MON)가 없음')

# ── P05 전체 탭: 늦게 시작한 숫자(이어진 상담, 12/7~)가 기간 합계에 섞이면 안 됨 ──
t = T.get('전체', '')
if hdr and '이어진 상담' in hdr:
    c = hdr.index('이어진 상담'); tot = next((r for r in rows if r[0].startswith('합계')), None)
    m = re.search(r'합계 (\d{4})-(\d\d)-(\d\d)', tot[0]) if tot else None
    if m and (int(m.group(2)), int(m.group(3))) < (12, 7) and re.match(r'[\d,]+$', tot[c]):
        bad('P05', '전체>구간별 상세', f'이어진 상담 합계 {tot[c]}은 12/7부터 센 값인데 {m.group(2)}/{m.group(3)}부터 기간 합계에 들어감')
    for r in rows:
        if re.match(r'26년 12월', r[0]) and c < len(r) and re.match(r'[\d,]+$', r[c]):
            bad('P05', '전체>구간별 상세', f'12월 줄 이어진 상담 {r[c]} — 12/7부터라 달 전체가 아님')
if re.search(r'이어진 상담\n[^\n]*\n[\d,]+건\n', t):
    bad('P05', '전체>이어진 상담 카드', '숫자 옆에 집계 기간(12/7~)이 없음')

# ── P06 월 리포트: 리포트 달 이후 열이 없어야 하고, 광고 기록 없는 달은 0이 아니라 — ──
t = T.get('주간요약>월 리포트', '')
rm = re.search(r'(\d+)월 리포트', T.get('주간요약>채널', '') + t)
if rm:
    rmon = int(rm.group(1))
    for row in re.findall(r'\n(월|지표)\t([^\n]+)', t):
        last = row[1].split('\t')[-1]
        if last.endswith('월') and int(last[:-1].split('.')[-1]) != rmon:   # '11월' 또는 '26.11월'
            bad('P06', '월 리포트>월별 표', f'{rmon}월 리포트인데 마지막 열이 {last} (덜 끝난 달이 섞임)')
if re.search(r'\n광고비\t[^\n]*\b0\.0만|\nCTR\t[^\n]*\b0\.00%', t): bad('P06', '월 리포트>광고 월별 표', '광고 기록이 없는 달이 0.0만·0.00%로 찍힘 (— 이어야 함)')

# ── P07 같은 이름 숫자: 리포트 방문 = 퍼널 달별 표 방문 ──
t = T.get('주간요약>월 리포트', ''); f = T.get('공홈GA>퍼널', '')
rv = re.search(r'(?:홈페이지 방문|공홈 방문)[^\n]*\n(?:[^\n\d]*\n)?([\d,]+)\n', t)
fh = re.search(r'\n단계\t([^\n]+)', f); fv = re.search(r'\n공홈 방문\t([^\n]+)', f)
if rv and fh and fv and rm:
    col = f'26.{rmon:02d}'; cols = fh.group(1).split('\t')
    if col in cols:
        v2 = fv.group(1).split('\t')[cols.index(col)]
        if N(rv.group(1)) != N(v2): bad('P07', '월 리포트 ↔ 퍼널', f'{rmon}월 방문이 리포트 {rv.group(1)} / 퍼널 {v2} — 같은 이름 다른 숫자')

# ── P08 같은 화면에 같은 이름 다른 숫자: "상담 CPA" ──
t = T.get('주간요약>월 리포트', '')
cpa = set(re.findall(r'\n상담 CPA\n([\d,]+)', t)) | set(re.findall(r'\n상담 CPA\t[^\n]*?([\d,]{5,})\n', t))
kpi = re.search(r'\n상담 CPA\n([\d,]+)', t)
if kpi and re.search(r'광고 상담|광고 매체|매체\t', t) and '1건당 광고비' not in t:
    bad('P08', '월 리포트', f'"상담 CPA" {kpi.group(1)}은 전체 상담으로 나눈 값 — 광고 상담 CPA와 이름이 같음')

# ── P09 상담인입: 위 카드 상담희망 = 아래 표 총합계 상담희망 ──
t = T.get('상담인입', '')
h = next((r.split('\t') for r in t.split('\n') if r.startswith('업종\t')), None)
tr = next((r.split('\t') for r in t.split('\n') if r.startswith('총합계\t')), None)
cards = re.findall(r'\n상담희망\n([\d,]+)', t)
if h and tr:
    ci = next(i for i, x in enumerate(h) if x.startswith('상담희망'))
    tv = re.match(r'[\d,]+', tr[ci]).group()
    card = re.search(r'\n상담희망\n(?:[\d,]+ → )*([\d,]+)\n', t)   # 맨 앞 '전체' 카드의 마지막 주
    if card and N(card.group(1)) != N(tv):
        bad('P09', '상담인입', f'위 카드 상담희망 {card.group(1)} / 아래 표 총합계 {tv}')

# ── P10 페이지 속 행동: 이름 없는 "상담 N건"이 여러 숫자 ──
t = T.get('공홈GA>페이지 속 행동', '').split('탁구장 —')[0]
cnt = {N(x) for x in re.findall(r'상담[^\n\d]{0,30}?\n?([\d,]+)건', t)}
if len(cnt) > 1: bad('P10', '공홈GA>페이지 속 행동', f'"상담 ~건"이 {sorted(cnt)} 여러 숫자 — 무엇을 센 건지 이름이 같음')

# ── P11 자연유입 기준이 12/7주에 바뀜: 걸친 비교엔 꼬리표 ──
t = T.get('주간요약>채널', '')
sec = t.split('최근 3주 채널별 요약')[1] if '최근 3주 채널별 요약' in t else ''
weeks = re.findall(r'(\d{1,2}/\d{1,2})주', sec.split('\n')[1] if sec else '')
nat = re.search(r'\n자연유입\n([^\t]*)\t', sec)       # 자연유입 줄 이름칸(꼬리표 포함)
if nat and any(md2(w) < (12, 7) for w in weeks) and any(md2(w) >= (12, 7) for w in weeks) and '옛 기준' not in nat.group(1):
    bad('P11', '주간요약>최근 3주 채널 표', f'자연유입이 {weeks[0]}주~{weeks[-1]}주를 견주는데 12/7주 기준 변경 안내가 없음')

# ── P12 "N주 전체" 글자 = 실제 주 수 ──
for k in ('광고>채널별 상세', '광고>종합'):
    for n in re.findall(r'(\d+)주 전체', T.get(k, '')):
        if int(n) != G['nW']: bad('P12', k, f'"{n}주 전체" 버튼인데 실제는 {G["nW"]}주')

# ── P13 덜 모인 자료: 모든 자료가 지난주 마지막 날까지 차 있어야 하고, 마지막 주가 갑자기 작으면 안 됨 ──
we = G['wkEnd']
for k, v in G['fresh'].items():
    if v and v < we: bad('P13', '자료 신선도', f'{k} 자료가 {v}까지 — 지난주 끝({we})보다 앞이라 마지막 주가 덜 모임')
if G['gsecLast'] and G['gsecLast'] < we:
    bad('P13', '자료 신선도', f'페이지 속 행동·업종 퍼널(GSEC) 자료가 {G["gsecLast"]}까지 — 지난주 끝({we})보다 앞')
if G['visEnd'] and G['visEnd'] < we:
    bad('P13', '자료 신선도', f'퍼널 공홈 방문(GSEC.vis) 마지막 주가 {G["visEnd"]}에 끝남 — 지난주 끝({we})보다 앞')
for k, r in G['ratio'].items():
    prev = [x for x in r[:-1] if x]
    if r[-1] and prev and r[-1] < 0.8 * sorted(prev)[len(prev)//2]:
        bad('P13', '공홈GA>업종 방문', f'{k} 마지막 주 GSEC/페이지 현황 비율 {r[-1]:.2f} — 앞 주들({", ".join(f"{x:.2f}" for x in prev)})보다 확 작아 덜 모인 주로 보임')

# ── P14 광고비가 아직 없는 주: 0으로 보이거나 상담으로 나누면 안 됨 ──
if G['adMiss']:
    t = T.get('광고>종합', '')
    for ch in G['adMiss'].split('·'):
        m = re.search(ch + r'\n[\d,]+건\n([^\n]*)', t)
        if m and '아직 없음' not in m.group(1): bad('P14', '광고>종합', f'{ch} 광고비가 아직 없는데 카드가 "{m.group(1)[:30]}"')
    if re.search(r'총 광고비\n[^\n]*\n[^\n]*광고 상담 CPA [\d,]+', t): bad('P14', '광고>종합', '광고비가 덜 찬 주인데 광고 상담 CPA 숫자가 나옴')
if not G['adOk']:
    for k in ('공홈GA>퍼널',):
        for e in re.findall(r'\d{1,2}/\d{1,2}~(\d{1,2}/\d{1,2}) 기준', T.get(k, '')):
            em, ed = md2(e); ym = G['adOkEnd'].split('-')
            if (em, ed) > (int(ym[1]), int(ym[2])): bad('P14', k, f'퍼널 기준이 {e}까지인데 광고 자료는 {G["adOkEnd"]}까지만 다 있음 — 광고비 없는 주의 상담까지 나눔')

print(f'점검 폴더: {ROOT}')
if not F:
    print('통과 — 문제 0건'); sys.exit(0)
for r, w, m in sorted(F): print(f'[{r}] {w} : {m}')
print(f'문제 {len(F)}건 · 규칙 {len({r for r,_,_ in F})}개'); sys.exit(1)
