#!/usr/bin/env node
/**
 * Автопарсинг Циана через реальный браузер (Playwright + системный Chrome).
 * Обходит антибот, потому что заходит настоящий браузер с живым IP.
 *
 * Использование: node scripts/fetch-cian.cjs [--pages=N] [--headless]
 * По умолчанию headful: Cian детектит headless-браузеры и не отдаёт объявления.
 * Вывод: JSON { ok, blocked, offers: [{ text, url, photo }] }
 */
const { chromium } = require('@playwright/test');

const argv = process.argv.slice(2);
const pagesOption = argv.find(argument => argument.startsWith('--pages='));
const pages = Math.min(Math.max(parseInt(pagesOption ? pagesOption.slice(8) : '1', 10) || 1, 1), 3);
const headless = argv.includes('--headless');
const CHROME = process.env.RENTAL_CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const SEARCH = 'https://cian.ru/cat.php?engine_version=2&deal_type=rent&offer_type=flat&region=4713';

function result(payload) {
  console.log(JSON.stringify(payload));
}

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, headless });
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
  const offers = [];
  let blocked = false;
  let failure = null;
  try {
    for (let number = 1; number <= pages && !blocked; number++) {
      await page.goto(SEARCH + '&p=' + number, { waitUntil: 'domcontentloaded', timeout: 60000 });
      try {
        await page.waitForFunction(() => document.querySelectorAll('article').length > 2, { timeout: 30000 });
      } catch { /* страница могла не дойти до карточек — проверим ниже */ }
      const title = await page.title();
      const head = (await page.content()).slice(0, 8000);
      if (/робот|captcha|доступ ограничен/i.test(title) || /робот|подтвердите, что вы не|пройдите проверку|не с ботом/i.test(head)) {
        blocked = true;
        failure = 'Cian временно требует проверку браузером — повторите через несколько минут или импортируйте HTML вручную';
        break;
      }
      const extract = () => page.evaluate(() => [...document.querySelectorAll('article')]
        .map(node => {
          const link = node.querySelector('a[href*="/offer/"], a[href*="/sale/"]');
          const photo = [...node.querySelectorAll('img')]
            .map(image => image.currentSrc || image.src || image.getAttribute('data-src') || '')
            .find(source => /^https?:/.test(source) && !/placeholder|sprite|logo/i.test(source));
          return {
            text: node.innerText,
            url: link ? link.href : null,
            links: [...node.querySelectorAll('a')].map(anchor => anchor.href).filter(Boolean).slice(0, 8),
            photo: photo || null,
          };
        })
        .filter(card => card.text.length > 40 && (card.url || /₽/.test(card.text))));
      let batch = await extract();
      if (!batch.length && number === 1) {
        // Карточки могли отрисоваться позже — одна повторная попытка
        await page.waitForTimeout(12000);
        batch = await extract();
        if (!batch.length) failure = 'На странице нет объявлений — возможно, сработала защита';
      }
      if (!batch.length) break;
      offers.push(...batch);
      if (number < pages) await page.waitForTimeout(2500);
    }
  } catch (error) {
    failure = error.message;
  }
  await browser.close();
  result({ ok: !blocked && !failure, blocked, failure, offers });
})().catch(error => {
  result({ ok: false, blocked: true, failure: error.message, offers: [] });
});