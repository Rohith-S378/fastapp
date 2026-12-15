import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdir, readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const origin = process.env.MAATRA_QA_URL ?? 'http://127.0.0.1:4331';
const evidence = process.env.MAATRA_QA_OUTPUT;
const screenshots = process.env.MAATRA_QA_SCREENSHOTS ?? evidence;
const publicDir = new URL('../public/', import.meta.url);
const chrome = process.env.MAATRA_QA_CHROME;
const browser = await chromium.launch({
  executablePath: chrome,
  args: ['--autoplay-policy=no-user-gesture-required'],
});
const viewport = { width: 430, height: 932 };
const context = await browser.newContext({
  viewport, acceptDownloads: true,
  ...(evidence ? { recordVideo: { dir: evidence, size: viewport } } : {}),
});
context.setDefaultTimeout(15_000);
const patient = await context.newPage();
const pharmacy = await context.newPage();
const clock = patient.getByRole('complementary', { name: 'Demo clock' });
const started = performance.now();
const languages = [
  ['en', 'English', 'Use English'],
  ['ta', 'தமிழ்', 'தமிழைத் தேர்ந்தெடுக்கவும்'],
  ['hi', 'हिन्दी', 'हिन्दी चुनें'],
];

async function choose([, language, confirmation]) {
  await patient.getByRole('button', { name: language, exact: true }).click();
  await patient.getByRole('button', { name: confirmation, exact: true }).click();
}

async function patientScreen(name) {
  await patient.locator(`.patient-stage[aria-label=${JSON.stringify(name)}]`).waitFor();
  const visibleText = await patient.locator('.patient-shell').evaluate((element) => {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const visible = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!node.textContent.trim() || parent.closest('.sr-only, [hidden]')) continue;
      const range = new Range();
      range.selectNodeContents(node);
      if (getComputedStyle(parent).visibility === 'visible' && range.getBoundingClientRect().width > 0) {
        visible.push(node.textContent.trim());
      }
    }
    return visible;
  });
  assert.deepEqual(visibleText, [], `Visible patient text on ${name}`);
}

async function scanClaim(source) {
  await pharmacy.goto(`${origin}/pharmacist`);
  await pharmacy.evaluate((src) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const image = new Image();
      image.src = src;
      await image.decode();
      const canvas = document.createElement('canvas');
      canvas.width = image.width;
      canvas.height = image.height;
      const context = canvas.getContext('2d');
      const stream = canvas.captureStream(10);
      const draw = () => context.drawImage(image, 0, 0);
      draw();
      const timer = setInterval(() => {
        if (stream.active) draw();
        else clearInterval(timer);
      }, 100);
      return stream;
    };
  }, source);
  await pharmacy.getByRole('button', { name: 'Scan claim QR' }).click();
  await pharmacy.getByText(/Claim details scanned/).waitFor();
  await pharmacy.getByRole('button', { name: 'Continue' }).click();
}

async function enterRow({ frequency, food, quantity }) {
  const row = pharmacy.getByRole('article');
  assert.equal(await row.getByLabel('Frequency').inputValue(), '');
  assert.equal(await row.getByLabel('Duration (days)').inputValue(), '');
  await row.getByLabel('Frequency').fill(frequency);
  await row.getByLabel('Food rule').selectOption(food);
  await row.getByLabel('Duration (days)').fill('5');
  await row.getByLabel('Dispensed quantity').fill(String(quantity));
  await row.getByLabel('I checked this row against the prescription').check();
  return row;
}

async function snapshot(page, name, selector) {
  if (!screenshots) return;
  const path = join(screenshots, `${name}.png`);
  if (selector) await page.locator(selector).screenshot({ path });
  else await page.screenshot({ path, fullPage: true });
  if (evidence) await new Promise((resolve) => setTimeout(resolve, 1200));
}

function elapsed(scene) {
  console.log(`${scene} at ${((performance.now() - started) / 1000).toFixed(1)}s`);
}

