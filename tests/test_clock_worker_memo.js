// INFRA r1 (item 3 + review fix b): /clock/ shared Worker fetch.
// Extracts the Worker block from clock/index.html (no page, no network) and
// checks: one network fetch for concurrent + repeat callers within 55s,
// a fresh fetch after the TTL, and that a rejected / non-2xx / bad-JSON /
// bad-shape answer is NOT memoised (the next caller retries at once).
const fs = require('fs'), vm = require('vm'), path = require('path');
let n = 0, f = 0;
function chk(name, ok, info) { n++; if (ok) console.log('PASS ' + name); else { f++; console.log('FAIL ' + name + (info !== undefined ? ' — ' + JSON.stringify(info) : '')); } }
const html = fs.readFileSync(path.join(__dirname, '..', 'clock', 'index.html'), 'utf8');
const a = html.indexOf("var WORKER='"), bStart = html.indexOf('function fetchWorkerBtc()');
const b = html.indexOf('\n', bStart);
chk('Worker block found in clock/index.html', a > 0 && bStart > a && b > bStart);
const block = html.slice(a, b);
chk('block mentions no second fetch of the Worker URL', (block.match(/fetch\(/g) || []).length === 1, (block.match(/fetch\(/g) || []).length);

function sandbox(responder) {
  const calls = [];
  const win = {};
  let nowMs = 1000000;
  const sb = { window: win, console, setTimeout, clearTimeout, Promise,
    Date: { now: () => nowMs },
    fetch: (u) => { calls.push(u); return responder(calls.length); } };
  vm.createContext(sb);
  vm.runInContext(block, sb);
  return { win, calls, sb, tick: (ms) => { nowMs += ms; } };
}
const good = (usd) => Promise.resolve({ ok: true, json: () => Promise.resolve({ btc: { usd, chg24h: 1.5, src: 'T' } }) });

(async () => {
  // 1. memoised: concurrent + repeat within TTL = one network fetch
  let t = sandbox(() => good(80000));
  const p1 = t.win.__psWorkerFetch(), p2 = t.win.__psWorkerFetch();
  chk('window.__psWorkerFetch exported', typeof t.win.__psWorkerFetch === 'function');
  chk('concurrent callers share one promise', p1 === p2);
  const d = await p1;
  chk('resolves to the RAW Worker JSON', d && d.btc && d.btc.usd === 80000);
  const mapped = await t.sb.fetchWorkerBtc();
  chk('fetchWorkerBtc maps the same answer', mapped.usd === 80000 && mapped.chg === 1.5 && mapped.src === 'T', mapped);
  chk('hero + pill = ONE network fetch', t.calls.length === 1, t.calls.length);
  t.tick(54000); await t.win.__psWorkerFetch();
  chk('still memoised at 54s', t.calls.length === 1, t.calls.length);
  t.tick(2000); await t.win.__psWorkerFetch();
  chk('fresh fetch after the 55s TTL', t.calls.length === 2, t.calls.length);

  // 2. failures are NOT cached
  const bad = {
    'network error': () => Promise.reject(new Error('net')),
    'non-2xx': () => Promise.resolve({ ok: false, json: () => Promise.resolve({}) }),
    'bad JSON': () => Promise.resolve({ ok: true, json: () => Promise.reject(new Error('json')) }),
    'no btc.usd': () => Promise.resolve({ ok: true, json: () => Promise.resolve({ btc: { usd: 'x' } }) }),
    'null body': () => Promise.resolve({ ok: true, json: () => Promise.resolve(null) }),
  };
  for (const [name, mk] of Object.entries(bad)) {
    let step = 0;
    t = sandbox(() => (++step === 1 ? mk() : good(81000)));
    let rejected = false;
    try { await t.win.__psWorkerFetch(); } catch (e) { rejected = true; }
    chk('failure (' + name + ') rejects to the caller', rejected);
    let second = null; try { second = await t.win.__psWorkerFetch(); } catch (e) { second = { btc: {} }; }
    chk('failure (' + name + ') is NOT cached: next call refetches', t.calls.length === 2 && second.btc.usd === 81000, t.calls.length);
    const third = await t.win.__psWorkerFetch();
    chk('then the good answer IS memoised', t.calls.length === 2 && third === second, t.calls.length);
  }
  // 3. concurrent callers share a FAILING in-flight promise (one fetch), then retry
  let step = 0;
  t = sandbox(() => (++step === 1 ? Promise.reject(new Error('net')) : good(82000)));
  const q1 = t.win.__psWorkerFetch(), q2 = t.win.__psWorkerFetch();
  let r1 = 'ok', r2 = 'ok';
  await q1.catch(() => { r1 = 'rej'; }); await q2.catch(() => { r2 = 'rej'; });
  chk('concurrent callers share the one failing fetch', t.calls.length === 1 && r1 === 'rej' && r2 === 'rej', t.calls.length);
  let q3; try { q3 = await t.win.__psWorkerFetch(); } catch (e) { q3 = { btc: {} }; }
  chk('after the failure settles the next caller retries', t.calls.length === 2 && q3.btc.usd === 82000, t.calls.length);
  console.log(`\n${n - f}/${n} passed`);
  process.exit(f ? 1 : 0);
})().catch((e) => { console.log('FAIL threw', e); process.exit(1); });
