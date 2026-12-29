/* 시트 탭(tabs.json) → 대시보드 스냅샷. 인자 = 마지막 마감 주차 */
const fs = require('fs');
const T = JSON.parse(fs.readFileSync('tabs.json', 'utf8'));
const N = v => {
  const s = String(v == null ? '' : v).trim();
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) return Math.round((Date.UTC(+m[1], +m[2]-1, +m[3]) - Date.UTC(1899,11,30)) / 86400000);
  const x = parseFloat(s.replace(/[₩$,\s]/g, ''));
  return isNaN(x) ? 0 : x;
};
const LW = Number(process.argv[2] || 46293), PW = LW - 7, QW = LW - 14;
const W = []; for (let w = 46027; w <= LW; w += 7) W.push(w);
const IX = {}; W.forEach((w, i) => IX[w] = i);
const z = () => Array(W.length).fill(0);

/* ── 상담 (주별) ── */
const C = { tot:z(), o7:z(), hy:z(), ha:z(), ch:{}, bz:{}, fm:{}, bzCh:{}, bzWk:{}, chO7:{}, chHa:{}, chHy:{} };
const BZW = {};
for (const r of T['상담2_주별']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  const ch = String(r[1] || '').trim(), bz = String(r[2] || '').trim(), fm = String(r[3] || '').trim();
  if (!ch || !bz) continue;
  const i = IX[w], n = N(r[4]), o = N(r[5]), y = N(r[6]), h = N(r[7]);
  C.tot[i] += n; C.o7[i] += o; C.hy[i] += y; C.ha[i] += h;
  (C.ch[ch] = C.ch[ch] || z())[i] += n;
  (C.bz[bz] = C.bz[bz] || z())[i] += n;
  if (fm) (C.fm[fm] = C.fm[fm] || z())[i] += n;
  (C.chO7[ch] = C.chO7[ch] || z())[i] += o;
  (C.chHa[ch] = C.chHa[ch] || z())[i] += h;
  (C.chHy[ch] = C.chHy[ch] || z())[i] += y;
  C.bzCh[bz] = C.bzCh[bz] || {};
  (C.bzCh[bz][ch] = C.bzCh[bz][ch] || z())[i] += n;
  const B = BZW[bz] = BZW[bz] || { t:z(), o:z(), y:z(), a:z() };
  B.t[i] += n; B.o[i] += o; B.y[i] += y; B.a[i] += h;
  if (w === LW || w === PW || w === QW) {
    C.bzWk[bz] = C.bzWk[bz] || {};
    const S = C.bzWk[bz][w] = C.bzWk[bz][w] || { t:0, o:0, y:0, a:0, ch:{} };
    S.t += n; S.o += o; S.y += y; S.a += h; S.ch[ch] = (S.ch[ch] || 0) + n;
  }
}

/* ── 캠페인 → 업종 ── */
const CMAP = {};
for (const r of T['이름매칭표']) { if (r[1] && r[4]) CMAP[r[1]] = r[4]; }

/* ── 광고 (주별) ── */
const A = { ch:{}, bizCost:{}, camp:{} }; const CAMPc = {};
for (const r of T['광고1_주별']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  const m = String(r[1] || '').trim(); if (!m) continue;
  const ty = String(r[2] || '').trim(), cp = String(r[3] || '').trim();
  const i = IX[w], im = N(r[4]), ck = N(r[5]), co = N(r[6]);
  const e = A.ch[m] = A.ch[m] || { cost:z(), clk:z(), imp:z() };
  e.cost[i] += co; e.clk[i] += ck; e.imp[i] += im;
  const bz = CMAP[cp];
  if (bz) (A.bizCost[bz] = A.bizCost[bz] || z())[i] += co;
  if (w === LW || w === PW) (A.camp[w] = A.camp[w] || []).push([m, ty, cp, im, ck, co]);
  if (cp) {
    const k = m + '|' + cp;
    const c = CAMPc[k] = CAMPc[k] || { ty, cost:z(), clk:z(), imp:z(), cv:z() };
    c.cost[i] += co; c.clk[i] += ck; c.imp[i] += im;
  }
}
for (const w in A.camp) A.camp[w].sort((a, b) => b[5] - a[5]);

/* ── 캠페인별 상담 → CAMPc.cv / 미매칭 ──
   광고3 의 캠페인 이름은 앞 날짜가 빠져 있을 때가 있다(260311_qrpass_A -> qrpass_A).
   그래서 CAMPc 쪽만 날짜를 떼고 소문자로 만들어 두고, 찾을 땐 소문자로만 맞춘다.
   찾는 쪽까지 날짜를 떼면 260708_ 과 260710_ 처럼 다른 캠페인이 같은 것으로 붙어버린다. */
