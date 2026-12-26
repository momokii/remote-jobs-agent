import { chromium } from 'playwright';
import fs from 'node:fs';

const baseUrl = process.env.RJA_BROWSER_BASE_URL || 'http://127.0.0.1:8892';
const outDir = process.env.RJA_BROWSER_SHOTS || '/tmp/rja-browser-shots/e2e';
const email = process.env.RJA_BROWSER_EMAIL || 'owner-e2e@example.invalid';
const displayName = process.env.RJA_BROWSER_DISPLAY_NAME || 'E2E Owner';
const password = process.env.RJA_BROWSER_PASSWORD || 'longpassword123';
fs.mkdirSync(outDir, { recursive: true });

function check(condition, message) {
  if (!condition) throw new Error(`E2E assertion failed: ${message}`);
}

const launchOptions = { headless: true, args: ['--no-sandbox'] };
if (process.env.RJA_BROWSER_EXECUTABLE) {
  launchOptions.executablePath = process.env.RJA_BROWSER_EXECUTABLE;
}
const browser = await chromium.launch(launchOptions);
const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
const page = await context.newPage();
const errors = [];
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(msg.text());
});
page.on('pageerror', (err) => errors.push(String(err)));

async function pathname() {
  return new URL(page.url()).pathname;
}

try {
  await page.goto(`${baseUrl}/`, { waitUntil: 'networkidle' });
  check(new URL(page.url()).pathname === '/setup', 'first visit redirects to /setup');
  await page.fill('#email', email);
  await page.fill('#display_name', displayName);
  await page.fill('#password', password);
  await page.fill('#password_confirm', password);
  await page.check('#consent');
  await page.click('form[action="/setup"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  check((await pathname()) === '/', 'setup redirects to dashboard');
  check((await page.locator('a[href="/profiles/new"]').count()) > 0, 'dashboard has create profile');
  console.log('E2E setup_owner OK');

  await page.goto(`${baseUrl}/profiles/new`, { waitUntil: 'networkidle' });
  await page.fill('#name', 'E2E Backend');
  await page.check('#consent');
  await page.click('form[action="/profiles"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  const profileMatch = (await pathname()).match(/^\/profiles\/([0-9a-f-]+)$/);
  check(profileMatch !== null, 'profile creation redirects to dossier');
  const profileId = profileMatch[1];
  console.log('E2E create_profile OK', profileId);

  await page.fill('#titles_any', 'backend, go, software engineer, platform engineer');
  await page.fill('#skills_any', 'go, python, kubernetes');
  await page.fill('#countries', 'ID');
  await page.check('input[name="regions"][value="apac"]');
  await page.fill('#max_age_days', '7');
  await page.locator('details:has(#limit) > summary').click();
  await page.fill('#limit', '10');
  await page.check('#exclude_agencies');
  await page.click('form[action$="/criteria"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  check((await pathname()) === `/profiles/${profileId}`, 'criteria save stays on dossier');

  await page.fill('#full_name', 'E2E Candidate');
  await page.fill('#email', 'candidate@example.invalid');
  await page.fill('#location', 'Jakarta');
  await page.fill('#timezone', 'Asia/Jakarta');
  await page.click('form[action$="/identity"] button[type=submit]');
  await page.waitForLoadState('networkidle');

  await page.setInputFiles('input#resume', {
    name: 'resume.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nE2E resume'),
  });
  await page.click('form[action$="/resume"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  check((await page.content()).includes('application/pdf'), 'resume upload visible on dossier');
  console.log('E2E profile_criteria_identity_resume OK');

  await page.click('#top-scan button[type=submit]');
  await page.waitForURL(/\/runs\/[0-9a-f-]+/, { timeout: 15000 });
  await page.waitForLoadState('networkidle');
  check((await page.locator('a[href$="/inbox"]').count()) > 0, 'run page links to inbox');
  await page.locator('a[href$="/inbox"]').first().click();
  await page.waitForLoadState('networkidle');
  check((await pathname()) === `/profiles/${profileId}/inbox`, 'inbox opened from run');
  const matchCount = await page.locator('.match-title a').count();
  check(matchCount > 0, 'fixture scan yields matches in inbox');
  console.log('E2E scan_and_inbox OK', matchCount, 'matches');

  await page.locator('.match-title a').first().click();
  await page.waitForLoadState('networkidle');
  const evidenceUrl = new URL(page.url());
  check(evidenceUrl.searchParams.has('job'), 'evidence URL has job parameter');
  await page.waitForFunction(() => document.activeElement?.id === 'evidence-title', null, {
    timeout: 5000,
  });
  check(
    (await page.evaluate(() => document.activeElement && document.activeElement.id)) ===
      'evidence-title',
    'evidence title receives focus',
  );
  await page.locator('form[action$="/status"]:has(input[name="action"][value="save"]) button[type=submit]').click();
  await page.waitForLoadState('networkidle');
  console.log('E2E evidence_and_save OK');

  await page.locator('form[action$="/draft"] button[type=submit]').click();
  await page.waitForURL(/\/drafts\/[0-9a-f-]+/, { timeout: 15000 });
  await page.waitForLoadState('networkidle');
  const draftHtml = await page.content();
  check(draftHtml.includes('DRAFT FOR USER REVIEW ONLY'), 'draft preview has review-only label');
  const downloadLink = page.locator('a[href$="/download"]');
  check((await downloadLink.count()) === 1, 'draft preview has download link');
  const downloadPromise = page.waitForEvent('download');
  await downloadLink.click();
  const download = await downloadPromise;
  check(download.suggestedFilename().endsWith('.md'), 'draft download is markdown');
  await page.screenshot({ path: `${outDir}/draft-preview.png`, fullPage: true });
  console.log('E2E draft_preview_download OK');

  await page.goto(`${baseUrl}/profiles/${profileId}/tracker`, { waitUntil: 'networkidle' });
  const trackerHtml = await page.content();
  check(trackerHtml.includes('Senior Go Engineer') || trackerHtml.includes('draft'), 'tracker shows events');
  console.log('E2E tracker OK');

  await page.goto(`${baseUrl}/profiles/${profileId}/digests`, { waitUntil: 'networkidle' });
  const digestLink = page.locator('a[href*="/digests/"]').first();
  check((await digestLink.count()) === 1, 'digest list has a digest');
  await digestLink.click();
  await page.waitForLoadState('networkidle');
  check(
    (await page.content()).toLowerCase().includes('no application was submitted'),
    'digest detail carries review-only disclaimer',
  );
  console.log('E2E digest OK');

  await page.goto(`${baseUrl}/settings/data-privacy`, { waitUntil: 'networkidle' });
  await page.fill('#export_password', password);
  const exportPromise = page.waitForEvent('download');
  await page.click('form[action="/settings/data/export"] button[type=submit]');
  const exported = await exportPromise;
  check(exported.suggestedFilename().endsWith('.zip'), 'export downloads zip');
  const exportPath = await exported.path();
  const zipBytes = fs.readFileSync(exportPath).subarray(0, 2).toString('utf8');
  check(zipBytes === 'PK', 'exported file is a zip archive');
  console.log('E2E privacy_export OK', exported.suggestedFilename());

  await page.goto(`${baseUrl}/`, { waitUntil: 'networkidle' });
  await page.locator('a[href^="/locale/id"]').click();
  await page.waitForLoadState('networkidle');
  check((await page.getAttribute('html', 'lang')) === 'id', 'locale switch sets html lang=id');
  await page.locator('a[href^="/locale/en"]').click();
  await page.waitForLoadState('networkidle');
  check((await page.getAttribute('html', 'lang')) === 'en', 'locale switch back sets html lang=en');
  console.log('E2E locale_switch OK');

  await page.locator('.account-logout').click();
  await page.waitForLoadState('networkidle');
  check((await pathname()) === '/login', 'logout redirects to login');
  await page.fill('#email', email);
  await page.fill('#password', 'wrong-password-123');
  await page.click('form[action="/login"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  check((await page.locator('#login-error').count()) === 1, 'wrong password shows login alert');
  await page.fill('#email', email);
  await page.fill('#password', password);
  await page.click('form[action="/login"] button[type=submit]');
  await page.waitForLoadState('networkidle');
  check((await pathname()) === '/', 'login redirects to dashboard');
  console.log('E2E logout_login OK');

  const unexpectedErrors = errors.filter(
    (item) => !item.includes('Failed to load resource: the server responded with a status of 401'),
  );
  check(unexpectedErrors.length === 0, `console/page errors: ${JSON.stringify(unexpectedErrors)}`);
  console.log('console_errors', JSON.stringify(unexpectedErrors));
  console.log('browser_e2e: PASS');
} finally {
  await browser.close();
}
