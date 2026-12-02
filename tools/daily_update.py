"""'전체' 탭용 일별 상담인입(DAILY) 생성 → index.html 주입 → 기존 수치와 대조.

사용 (저장소 루트에서):
    python tools/daily_update.py "<중요시트 xlsx>" "<2026 교체 상담 인입 관리대장 - 신청.csv>"

  - xlsx 첫 시트(Tableau_전환)와 교체(픽코) 관리대장에서 일별 집계를 만들어
    index.html 의 `const DAILY = ...;` 한 줄을 교체한다(없으면 SNAP.TST 줄 다음에 넣는다).
  - 주입 후 SNAP(2026 주차)·MON(월별) 수치와 대조해 차이를 출력한다.
    차이가 나면 규칙이 바뀌었거나 원본 시점이 다른 것이므로 확인 후 배포한다.
  - 개인정보(이메일·연락처·매장명)는 필터에만 쓰고 결과에 남기지 않는다.

집계 규칙 (대시보드 주간 스냅샷과 동일하게 맞춤. 2026 주차·2025/10~ 월별 전수 대조로 검증):
  - 중복 TRUE 제외 / 테스트 = 이메일 공란·@ohrae.biz·@zeroeyes.com
  - 채널: utm_source 공란 = 자연 / naver·naverblog·naver_*(2024 옛 표기) = 네이버
          (단 medium officialblog·blog = 공식블로그, cafe = 네이버카페, naverviral = 체험단)
          google·google,google = 구글 / carrot = 당근 / 그 외 = 기타
          (2023년 home_* = 홈페이지 내부 버튼 utm 은 채널 판정 불가라 기타)
  - 업종: 업종 대분류. 9개 업종 외 값(공란·미정 등) = 기타
  - 0.7↑ = 상담결과 {0.7, 0.7_CRM, 1.0_CRM, 1} / 상담희망 hy = '네, 희망합니다' / ha = 네 + 빠른상담
  - 픽코교체: 매장명에 한글 없음·'테스트/test' 제외, 매장명+연락처 중복 제외,
              utm_source 공란 = 자연, 그 외 = 기타, 업종 = 스카독서실, 0.7·상담희망 미집계
"""
import sys, csv, re, json, datetime, collections, os
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'index.html')
EPOCH = datetime.date(1899, 12, 30)
O7 = {'0.7', '0.7_crm', '1.0_crm', '1', '1.0'}
BIZ = {'스카독서실', '탁구장', '체육시설', '공유오피스', '공간예약', '공공시설', '여가시설', '요식업', '학원', '기타'}
S = lambda v: '' if v is None else str(v).strip()


def asd(v):
    if isinstance(v, datetime.datetime): return v.date()
    if isinstance(v, datetime.date): return v
    if isinstance(v, str):
        for f in ('%Y-%m-%d', '%Y.%m.%d', '%Y/%m/%d'):
            try: return datetime.datetime.strptime(v.strip()[:10], f).date()
            except ValueError: pass
    return None


def chan(src, med):
    s, m = src.lower(), med.lower()
    if s == '': return '자연'
    # 2023~2024 옛 표기(naver_mobile·naver_pc·naver_m·naver_sa·naver_da, google,google)는 같은 매체로 본다.
    # 2025년 이후 원본엔 없어 주간 스냅샷 수치에는 영향이 없다. home_*(홈페이지 내부 버튼)는 기타로 둔다.
    if s.startswith('naver_'): return '네이버'
    if s == 'google,google': return '구글'
    if s in ('naver', 'naverblog'):
        if m in ('officialblog', 'blog'): return '공식블로그'
        if m == 'cafe': return '네이버카페'
        if m == 'naverviral': return '체험단'
        return '네이버'
    if s == 'google': return '구글'
    if s == 'carrot': return '당근'
    return '기타'