const norm = s => String(s || '').replace(/^\d{6}_/, '').toLowerCase();
const T7 = { lw:[], pw:[] }, un = {};
const byRaw = {}, byNorm = {};
for (const k in CAMPc) {
  const i = k.indexOf('|'), m = k.slice(0, i), cp = k.slice(i + 1);
  byRaw[k] = k;
  byNorm[m + '|' + norm(cp)] = k;
}
for (const r of T['광고3_캠페인별상담']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  const ch = String(r[1] || '').trim(), cp = String(r[2] || '').trim();
  if (!ch) continue;
  const i = IX[w], n = N(r[3]);
  if (w === LW) T7.lw.push([ch, cp || '(없음)', n]);
  if (w === PW) T7.pw.push([ch, cp || '(없음)', n]);
  const k = byRaw[ch + '|' + cp] || byNorm[ch + '|' + cp.toLowerCase()];
  if (k) CAMPc[k].cv[i] += n;
  else un[cp || '(없음)'] = (un[cp || '(없음)'] || 0) + n;
}
T7.lw.sort((a, b) => b[2] - a[2]); T7.pw.sort((a, b) => b[2] - a[2]);

/* ── 키워드: 최근 3주(주별) · 네이버 검색광고(search)만 ── */
const KW = {}; const W3 = [LW, LW - 7, LW - 14];
for (const r of T['광고2_키워드']) {
  const w = N(r[0]); if (!W3.includes(w)) continue;
  if (String(r[1]||'').trim() !== '네이버' || String(r[2]||'').trim() !== 'search') continue;
  const kw = String(r[4] || '').trim(); if (!kw || kw === '(미기록)') continue;
  (KW[w] = KW[w] || []).push([String(r[3] || '').trim(), kw, N(r[5]), N(r[6]), N(r[7])]);
}
for (const w in KW) { KW[w].sort((a, b) => b[4] - a[4]); KW[w] = KW[w].slice(0, 40); }

/* ── 중복 / 테스트 / 키워드별 상담 (원본에서) ──
   테스트 판정 = 시트 상담1_1건씩!A3 의 tst 와 같은 규칙이어야 한다.
   2026-10-26 변경 : 번호 모양은 더 안 본다. 메일이 사내 도메인이거나 빈칸이면 테스트. */
const dmy = e => { const s = String(e || '').trim().toLowerCase();
  return s === '' || /@(ohrae\.biz|zeroeyes\.com)$/.test(s); };
const ser = ds => { const [y, m, d] = ds.split('-').map(Number); return Math.round((Date.UTC(y, m - 1, d) - Date.UTC(1899, 11, 30)) / 86400000); };
const wkOf = s => s - (((s - 46027) % 7) + 7) % 7;
const Q0 = LW - 7 * 11;
const DUP = {}, TST = {}, CV = {};
for (const r of T['Tableau_전환']) {
  const ds = String(r[0] || '').trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(ds)) continue;
  const w = wkOf(ser(ds)); if (!IX.hasOwnProperty(w)) continue;
  if (String(r[17]).trim().toUpperCase() === 'TRUE') { DUP[w] = (DUP[w] || 0) + 1; continue; }
  if (dmy(r[6])) { TST[w] = (TST[w] || 0) + 1; continue; }
  if (w >= Q0) { const kw = String(r[12] || '').trim(); if (kw && kw !== '-') CV[kw] = (CV[kw] || 0) + 1; }
}
for (const r of T['상담4_교체이벤트']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  if (String(r[4]).trim() === '0') DUP[w] = (DUP[w] || 0) + 1;
}

/* ── 분기 키워드표 — 키워드 1개 = 1줄, 캠페인은 묶어서 ── */
const KM = {};
for (const r of T['광고2_키워드']) {
  const w = N(r[0]); if (w < Q0 || w > LW) continue;
  if (String(r[1]||'').trim() !== '네이버' || String(r[2]||'').trim() !== 'search') continue;
  const kw = String(r[4] || '').trim(); if (!kw || kw === '(미기록)' || kw === '-') continue;
  const cp = String(r[3] || '').trim();
  const e = KM[kw] = KM[kw] || { cp:{}, order:[], imp:0, clk:0, cost:0 };
  if (!e.cp.hasOwnProperty(cp)) { e.order.push(cp); e.cp[cp] = 0; }
  e.imp += N(r[5]); e.clk += N(r[6]); e.cost += N(r[7]);
  e.cp[cp] = (e.cp[cp] || 0) + N(r[7]);
}
const KWQ = { from:Q0, to:LW, rows: Object.keys(KM)
  .map(kw => { const e = KM[kw];
    return [e.order.join(', '), kw, e.imp, e.clk, e.cost, CV[kw] || 0]; })
  /* 상담이 붙은 키워드가 먼저, 같으면 광고비 큰 순. 30줄만 */
  .sort((a, b) => (b[5] - a[5]) || (b[4] - a[4]))
  .slice(0, 30) };

