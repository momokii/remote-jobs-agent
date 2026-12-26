import { chromium } from 'playwright';
import fs from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const axeSource = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const baseUrl = process.env.RJA_BROWSER_BASE_URL || 'http://127.0.0.1:8891';
const outDir = process.env.RJA_BROWSER_SHOTS || '/tmp/rja-browser-shots';
const email = process.env.RJA_BROWSER_EMAIL || 'owner-browser@example.invalid';
const password = process.env.RJA_BROWSER_PASSWORD || 'longpassword123';
fs.mkdirSync(outDir, { recursive: true });

const launchOptions = { headless: true, args: ['--no-sandbox'] };
if (process.env.RJA_BROWSER_EXECUTABLE) {
  launchOptions.executablePath = process.env.RJA_BROWSER_EXECUTABLE;
}
const browser = await chromium.launch(launchOptions);
// bypassCSP is only so axe-core can be injected into the page; verify the real CSP header below.
const context = await browser.newContext({ viewport: { width: 1440, height: 960 }, bypassCSP: true });
const health = await context.request.get(`${baseUrl}/healthz`);
if (!health.ok()) throw new Error(`healthz failed: ${health.status()}`);
if (!(health.headers()['content-security-policy'] || '').includes("default-src 'self'")) {
  throw new Error('missing strict CSP header on /healthz');
}
const page = await context.newPage();
const errors = [];
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(msg.text());
});
page.on('pageerror', (err) => errors.push(String(err)));
const violations = [];

async function audit(label) {
  await page.addScriptTag({ content: axeSource });
  const result = await page.evaluate(async () => {
    return await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'] },
    });
  });
  for (const v of result.violations) {
    violations.push({
      label,
      id: v.id,
      impact: v.impact,
      help: v.help,
      nodes: v.nodes.length,
      targets: v.nodes.slice(0, 2).map((n) => n.target.join(' ')),
    });
  }
  console.log('AXE', label, 'violations:', result.violations.length);
}

await page.goto(`${baseUrl}/`, { waitUntil: 'networkidle' });
console.log('root_url', page.url());
await page.fill('#email', email);
await page.fill('#password', password);
await page.click('button[type=submit]');
await page.waitForLoadState('networkidle');
console.log('after_login_url', page.url());
const logo = await page.evaluate(() => {
  const img = document.querySelector('.brand-mark');
  return img
    ? {
        loaded: img.complete && img.naturalWidth > 0,
        width: img.getBoundingClientRect().width,
        height: img.getBoundingClientRect().height,
      }
    : null;
});
console.log('logo', JSON.stringify(logo));
console.log(
  'favicon_links',
  await page.evaluate(() =>
    [...document.querySelectorAll('link[rel*=icon]')].map((l) => l.getAttribute('href')),
  ),
);
await page.screenshot({ path: `${outDir}/dashboard-1440.png`, fullPage: true });
await audit('dashboard-1440');
await page.click('a.btn:has-text("Open Inbox"), a:has-text("Review ")');
await page.waitForLoadState('networkidle');
console.log('inbox_url', page.url());
const matches = await page.locator('.match-title a').count();
console.log('inbox_matches', matches);
await page.screenshot({ path: `${outDir}/inbox-1440.png`, fullPage: true });
await audit('inbox-1440');
if (matches > 0) {
  await page.locator('.match-title a').first().click();
  await page.waitForLoadState('networkidle');
  console.log('evidence_url', page.url());
  console.log(
    'evidence_focus',
    await page.evaluate(() => document.activeElement && document.activeElement.id),
  );
  await page.screenshot({ path: `${outDir}/evidence-1440.png`, fullPage: true });
  await audit('inbox-evidence-1440');
  await page.locator('#evidence-title').focus();
  await page.keyboard.press('Tab');
  console.log(
    'focus_after_tab',
    await page.evaluate(
      () => document.activeElement && (document.activeElement.id || document.activeElement.tagName),
    ),
  );
}
await page.goto(`${baseUrl}/profiles`, { waitUntil: 'networkidle' });
await page.locator('table a').first().click();
await page.waitForLoadState('networkidle');
await page.screenshot({ path: `${outDir}/dossier-1440.png`, fullPage: true });
await audit('dossier-1440');
await page.goto(`${baseUrl}/settings/data-privacy`, { waitUntil: 'networkidle' });
await page.screenshot({ path: `${outDir}/privacy-1440.png`, fullPage: true });
await audit('privacy-1440');
await page.goto(`${baseUrl}/settings/delivery`, { waitUntil: 'networkidle' });
await audit('delivery-1440');
await page.goto(`${baseUrl}/`, { waitUntil: 'networkidle' });
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(150);
const mobile = await page.evaluate(() => ({
  overflow: document.documentElement.scrollWidth > window.innerWidth,
  headerPosition: getComputedStyle(document.querySelector('.site-header')).position,
  navMinHeight: Math.min(
    ...[...document.querySelectorAll('.site-nav a')].map((a) => a.getBoundingClientRect().height),
  ),
  brandHeight: document.querySelector('.brand').getBoundingClientRect().height,
}));
console.log('mobile_dashboard', JSON.stringify(mobile));
await page.screenshot({ path: `${outDir}/dashboard-390.png`, fullPage: true });
await audit('dashboard-390');
const inboxLink = page.locator('a[href$="/inbox"]').first();
if (await inboxLink.count()) {
  await inboxLink.click();
  await page.waitForLoadState('networkidle');
  const mobileInbox = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth > window.innerWidth,
    flowMinHeight: Math.min(
      ...[...document.querySelectorAll('.flow-step')].map((e) => e.getBoundingClientRect().height),
    ),
    paginationMin: Math.min(
      ...[...document.querySelectorAll('.pagination a, .pagination span')]
        .map((e) => e.getBoundingClientRect().height)
        .filter((h) => h > 0),
    ),
  }));
  console.log('mobile_inbox', JSON.stringify(mobileInbox));
  await page.screenshot({ path: `${outDir}/inbox-390.png`, fullPage: true });
  await audit('inbox-390');
}
console.log('console_errors', JSON.stringify(errors));
console.log('axe_violations', JSON.stringify(violations));
await browser.close();
if (violations.length > 0 || errors.length > 0) process.exitCode = 1;