def build(xlsx, pico):
    recs = []  # (date, ch, bz, fm, o7, hy, ha)
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    it = wb[wb.sheetnames[0]].iter_rows(values_only=True)
    next(it)
    for r in it:
        d = asd(r[0])
        if not d or S(r[17]).lower() == 'true': continue
        em = S(r[6]).lower()
        if em == '' or em.endswith('@ohrae.biz') or em.endswith('@zeroeyes.com'): continue
        fm = S(r[1]); bz = S(r[15]); bz = bz if bz in BIZ else '기타'
        hy = S(r[8]) == '네, 희망합니다'
        recs.append((d, chan(S(r[9]), S(r[10])), bz, fm, S(r[16]).lower() in O7, hy, hy or fm == '빠른상담'))

    hang = re.compile('[가-힣]'); seen = set()
    for r in csv.DictReader(open(pico, encoding='utf-8-sig')):
        m = re.match(r'\s*(\d{4})\.\s*(\d+)\.\s*(\d+)', r.get('접수시각') or '')
        name = (r.get('매장명') or '').strip()
        if not m or not hang.search(name) or re.search('테스트|test', name, re.I): continue
        key = (name, re.sub(r'\D', '', r.get('연락처') or ''))
        if key in seen: continue
        seen.add(key)
        src = (r.get('utm_source') or '').strip()
        recs.append((datetime.date(int(m[1]), int(m[2]), int(m[3])), '자연' if src == '' else '기타',
                     '스카독서실', '픽코교체', False, False, False))

    d0 = min(x[0] for x in recs); d1 = max(x[0] for x in recs); n = (d1 - d0).days + 1
    z = lambda: [0] * n
    O = dict(d0=(d0 - EPOCH).days, n=n, gen=datetime.date.today().isoformat(),
             tot=z(), o7=z(), hy=z(), ha=z(), ch={}, bz={}, fm={})
    for d, ch, bz, fm, o7, hy, ha in recs:
        i = (d - d0).days
        O['tot'][i] += 1; O['o7'][i] += o7; O['hy'][i] += hy; O['ha'][i] += ha
        for k, v in (('ch', ch), ('bz', bz), ('fm', fm)):
            O[k].setdefault(v, z())[i] += 1
    return O, d0, d1


def inject(O):
    lines = open(HTML, encoding='utf-8').read().split('\n')
    new = 'const DAILY = ' + json.dumps(O, ensure_ascii=False, separators=(',', ':')) + ';'
    at = next((i for i, l in enumerate(lines) if l.startswith('const DAILY = ')), None)
    if at is None:
        at = next(i for i, l in enumerate(lines) if l.startswith('SNAP.TST = ')) + 1
        lines.insert(at, new)
    else:
        lines[at] = new
    open(HTML, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    return lines


def verify(O, lines):
    grab = lambda pre: json.loads(next(l for l in lines if l.startswith(pre))[len(pre):].rstrip().rstrip(';'))
    SNAP = grab('const SNAP = '); MON = grab('const MON = ')
    day = lambda i: EPOCH + datetime.timedelta(O['d0'] + i)
    def roll(keyf):
        R = collections.defaultdict(collections.Counter)
        for i in range(O['n']):
            c = R[keyf(day(i))]
            for m in ('tot', 'o7', 'hy', 'ha'): c[m] += O[m][i]
            for g in ('ch', 'bz', 'fm'):
                for name, arr in O[g].items(): c[g + ':' + name] += arr[i]
        return R
    bad = 0
    Wk = roll(lambda d: (d - EPOCH).days - d.weekday()); C = SNAP['C']
    for i, w in enumerate(SNAP['W']):
        ref = {m: C[m][i] for m in ('tot', 'o7', 'hy', 'ha')}
        for g in ('ch', 'bz', 'fm'):
            for name, arr in C[g].items(): ref[g + ':' + name] = arr[i]
        diff = {k: (Wk[w][k], v) for k, v in ref.items() if Wk[w][k] != v}
        if diff: bad += 1; print('  주차', (EPOCH + datetime.timedelta(w)).isoformat(), '(일별, 스냅샷)', diff)
    Mo = roll(lambda d: d.strftime('%Y-%m'))
    for k, m in MON.items():
        ref = {x: m[x] for x in ('tot', 'o7', 'hy', 'ha')}
        for g in ('ch', 'bz', 'fm'):
            for name, v in m.get(g, {}).items(): ref[g + ':' + name] = v
        diff = {x: (Mo[k][x], v) for x, v in ref.items() if Mo[k][x] != v}
        if diff: bad += 1; print('  월', k, '(일별, 스냅샷)', diff)
    print('대조 완료: 차이', bad, '건 (0.7↑는 영업 입력 시점 차이로 최근 주차가 1~2건 다를 수 있음)')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    O, d0, d1 = build(sys.argv[1], sys.argv[2])
    lines = inject(O)
    print(f'DAILY 주입: {d0} ~ {d1} ({O["n"]}일, 상담 {sum(O["tot"]):,}건)')
    verify(O, lines)