/* ── 기타 채널 ── */
const ETC = {};
for (const r of T['상담6_기타채널']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  const k = String(r[1] || '').trim(); if (!k) continue;
  (ETC[k] = ETC[k] || z())[IX[w]] += N(r[2]);
}
/* 픽코 교체이벤트는 채널이 '기타'로 들어오지만 상담6에는 안 잡힌다. */
for (const r of T['상담4_교체이벤트']) {
  const w = N(r[0]); if (!IX.hasOwnProperty(w)) continue;
  if (String(r[1] || '').trim() !== '기타') continue;
  (ETC['픽코 교체이벤트'] = ETC['픽코 교체이벤트'] || z())[IX[w]] += N(r[4]);
}

/* ── 일별 + 신선도 ── */
const dy = T['상담3_일별'];
const ds = new Set();
for (const r of dy) {
  const d = N(r[0]); if (d >= 46000 && d <= 46600) ds.add(d);
  const d2 = N(r[13]); if (d2 >= 46000 && d2 <= 46600) ds.add(d2);
}
const days = [...ds].sort((a, b) => a - b).slice(-56);
const DI = {}; days.forEach((d, i) => DI[d] = i);
const zz = () => Array(days.length).fill(0);
const Y = { d: days, tot: zz(), ch:{}, bz:{}, fm:{} };
const F = {};
for (const r of dy) {
  const d = N(r[0]);
  if (DI.hasOwnProperty(d)) {
    const i = DI[d], n = N(r[3]);
    const ch = String(r[1] || '').trim(), bz = String(r[2] || '').trim();
    Y.tot[i] += n;
    if (ch) (Y.ch[ch] = Y.ch[ch] || zz())[i] += n;
    if (bz) (Y.bz[bz] = Y.bz[bz] || zz())[i] += n;
  }
  const d2 = N(r[13]);
  if (DI.hasOwnProperty(d2)) {
    const fm = String(r[14] || '').trim();
    if (fm) (Y.fm[fm] = Y.fm[fm] || zz())[DI[d2]] += N(r[15]);
  }
  const src = String(r[9] || '').trim(), lastD = String(r[10] || '').trim();
  if (src && /^\d{4}-\d{2}-\d{2}$/.test(lastD)) F[src] = { last: lastD, ago: String(r[11] || '').trim() };
}

/* ── 월별 ── */
const MON = {};
const isM = v => /^\d{4}-\d{2}$/.test(String(v || '').trim());
const getM = k => MON[k] = MON[k] || { tot:0, o7:0, hy:0, ha:0, ch:{}, chO7:{}, chHa:{}, bz:{}, fm:{},
  ad:{ cost:0, clk:0, imp:0, byM:{} }, ga:{ pv:0, cv:0, bw:0, sw:0, byPage:{} } };
for (const r of T['상담5_월별']) {
  if (isM(r[0]) && r[1]) {
    const e = getM(String(r[0]).trim());
    const n = N(r[4]);
    e.tot += n; e.o7 += N(r[5]); e.hy += N(r[6]); e.ha += N(r[7]);
    e.ch[r[1]] = (e.ch[r[1]] || 0) + n;
    /* 채널별 0.7·상담희망 — 퍼널에서 광고/자연을 끝까지 가르는 데 쓴다 */
    e.chO7[r[1]] = (e.chO7[r[1]] || 0) + N(r[5]);
    e.chHa[r[1]] = (e.chHa[r[1]] || 0) + N(r[7]);
    e.bz[r[2]] = (e.bz[r[2]] || 0) + n;
    e.fm[r[3]] = (e.fm[r[3]] || 0) + n;
  }
  if (isM(r[9]) && r[10]) {
    const e = getM(String(r[9]).trim());
    const im = N(r[11]), ck = N(r[12]), co = N(r[13]);
    e.ad.imp += im; e.ad.clk += ck; e.ad.cost += co;
    const b = e.ad.byM[r[10]] = e.ad.byM[r[10]] || { cost:0, clk:0, imp:0 };
    b.cost += co; b.clk += ck; b.imp += im;
  }
  if (isM(r[15]) && r[16]) {
    const e = getM(String(r[15]).trim());
    const pv = N(r[17]), cv = N(r[18]), bw = N(r[19]), sw = N(r[20]);
    e.ga.pv += pv; e.ga.cv += cv; e.ga.bw += bw; e.ga.sw += sw;
    const p = e.ga.byPage[r[16]] = e.ga.byPage[r[16]] || { pv:0, bw:0, sw:0 };
    p.pv += pv; p.bw += bw; p.sw += sw;
  }
}

