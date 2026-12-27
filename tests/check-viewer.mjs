// Opens the archive the way Marcus does (a file, internet off), uses it, and opens every chat.
// node tests/check-viewer.mjs [folder for pictures]      Needs Node, Edge and the shared Playwright.
import { createRequire } from 'node:module';
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { pathToFileURL } from 'node:url';
const { chromium } = createRequire(os.homedir() + '/.gemini/playwright-runner/package.json')('playwright');
const out = process.argv[2] || '.visual', SLOT = path.join(os.tmpdir(), 'claude', 'heavy-slot');
const page = pathToFileURL(path.join(os.homedir(), 'chat-archive', 'index.html')).href;
fs.mkdirSync(out, { recursive: true });
let held = false, browser, failed = 0;
for (let i = 0; i < 60 && !held; i++) { try { fs.mkdirSync(SLOT); held = true; } catch { await new Promise(r => setTimeout(r, 1000)); } }
if (!held) { console.log('NOT RUN: another chat is using the browser turn'); process.exit(3); }
process.on('exit', () => { fs.rmSync(SLOT + '/owner.txt', { force: true }); try { fs.rmdirSync(SLOT); } catch { /* already free */ } });
fs.writeFileSync(SLOT + '/owner.txt', 'chat-scout check-viewer, under 2 minutes');
const say = (ok, what) => { if (!ok) failed++; console.log(ok ? 'PASS' : 'FAIL', what); };
try {
  browser = await chromium.launch({ channel: 'msedge' });
  const g = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, offline: true, colorScheme: 'light', permissions: ['clipboard-read', 'clipboard-write'] })).newPage();
  const errors = []; g.on('pageerror', e => errors.push(e.message)); g.on('requestfailed', r => errors.push(r.url()));
  await g.goto(page); await g.waitForSelector('#chat .a, #chat .u, #chat .note');
  say(true, 'opens with the internet off: ' + await g.innerText('#title'));
  const fonts = await g.evaluate(async () => { await document.fonts.ready; return [...document.fonts].filter(f => f.status === 'loaded').length; });
  say(fonts === 2, `${fonts} of 2 fonts loaded`);
  await g.screenshot({ path: out + '/1-open.png' });
  await g.keyboard.press('Control+k'); const t = Date.now(); await g.keyboard.type('free delivery cart'); await g.waitForSelector('.hit');
  say(Date.now() - t < 3000, `search answered in ${Date.now() - t} ms: ${await g.innerText('#list h3')}`);
  await g.click('.row:has(.hit)'); await g.waitForSelector('.flash'); await g.click('#steps'); await g.waitForTimeout(400);
  say(await g.evaluate(() => { const a = document.querySelector('.flash').getBoundingClientRect(); return a.top > 40 && a.top < 300; }), 'a search result opens at the message found');
  await g.screenshot({ path: out + '/2-search.png' });
  await g.fill('#q', 'zzqx nothing here'); await g.waitForTimeout(400); say((await g.innerText('#list')).includes('Nothing matches'), 'a search with no result says so'); await g.fill('#q', '');
  const r = await g.evaluate(async () => {
    const slow = [], bad = []; let n = 0; const o = window.CHAT;
    for (const c of all) {
      if (current?.id === c.id) { n++; continue; }
      await new Promise(done => {
        const stop = setTimeout(() => { bad.push(c.id + ' never opened'); done(); }, 6000);
        window.CHAT = x => { clearTimeout(stop); const t = performance.now(); try { o(x); n++; } catch (e) { bad.push(c.id + ' ' + e.message); } slow.push([Math.round(performance.now() - t), c.title]); done(); };
        open(c.id);
      });
    }
    window.CHAT = o; slow.sort((a, b) => b[0] - a[0]); return { n, total: all.length, bad, slow: slow.slice(0, 2) };
  });
  say(r.n === r.total && !r.bad.length, `${r.n} of ${r.total} chats open. ${r.bad.slice(0, 3)} Slowest: ${JSON.stringify(r.slow)}`);
  const attack = await g.evaluate(async () => {
    window.hit = 0; const box = document.createElement('div'); document.body.append(box); const tests = ['http://x[a](https://z/onmouseover=hit=1//)', '[a](javascript:hit=1)', '<img src=x onerror=hit=1>', '**<script>hit=1</script>**', '`<img src=x onerror=hit=1>`', '[x](https://a"onmouseover=hit=1)'];
    box.innerHTML = tests.map(md).join(''); await new Promise(r => setTimeout(r, 300));
    const bad = [...box.querySelectorAll('*')].filter(e => ['IMG', 'SCRIPT'].includes(e.tagName) || [...e.attributes].some(a => /^on/i.test(a.name)) || /^javascript/i.test(e.getAttribute('href') || '')).length; box.remove(); return bad + window.hit;
  });
  say(attack === 0, `code hidden inside a message does not run (${attack} got through)`);
  await g.evaluate(() => open(all.find(c => c.app === 'claude' && c.tools > 100 && c.you > 5).id)); await g.waitForTimeout(600);
  await g.click('#theme'); await g.locator('#chat details[data-from]').first().locator('summary').first().click(); await g.waitForTimeout(300);
  say(await g.locator('#chat .tools, #chat details[open] pre').count() > 0, 'the steps inside a reply unfold');
  await g.screenshot({ path: out + '/3-dark.png' });
  await g.click('#carry'); const clip = await g.evaluate(() => navigator.clipboard.readText());
  const file = clip.match(/first: (.+\.md)/)?.[1]; say(file && fs.existsSync(file), 'Continue elsewhere copies a file path that exists');
  const m = await (await browser.newContext({ viewport: { width: 390, height: 844 }, offline: true })).newPage();
  await m.goto(page); await m.waitForSelector('#chat .a, #chat .u'); await m.screenshot({ path: out + '/4-phone.png' });
  say(await m.evaluate(() => document.documentElement.scrollWidth) <= 390, 'nothing runs off a phone screen');
  await m.click('#menu'); await m.waitForTimeout(400); await m.screenshot({ path: out + '/5-phone-list.png' });
  say(!errors.length, `${errors.length} errors on the page ${errors.slice(0, 3)}`);
} catch (e) { say(false, e.message.split('\n')[0]); } finally { await browser?.close(); }
console.log(failed ? `VIEWER FAILED (${failed})` : 'VIEWER PASSED'); process.exitCode = failed ? 1 : 0;
