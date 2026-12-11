/* Native Windows review-only browser qualification. Never executes consumer code. */
if (process.platform !== 'win32' || process.arch !== 'x64') throw new Error('Native Windows x64 is required');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const { spawn, spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const workspace = process.env.REVIEW_TEST_WORKSPACE;
if (!workspace) throw new Error('Set REVIEW_TEST_WORKSPACE to a fresh directory outside the consumer');
const python = process.env.CONTROLLER_PYTHON || path.join(root, '.venv-approvals', 'Scripts', 'python.exe');
if (fs.existsSync(workspace)) throw new Error('Choose a fresh workspace');
const probe = spawnSync(python, ['-I', '-c', 'import sys,platform; print(platform.system()); print(sys.version_info[:2])'], { encoding: 'utf8', timeout: 10000 });
assert.equal(probe.status, 0, 'Controller probe failed');
assert.match(probe.stdout, /Windows\s+\(3, 12\)/, 'Native Windows Python 3.12 required');
function inventory(dir, relative = '') {
  const result = [];
  for (const name of fs.readdirSync(dir).sort()) {
    const full = path.join(dir, name), rel = path.join(relative, name), stat = fs.lstatSync(full);
    if (stat.isSymbolicLink()) throw new Error('Unexpected linked fixture');
    if (stat.isDirectory()) result.push(...inventory(full, rel));
    else if (stat.isFile()) result.push([rel, crypto.createHash('sha256').update(fs.readFileSync(full)).digest('hex')]);
    else throw new Error('Unexpected fixture entry');
  }
  return result;
}
const fixture = path.join(root, 'examples', 'request-rename-repo');
const before = inventory(fixture);
const server = spawn(python, ['-u', 'launch_workbench.py', '--workspace', path.resolve(workspace)], { cwd: root, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
let browser;
const errors = [], blocked = [];

(async () => {
  const url = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Server startup exceeded 30 seconds')), 30000);
    server.stdout.on('data', chunk => {
      const match = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+\/#token=[^\s]+/);
      if (match) { clearTimeout(timer); resolve(match[0]); }
    });
    server.on('exit', code => { clearTimeout(timer); reject(new Error('Server exited: ' + code)); });
    server.on('error', error => { clearTimeout(timer); reject(error); });
    server.stderr.on('data', chunk => errors.push('server: ' + chunk.toString()));
  });
  browser = await chromium.launch({ headless: true, args: ['--disable-background-networking', '--disable-component-update', '--no-default-browser-check'] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
  await context.route('**/*', route => {
    const target = new URL(route.request().url());
    if (target.hostname === '127.0.0.1' || ['blob:', 'data:'].includes(target.protocol)) return route.continue();
    blocked.push(target.origin); return route.abort();
  });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error' && !/409 \(Conflict\)/.test(message.text())) errors.push(message.text()); });
  await page.goto(url);
  await page.locator('#repository').waitFor();
  await page.waitForFunction(() => document.querySelector('#repository').textContent.includes('request-rename-repo'));
  assert.equal(new URL(page.url()).hash, '', 'Secret must be removed from the address bar');
  await page.locator('#actor').fill('<img src=x onerror=alert(1)> Reviewer');
  await page.locator('#new-run').click();
  await page.waitForFunction(() => document.querySelector('#stage').textContent === 'analysis ready');
  assert.equal(await page.locator('#build').isDisabled(), true);
  await page.locator('#mapping-confirm').check();
  await page.locator('#build').click();
  await page.waitForFunction(() => document.querySelector('#stage').textContent === 'candidate ready');
  await page.locator('[data-panel=candidate]').click();
  assert.match(await page.locator('#diff').textContent(), /customer_display_name/);
  assert.equal(await page.locator('#approve').isDisabled(), true);
  await page.locator('#candidate-confirm').check();
  await page.locator('#approve').click();
  await page.waitForFunction(() => document.querySelector('#stage').textContent === 'approved');
  await page.locator('[data-panel=verification]').click();
  assert.equal(await page.locator('#verify').isDisabled(), true, 'Windows must not execute consumer code');
  assert.match(await page.locator('#verify-note').textContent(), /requires qualified Linux/i);
  assert.match(await page.locator('#verdict').textContent(), /NOT VERIFIED/);
  // Direct HTTP request proves the disabled UI is not the only enforcement layer.
  const refusal = await page.evaluate(async () => {
    const headers = { Authorization: 'Bearer ' + sessionStorage.getItem('migration-session') };
    const get = async (p) => { const res = await fetch(p, { headers }); if (!res.ok) throw Error('GET failed: ' + res.status); return res.json(); };
    const meta = await get('/api/meta'), runs = await get('/api/runs');
    if (runs.length !== 1) throw Error('Expected one fresh run');
    const route = '/api/runs/' + runs[0].id, run = await get(route);
    const res = await fetch(route + '/actions', { method: 'POST', headers: {...headers, 'Content-Type':'application/json'}, body: JSON.stringify({action:'verify', revision:run.revision, actor:'Qualification reviewer'}) });
    const body = await res.json(), after = await get(route);
    return { supported:meta.verification_platform_supported, status:res.status, message:body.error, stage:after.stage, outcome:after.display_outcome, verification:after.verification, revisionUnchanged:after.revision===run.revision };
  });
  assert.equal(refusal.supported, false);
  assert.equal(refusal.status, 409);
  assert.match(refusal.message, /qualified Linux/i);
  assert.equal(refusal.stage, 'approved');
  assert.equal(refusal.outcome, 'NOT_VERIFIED');
  assert.equal(refusal.verification, null);
  assert.equal(refusal.revisionUnchanged, true);
  await page.locator('[data-panel=artifacts]').click();
  assert.match(await page.locator('#events').textContent(), /<img src=x onerror=alert\(1\)> Reviewer/);
  assert.equal(await page.locator('#events img').count(), 0, 'Reviewer labels must be rendered as text');
  const downloaded = page.waitForEvent('download');
  await page.locator('#export').click();
  const download = await downloaded;
  const exported = path.join(workspace, 'browser-export.zip');
  await download.saveAs(exported);
  assert.ok(fs.statSync(exported).size > 0);
  const integrity = spawnSync(python, ['-B', '-m', 'api_migration', 'review-export-check', path.resolve(exported)], { cwd:root, env:{...process.env,PYTHONPATH:path.join(root,'src')}, encoding:'utf8', timeout:30000 });
  assert.equal(integrity.status, 0, 'Export integrity check failed');
  assert.deepEqual(inventory(fixture), before, 'Input fixture changed');
  await page.setViewportSize({ width: 390, height: 844 });
  const overflow = await page.evaluate(() => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1 && getComputedStyle(e).display !== 'none').slice(0, 12).map(e => ({ tag: e.tagName, id: e.id, class: e.className, width: e.getBoundingClientRect().width })));
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) console.error(JSON.stringify({ overflow }));
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, 'Mobile layout overflow');
  await page.locator('[data-panel=verification]').click();
  assert.equal(await page.locator('#verdict').isVisible(), true);
  await page.screenshot({ path: path.join(workspace, 'mobile.png'), fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: path.join(workspace, 'desktop.png'), fullPage: true });
  assert.equal(await page.locator('#error').isVisible(), false);
  assert.deepEqual(errors, []); assert.deepEqual(blocked, []);
  const report = { passed: true, platform: process.platform, arch: process.arch, verification: 'NOT_VERIFIED', browser: await browser.version(), desktop: '1440x1000', mobile: '390x844', checks: ['native Windows controller', 'analysis', 'explicit mapping approval', 'candidate diff', 'explicit candidate approval', 'verification UI disabled', 'direct verification request refused', 'unchanged approval revision', 'literal untrusted text', 'evidence download and integrity', 'original fixture preserved', 'mobile overflow', 'no browser errors', 'no external page requests'], export_bytes: fs.statSync(exported).size };
  fs.writeFileSync(path.join(workspace, 'browser-report.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report));
})().catch(error => { console.error(error); process.exitCode = 1; }).finally(async () => {
  if (browser) await browser.close();
  if (server.exitCode === null && server.signalCode === null) {
    const closed = new Promise(resolve => server.once('exit', resolve));
    server.kill();
    await closed;
  }
});
