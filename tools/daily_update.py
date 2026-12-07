"""'전체' 탭용 일별 상담인입(DAILY) 생성 → index.html 주입 → 기존 수치와 대조.

사용 (저장소 루트에서):
    python tools/daily_update.py "<중요시트 xlsx>" "<2026 교체 상담 인입 관리대장 - 신청.csv>"
    (선택) --conv-from-sheet=<서비스계정 키.json> : Tableau_전환 만 구글 시트에서 바로 읽음 (광고는 xlsx)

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


def conv_rows_from_sheet(key_path):
    """Tableau_전환 을 엑셀 대신 구글 시트(26_2 태블로 연결 데이터)에서 바로 읽는다 (--conv-from-sheet).
    landing(20번째 열)이 추가된 뒤 엑셀을 다시 받지 않아도 되게. 서비스 계정 키가 있어야 한다."""
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build as gbuild
    svc = gbuild('sheets', 'v4', credentials=Credentials.from_service_account_file(
        key_path, scopes=['https://www.googleapis.com/auth/spreadsheets.readonly']), cache_discovery=False)
    vals = svc.spreadsheets().values().get(spreadsheetId='1l47MsVoGdimKzidYMDNVIxS7h4ecz1yPeyXqYULh9Pw',
                                           range="'Tableau_전환'!A1:T").execute().get('values', [])
    return [tuple(r + [None] * (20 - len(r))) for r in vals]


def build(wb, pico, kwconv, conv_rows=None):
    """kwconv: 네이버 SA·브랜드검색 상담을 (날짜, utm_term, 상담희망, 0.7↑)로 모아 키워드 표(KWD)에 쓴다."""
    recs = []  # (date, ch, bz, fm, o7, hy, ha, carry, landing 있음)
    it = iter(conv_rows) if conv_rows is not None else wb[wb.sheetnames[0]].iter_rows(values_only=True)
    next(it)
    for r in it:
        d = asd(r[0])
        if not d or S(r[17]).lower() == 'true': continue
        em = S(r[6]).lower()
        if em == '' or em.endswith('@ohrae.biz') or em.endswith('@zeroeyes.com'): continue
        fm = S(r[1]); bz = S(r[15]); bz = bz if bz in BIZ else '기타'
        hy = S(r[8]) == '네, 희망합니다'
        ch = chan(S(r[9]), S(r[10])); o7 = S(r[16]).lower() in O7
        # 20번째 열 landing (2026-12-07 관리대장에 추가). ' |carry:' = 다른 페이지에서 들어온 utm 을 이어 받은 상담
        land = S(r[19]) if len(r) > 19 else ''
        recs.append((d, ch, bz, fm, o7, hy, hy or fm == '빠른상담', '|carry:' in land, bool(land)))
        if ch == '네이버' and S(r[10]).lower() in ('search', 'bsa'):
            kwconv.append((d, S(r[12]), hy or fm == '빠른상담', o7, S(r[10]).lower(), S(r[11]), S(r[13])))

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
                     '스카독서실', '픽코교체', False, False, False, False, False))

    d0 = min(x[0] for x in recs); d1 = max(x[0] for x in recs); n = (d1 - d0).days + 1
    z = lambda: [0] * n
    O = dict(d0=(d0 - EPOCH).days, n=n, gen=datetime.date.today().isoformat(),
             tot=z(), o7=z(), hy=z(), ha=z(), ch={}, bz={}, fm={}, cr=z(), crch={})
    lands = [x[0] for x in recs if x[8]]
    O['lf'] = (min(lands) - EPOCH).days if lands else None   # landing 이 처음 기록된 날 (그 전은 carry 집계 불가)
    for d, ch, bz, fm, o7, hy, ha, cr, _ in recs:
        i = (d - d0).days
        O['tot'][i] += 1; O['o7'][i] += o7; O['hy'][i] += hy; O['ha'][i] += ha
        if cr:
            O['cr'][i] += 1; O['crch'].setdefault(ch, z())[i] += 1
        for k, v in (('ch', ch), ('bz', bz), ('fm', fm)):
            O[k].setdefault(v, z())[i] += 1
    return O, d0, d1


def build_kw(wb, kwconv):
    """네이버 SA 키워드 × 주차 (2026-01-05 주부터).
    상담 = 네이버(search·bsa) 상담을 utm_term 으로 센다 (구글 검색광고는 같은 키워드여도 넣지 않는다).
    광고 = Tableau_광고 네이버 search·브랜드검색 행을 (주차, 캠페인, 키워드)로 합친다.

    상담 분류 (utm_term 기준)
      · 등록 키워드  : 광고 시트에 있는 키워드 → k (광고 지표 붙음)
      · 확장 검색어  : 2026-12-02 이후 search 상담인데 등록 키워드가 아닌 값.
                       홈페이지가 빈 utm_term 을 n_query(실제 검색어)로 채운 것 → x
      · 검색어 미확인: utm_term 공란 (12/2 이전 확장 유입 대부분, 이후엔 복구 실패) → nk
      · 12/2 이전에 등록 키워드가 아닌 값은 옛 키워드일 수 있어 기존처럼 k 에 둔다
    확장 노출 = 광고 시트 키워드 '-' 행(등록 키워드 없이 잡힌 성과) → xa (캠페인별)
    결과: {w0, n, fix, k:{키워드:{a:{캠페인:[[주i,노출,클릭,광고비]]}, v:[[주i,상담,상담희망,0.7↑]]}},
           x:{검색어:{v:[...], g:[캠페인/광고그룹]}}, xc:{캠페인:[[주i,상담,..]]}, nk:[[주i,상담,..]], nkc:{캠페인:[[주i,상담,..]]}, xa:{캠페인:[[주i,노출,클릭,광고비]]}}"""
    W0 = datetime.date(2026, 1, 5); FIX = datetime.date(2026, 12, 2)
    wk = lambda d: (d - W0).days // 7
    tri = lambda: [0, 0, 0]
    ADW = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(tri)))
    XA = collections.defaultdict(lambda: collections.defaultdict(tri))
    last = 0
    ws = next(wb[n] for n in wb.sheetnames if n.endswith('광고'))
    # 같은 행(날짜·유형·캠페인·광고그룹·키워드·노출·클릭·비용)이 두 번 들어온 건 한 번만 센다.
    # 2026-10-05 네이버 223행이 2중 적재돼 10/5주 광고비가 39,535원 부풀었던 일이 있었음(네이버 키워드 보고서로 확인).
    seen_ad = set(); dup_ad = 0
    for r in ws.iter_rows(min_row=2, values_only=True):
        d = asd(r[0])
        if not d or d < W0 or S(r[1]).lower() != 'naver': continue
        ty = S(r[2]).lower()
        if not (ty == 'search' or ty.startswith('브랜드검색')): continue
        try: im, ck, co = int(r[6] or 0), int(r[7] or 0), int(r[8] or 0)
        except (TypeError, ValueError): continue
        rk = (d, ty, S(r[3]), S(r[4]), S(r[5]), im, ck, co)
        if rk in seen_ad and (im or ck or co): dup_ad += 1; continue
        seen_ad.add(rk)
        i = wk(d); last = max(last, i); kw = S(r[5])
        t = XA[S(r[3])][i] if kw in ('', '-') else ADW[kw][S(r[3])][i]
        t[0] += im; t[1] += ck; t[2] += co
    REG = set(ADW)
    V = collections.defaultdict(lambda: collections.defaultdict(tri))
    X = collections.defaultdict(lambda: collections.defaultdict(tri)); XG = collections.defaultdict(set)
    XC = collections.defaultdict(lambda: collections.defaultdict(tri))
    nk = collections.defaultdict(tri); nkc = collections.defaultdict(lambda: collections.defaultdict(tri))
    for d, term, ha, o7, med, cp, grp in kwconv:
        if d < W0: continue
        i = wk(d); last = max(last, i)
        if term in ('', '-', '(미기록)') or term.startswith('{'):
            ts = [nk[i], nkc[cp or '(캠페인 없음)'][i]]
        elif term in REG or med != 'search' or d < FIX:
            ts = [V[term][i]]
        else:
            ts = [X[term][i], XC[cp or '(캠페인 없음)'][i]]; XG[term].add(f'{cp}/{grp}' if grp else cp)
        for t in ts: t[0] += 1; t[1] += ha; t[2] += o7
    out = dict(w0=(W0 - EPOCH).days, n=last + 1, fix=(FIX - EPOCH).days, k={}, x={},
               nk=[[i] + v for i, v in sorted(nk.items())],
               nkc={cp: [[i] + v for i, v in sorted(m.items())] for cp, m in nkc.items()},
               xc={cp: [[i] + v for i, v in sorted(m.items())] for cp, m in XC.items()},
               xa={cp: [[i] + v for i, v in sorted(m.items()) if any(v)] for cp, m in XA.items()})
    for kw, vs in V.items():
        out['k'][kw] = dict(v=[[i] + v for i, v in sorted(vs.items())],
                            a={cp: [[i] + v for i, v in sorted(m.items()) if any(v)] for cp, m in ADW[kw].items()})
    for q, vs in X.items():
        out['x'][q] = dict(v=[[i] + v for i, v in sorted(vs.items())], g=sorted(XG[q]))
    print(f"  광고 시트 중복 행 제외: {dup_ad}행")
    return out


def put_line(lines, name, obj, after):
    new = f'const {name} = ' + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + ';'
    at = next((i for i, l in enumerate(lines) if l.startswith(f'const {name} = ')), None)
    if at is None:
        lines.insert(next(i for i, l in enumerate(lines) if l.startswith(after)) + 1, new)
    else:
        lines[at] = new


def inject(O, K):
    lines = open(HTML, encoding='utf-8').read().split('\n')
    put_line(lines, 'DAILY', O, 'SNAP.TST = ')
    put_line(lines, 'KWD', K, 'const DAILY = ')
    open(HTML, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    return lines


def verify(O, lines):
    grab = lambda pre: json.loads(next(l for l in lines if l.startswith(pre))[len(pre):].rstrip().rstrip(';'))
    SNAP = grab('const SNAP = '); MON = grab('const MON = ')
    day = lambda i: EPOCH + datetime.timedelta(O['d0'] + i)
    # 스냅샷이 아는 마지막 날까지만 비교 (원본이 더 최신이면 그 뒤는 비교 대상 아님)
    cut = datetime.date.fromisoformat(((SNAP.get('F') or {}).get('상담인입') or {}).get('last') or '2100-01-01')
    def roll(keyf):
        R = collections.defaultdict(collections.Counter)
        for i in range(O['n']):
            if day(i) > cut: break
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


def verify_kw(K, lines):
    """KWD 광고 지표를 SNAP.KW(최근 3주, 스냅샷의 네이버 키워드)와 대조"""
    SNAP = json.loads(next(l for l in lines if l.startswith('const SNAP = '))[13:].rstrip().rstrip(';'))
    bad = n = 0
    for w, rows in SNAP.get('KW', {}).items():
        i = (int(w) - K['w0']) // 7
        for cp, kw, im, ck, co in rows:
            if kw not in K['k']: continue
            n += 1
            got = next(([x[1], x[2], x[3]] for x in K['k'][kw]['a'].get(cp, []) if x[0] == i), [0, 0, 0])
            if got != [im, ck, co]: bad += 1; print('  키워드', w, cp, kw, '(KWD, 스냅샷)', got, [im, ck, co])
    print(f'키워드 광고 대조: {n}줄 중 차이 {bad}줄')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 2:
        print(__doc__); sys.exit(1)
    wb = openpyxl.load_workbook(args[0], read_only=True, data_only=True)
    conv = None
    for a in sys.argv[1:]:
        if a.startswith('--conv-from-sheet='):
            conv = conv_rows_from_sheet(a.split('=', 1)[1])
            print(f'Tableau_전환: 구글 시트에서 {len(conv) - 1:,}행 읽음 (landing 포함)')
    kwconv = []
    O, d0, d1 = build(wb, args[1], kwconv, conv)
    K = build_kw(wb, kwconv)
    lines = inject(O, K)
    print(f'DAILY 주입: {d0} ~ {d1} ({O["n"]}일, 상담 {sum(O["tot"]):,}건)')
    print(f'KWD 주입: 2026 {K["n"]}주, 전환 키워드 {len(K["k"])}개, '
          f'키워드 상담 {sum(x[1] for v in K["k"].values() for x in v["v"])}건 · 확장 검색어 {sum(x[1] for v in K["x"].values() for x in v["v"])}건 · 검색어 미확인 {sum(x[1] for x in K["nk"])}건')
    verify(O, lines)
    verify_kw(K, lines)