try {
  if (screenshots) await mkdir(screenshots, { recursive: true });
  await patient.setViewportSize({ width: 390, height: 844 });
  await patient.goto(`${origin}/?demo=true`);
  await patientScreen('Choose a language');
  assert.equal(await patient.getByRole('button', { name: 'Confirm language' }).isDisabled(), true);
  for (const [code, name] of [languages[1], languages[2], languages[0]]) {
    const audio = patient.waitForResponse((response) => response.url().endsWith(`/audio/${code}/lang_sample.mp3`));
    await patient.getByRole('button', { name, exact: true }).click();
    assert.ok((await audio).ok());
  }
  assert.equal(await patient.getByRole('button', { name: 'Replay language preview' }).isEnabled(), true);
  await snapshot(patient, 'patient-intake-1-language', '.patient-surface');
  await patient.getByRole('button', { name: 'Use English' }).click();
  await patientScreen('Scan prescription');
  await snapshot(patient, 'patient-intake-2-capture', '.patient-surface');
  const camera = patient.waitForEvent('filechooser');
  await patient.getByRole('button', { name: 'Open prescription camera' }).click();
  await (await camera).setFiles(fileURLToPath(new URL('../../assets/sample_rx/rx_conflict_refusal.jpg', import.meta.url)));
  await patientScreen('Confirm prescription upload');
  await patient.getByRole('button', { name: 'Retake prescription photo' }).click();
  await patientScreen('Scan prescription');
  const cleanPhoto = fileURLToPath(new URL('../../assets/sample_rx/rx_clean_pass.jpg', import.meta.url));
  const gallery = patient.waitForEvent('filechooser');
  await patient.getByRole('button', { name: 'Open prescription gallery' }).click();
  await (await gallery).setFiles(cleanPhoto);
  await patientScreen('Confirm prescription upload');
  const preview = patient.getByRole('img', { name: 'Captured prescription' });
  const sha = await preview.evaluate(async (image) => {
    await image.decode();
    const bytes = await (await fetch(image.src)).arrayBuffer();
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)));
  });
  assert.equal(Buffer.from(sha).toString('hex'), createHash('sha256').update(await readFile(cleanPhoto)).digest('hex'));
  await snapshot(patient, 'patient-intake-3-preview', '.patient-surface');
  await patient.getByRole('button', { name: 'Agree and send photo' }).click();
  await patientScreen('Prescription photo received');
  await snapshot(patient, 'patient-intake-4-received', '.patient-surface');
  const claimQr = patient.getByRole('img', { name: 'Claim QR for the pharmacist' });
  await claimQr.waitFor();
  await patientScreen('Prescription claim QR');
  await snapshot(patient, '01-patient-claim');
  await scanClaim(await claimQr.getAttribute('src'));
  await pharmacy.getByLabel('Total medicines counted').fill('1');
  await pharmacy.getByRole('button', { name: 'Verify count' }).click();
  await pharmacy.getByText(/Count does not match/).waitFor();
  await pharmacy.getByLabel('Total medicines counted').fill('2');
  await pharmacy.getByRole('button', { name: 'Verify count' }).click();
  const crop = pharmacy.getByRole('article').getByRole('button', { name: /Enlarge crop/ });
  const dialog = pharmacy.getByRole('dialog', { name: /Prescription crop for/ });
  for (const width of [360, 390, 768, 1366]) {
    await pharmacy.setViewportSize({ width, height: 900 });
    await crop.click();
    await dialog.waitFor();
    if (width < 768) await dialog.getByRole('button', { name: 'Close crop' }).click();
    else await pharmacy.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await crop.evaluate((button) => button === document.activeElement), true);
    assert.ok(await pharmacy.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `Review overflow at ${width}px`);
    if (width === 360 || width === 1366) await snapshot(pharmacy, `review-${width}`);
  }
  const approve = pharmacy.getByRole('button', { name: 'Approve and sign' });
  const first = await enterRow({ frequency: '1-0-1', food: 'after_food', quantity: 10 });
  const firstConfirmation = first.getByLabel('I checked this row against the prescription');
  await first.getByLabel('Dispensed quantity').fill('9');
  await first.getByText('Shortage. 10 pills required.').waitFor();
  assert.equal(await firstConfirmation.isChecked(), false);
  assert.equal(await firstConfirmation.isDisabled(), true);
  await pharmacy.getByRole('button', { name: 'Next', exact: true }).click();
  await enterRow({ frequency: '1-0-0', food: 'after_food', quantity: 5 });
  assert.equal(await approve.isDisabled(), true);
  await pharmacy.getByRole('navigation', { name: 'Medicine queue' }).getByRole('button', { name: /Row 1/ }).click();
  await first.getByLabel('Dispensed quantity').fill('11');
  await first.getByText(/surplus will be recorded/).waitFor();
  await first.getByLabel('I checked this row against the prescription').check();
  await approve.click();
  const approvalError = pharmacy.getByRole('alert').filter({ hasText: 'The server rejected this review' });
  await approvalError.waitFor();
  assert.equal(await approvalError.evaluate((alert) => alert === document.activeElement), true);
  const queue = pharmacy.getByRole('navigation', { name: 'Medicine queue' });
  await queue.getByRole('button', { name: /Row 2/ }).click();
  const second = pharmacy.getByRole('article');
  assert.equal(await second.getByLabel('Food rule').inputValue(), 'after_food');
  await second.getByLabel('Food rule').selectOption('before_food');
  await second.getByLabel('I checked this row against the prescription').check();
  await approve.click();
  await pharmacy.getByRole('heading', { name: 'Prescription signed' }).waitFor();
  await pharmacy.setViewportSize({ width: 390, height: 900 });
  await pharmacy.getByRole('list', { name: 'Assigned medicine identities' }).getByRole('listitem').first().waitFor();
  await pharmacy.getByRole('img', { name: 'Return QR for the patient' }).waitFor();
  const returnLink = await pharmacy.getByRole('link', { name: 'Open patient link' }).getAttribute('href');
  assert.equal(new URL(returnLink).searchParams.get('rx'), 'rx_upload_clean_001');
  for (const name of ['Download card', 'Download stickers']) {
    const download = pharmacy.waitForEvent('download');
    await pharmacy.getByRole('button', { name }).click();
    assert.ok((await download).suggestedFilename().endsWith('.pdf'));
  }
  await snapshot(pharmacy, '02-pharmacist-signed');
  await pharmacy.getByRole('button', { name: 'New prescription' }).click();
  await pharmacy.getByRole('heading', { name: 'Claim prescription' }).waitFor();
  await patient.getByRole('region', { name: 'Waiting for next dose' }).waitFor();
  await patientScreen('Waiting for next dose');
  elapsed('Approval and signed handoff');

  await pharmacy.getByRole('button', { name: 'Open demo prescription', exact: true }).click();
  await pharmacy.getByText('CONFLICT_DETECTED', { exact: true }).waitFor();
  assert.equal(await approve.isDisabled(), true);
  await snapshot(pharmacy, '03-conflict-blocked');
  await pharmacy.getByRole('button', { name: 'Reject prescription' }).click();
  await pharmacy.getByRole('heading', { name: 'Prescription rejected' }).waitFor();
  elapsed('Conflict refusal');

  await clock.getByRole('button', { name: '+1 hour' }).click();
  await patient.getByRole('region', { name: 'Dose due' }).waitFor();
  await patientScreen('Dose due');
  await clock.getByRole('button', { name: 'Trigger repeat' }).click();
  await patient.getByRole('region', { name: 'Already taken?' }).waitFor();
  await patientScreen('Already taken?');
  assert.equal(await patient.locator('.patient-pills').count(), 0);
  await patient.getByRole('button', { name: 'I did not take it' }).click();
  await patient.getByRole('button', { name: 'Confirm dose taken' }).click();
  await patient.getByRole('button', { name: 'Undo dose confirmation' }).waitFor();
  await patientScreen('Dose recorded');
  await clock.getByRole('button', { name: 'Trigger repeat' }).click();
  assert.equal(await patient.getByRole('region', { name: 'Already taken?' }).count(), 0);
  await patient.getByRole('button', { name: 'Undo dose confirmation' }).click();
  await patient.getByRole('region', { name: 'Dose due' }).waitFor();
  await clock.getByRole('button', { name: 'Trigger expiry' }).click();
  await patient.getByRole('region', { name: 'Expired dose review' }).waitFor();
  await patientScreen('Expired dose review');
  assert.equal(await patient.locator('.patient-pills').count(), 0);
  await patient.getByRole('button', { name: 'I did not take it' }).click();
  await patient.getByRole('button', { name: 'Open dose history' }).click();
  await patient.getByRole('complementary', { name: 'Read-only dose history' }).waitFor();
  await patientScreen('Read-only dose history');
  await patient.getByRole('button', { name: 'Back to routine' }).click();

  await patient.waitForFunction(() => navigator.serviceWorker.controller !== null);
  await context.setOffline(true);
  await patient.reload();
  await patient.getByRole('region', { name: 'Waiting for next dose' }).waitFor();
  await patientScreen('Waiting for next dose');
  for (const option of languages) {
    await patient.getByRole('button', { name: 'Change language' }).click();
    await choose(option);
    const [code] = option;
    const replay = patient.waitForResponse((response) => response.url().endsWith(`/audio/${code}/state_idle_ok.mp3`));
    await patient.getByRole('button', { name: 'Replay audio' }).click();
    assert.equal((await replay).fromServiceWorker(), true);
  }
  const art = (await readdir(new URL('pictograms/', publicDir))).filter((name) => name.endsWith('.svg'));
  const assets = await patient.evaluate(async (names) => {
    const audio = new AudioContext();
    const cache = await caches.open((await caches.keys()).find((name) => name.startsWith('maatra-patient-')));
    const requests = await cache.keys();
    const icons = await Promise.all(names.map(async (name) => (await fetch(`/pictograms/${name}`)).ok));
    const clips = requests.filter((request) => new URL(request.url).pathname.endsWith('.mp3'));
    for (const clip of clips) {
      const response = await fetch(clip.url);
      const decoded = await audio.decodeAudioData(await response.arrayBuffer());
      if (!decoded.length) throw new Error(`Empty audio: ${clip.url}`);
    }
    await audio.close();
    const network = await fetch('/api/health').then(() => true, () => false);
    return { icons: icons.filter(Boolean).length, clips: clips.length, network };
  }, art);
  const audioCount = (await Promise.all(languages.map(([code]) => readdir(new URL(`audio/${code}/`, publicDir)))))
    .flat().filter((file) => file.endsWith('.mp3')).length;
  assert.deepEqual(assets, { icons: art.length, clips: audioCount, network: false });
  await snapshot(patient, '04-offline');
  elapsed(`Offline routine, replay, and cache (${art.length} SVGs, ${audioCount} MP3s)`);

  await patient.evaluate(() => new Promise((resolve, reject) => {
    const request = indexedDB.open('maatra-patient', 1);
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result;
      const transaction = db.transaction('routine', 'readwrite');
      const store = transaction.objectStore('routine');
      const read = store.get('mock');
      read.onsuccess = () => {
        const record = read.result;
        record.envelope.raw_payload += ' ';
        store.put(record, 'mock');
      };
      transaction.oncomplete = () => { db.close(); resolve(); };
      transaction.onerror = () => reject(transaction.error);
    };
  }));
  await patient.reload();
  await patient.getByRole('region', { name: 'Plan could not be verified' }).waitFor();
  await patientScreen('Plan could not be verified');
  await snapshot(patient, '05-tamper-refused');
  elapsed('Tampered plan refused offline');
  assert.ok(performance.now() - started < 210_000, 'The four-scene walkthrough exceeded 3.5 minutes');
} finally {
  await context.close();
  if (evidence) {
    for (const [page, role] of [[patient, 'patient'], [pharmacy, 'pharmacist']]) {
      const video = page.video();
      await video.saveAs(join(evidence, `${role}-walkthrough.webm`));
      await video.delete();
    }
  }
  await browser.close();
}