const CT = {}; let CT_TOT = 0, CT_DATED = 0;

/* ── 계약 (관리대장) ──
   계약일(AF)은 25/9/11 같은 YY/M/D. 설치일자(I)만 ISO.
   계약일은 적힌 건만 세고, 설치 기준 건수도 같이 담아 비교할 수 있게 한다. */
{
  const CTAB = T['계약'] || [];
  const ym = v => { const s = String(v || '').trim();
    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);          if (m) return m[1] + '-' + m[2];
    m = s.match(/^(\d{2})\/(\d{1,2})\/(\d{1,2})$/);         if (m) return '20' + m[1] + '-' + String(m[2]).padStart(2, '0');
    return ''; };
  const get = k => CT[k] = CT[k] || { n:0, amt:0, bz:{}, ins:0, rows:[] };
  for (const r of CTAB.slice(3)) {
    const nm = String(r[7] || '').trim();
    if (!nm || nm === '예시') continue;
    CT_TOT++;
    const ins = ym(r[8]); if (ins) get(ins).ins++;
    const k = ym(r[31]); if (!k) continue;
    CT_DATED++;
    const amt = N(r[32]), bz = String(r[5] || '').trim() || '미분류';
    const e = get(k);
    e.n++; e.amt += amt; e.bz[bz] = (e.bz[bz] || 0) + 1;
    e.rows.push([bz, String(r[6] || '').trim(), nm, amt, String(r[49] || '').trim()]);
  }
  const keep = Object.keys(CT).sort().slice(-14);
  for (const k of Object.keys(CT)) { CT[k].rows.sort((a, b) => b[3] - a[3]);
    if (!keep.includes(k)) CT[k].rows = []; }
}


/* 오픈 매장 목록 — 관리대장(계약 탭, 읽기만) 오픈일자 기준. 퍼널 밑 업종별 카드에 쓴다 (2026-12-24) */
const OPEN = [];
for (const r of (T['계약'] || []).slice(3)) {
  const nm = String(r[7] || '').trim(), od = String(r[9] || '').trim();
  if (!nm || nm === '예시' || !/^\d{4}-\d{2}-\d{2}$/.test(od) || od < '2025-01-01') continue;
  OPEN.push([od, String(r[5] || '').trim() || '미분류', String(r[6] || '').trim(), nm, String(r[49] || '').trim()]);
}
OPEN.sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);

const OUT = { W, LI:W.length - 1, C, BZW, A, CAMPc, CMAP, T7, un, KW, KWQ, ETC, DUP, TST, Y, F,
  SNAP: new Date().toISOString().slice(0, 10), MON, CT, CT_TOT, CT_DATED, OPEN };
fs.writeFileSync('snap_new.json', JSON.stringify(OUT));

const md = x => { const d = new Date(Date.UTC(1899, 11, 30) + x * 86400000); return (d.getUTCMonth() + 1) + '/' + d.getUTCDate(); };
console.log('주차 ' + W.length + '개 · 마지막 ' + md(LW) + '주');
console.log('상담 ' + C.tot.slice(-3).join(' -> ') + ' | 0.7 ' + C.o7.slice(-3).join(' -> ') + ' | 희망 ' + C.ha.slice(-3).join(' -> '));
console.log('광고비 ' + ['네이버', '구글', '당근'].map(m => m + ' ' + (A.ch[m] ? Math.round(A.ch[m].cost[W.length - 1] / 10000) : 0) + '만').join(' / '));
console.log('중복 ' + (DUP[LW] || 0) + ' / 테스트 ' + (TST[LW] || 0));
console.log('키워드 분기 ' + KWQ.rows.length + '행 · 상담붙은 ' + KWQ.rows.filter(r => r[5]).length);
console.log('월 ' + Object.keys(MON).length + '개 · 최근 ' + Object.keys(MON).sort().slice(-2).join(','));
console.log('신선도 ' + JSON.stringify(F));
console.log('계약 ' + CT_TOT + '건 중 계약일 있음 ' + CT_DATED + '건 · 월 ' + Object.keys(CT).length + '개 · 최근 ' + Object.keys(CT).sort().slice(-2).join(','));
