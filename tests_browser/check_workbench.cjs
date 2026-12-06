/* Actual browser flow. Playwright is a qualification tool, not a runtime dependency. */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const workspace = process.env.REVIEW_TEST_WORKSPACE;
if (!workspace) throw new Error('Set REVIEW_TEST_WORKSPACE to a fresh directory outside the consumer');
const python = process.env.CONTROLLER_PYTHON || 'python3.12';
const prefix = process.env.REVIEW_PRIVATE_PROC ? ['tools/vercel_private_proc.sh', python] : [];
const args = [...prefix, 'launch_workbench.py', '--workspace', workspace];
const server = spawn(prefix.length ? 'sh' : python, args, { cwd: root, detached: true, stdio: ['ignore', 'pipe', 'pipe'] });
let browser;
const errors = [], blocked = [];

(async () => {
  const url = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Server startup exceeded 30 seconds')), 30000);
    server.stdout.on('data', chunk => {
      const match = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+\/#token=[^\s]+/);
      if (match) { clearTimeout(timer); resolve(match[0]); }
    });
    server.on('exit', code => reject(new Error('Server exited: ' + code)));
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
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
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
  await page.locator('#verify').click();
  await page.waitForFunction(() => document.querySelector('#stage').textContent === 'completed', null, { timeout: 120000 });
  assert.match(await page.locator('#verdict').textContent(), /VERIFIED PATCH/);
  assert.equal(await page.locator('#checks tr').count(), 6);
  await page.locator('[data-panel=artifacts]').click();
  assert.match(await page.locator('#events').textContent(), /<img src=x onerror=alert\(1\)> Reviewer/);
  assert.equal(await page.locator('#events img').count(), 0, 'Reviewer labels must be rendered as text');
  const downloaded = page.waitForEvent('download');
  await page.locator('#export').click();
  const download = await downloaded;
  const exported = path.join(workspace, 'browser-export.zip');
  await download.saveAs(exported);
  assert.ok(fs.statSync(exported).size > 0);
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
  const report = { passed: true, browser: await browser.version(), desktop: '1440x1000', mobile: '390x844', checks: ['analysis', 'explicit mapping approval', 'candidate diff', 'explicit candidate approval', 'actual Linux verification', 'six check groups', 'literal untrusted text', 'evidence download', 'mobile overflow', 'no browser errors', 'no external page requests'], export_bytes: fs.statSync(exported).size };
  fs.writeFileSync(path.join(workspace, 'browser-report.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report));
})().catch(error => { console.error(error); process.exitCode = 1; }).finally(async () => {
  if (browser) await browser.close();
  try { process.kill(-server.pid, 'SIGINT'); } catch {}
});
