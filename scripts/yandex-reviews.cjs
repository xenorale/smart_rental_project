#!/usr/bin/env node
/**
 * Отзывы о месте из Яндекс Карт без API-ключа.
 *
 * Открывает карты в настоящем браузере (headless Яндекс детектит), находит
 * координаты адреса и организации рядом, затем собирает отзывы с их
 * серверных страниц /reviews/.
 *
 * Использование: node scripts/yandex-reviews.cjs "<адрес>"
 * Вывод: JSON { ok, address, coords, organizations: [{name, url, rating, reviewCount, reviews}] }
 */
const { chromium } = require('@playwright/test');

const CHROME = process.env.RENTAL_CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const address = process.argv[2];

function result(payload) {
  console.log(JSON.stringify(payload));
}

if (!address || address.trim().length < 5) {
  result({ ok: false, failure: 'Нужен адрес places для поиска' });
} else {
  (async () => {
    const browser = await chromium.launch({ executablePath: CHROME, headless: false });
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'ru-RU' });
    const page = await context.newPage();
    const output = { ok: false, address: address.trim(), coords: null, organizations: [], failure: null };
    try {
      // Главная страница нужна, чтобы получить куки Яндекса до поиска
      await page.goto('https://yandex.ru/maps/', { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForTimeout(3000);
      await page.goto('https://yandex.ru/maps/?text=' + encodeURIComponent(address.trim() + ' Воронеж'), { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForTimeout(7000);
      const found = await page.evaluate(() => {
        const body = document.body.innerText || '';
        const coords = body.match(/Координаты:\s*([\d.]+),\s*([\d.]+)/);
        const links = [...new Set([...document.querySelectorAll('a[href*="/maps/org/"]')]
          .map(anchor => anchor.href.split('?')[0].replace(/\/(gallery|reviews|photos)\/?$/, '').replace(/\/$/, '')))];
        return {
          coords: coords ? [parseFloat(coords[1]), parseFloat(coords[2])] : null,
          links: links.slice(0, 6),
          captcha: /captcha/i.test(body.slice(0, 3000)),
        };
      });
      output.coords = found.coords;
      if (found.captcha) output.failure = 'Яндекс показал капчу — повторите позже';
      for (const link of found.links.slice(0, 3)) {
        await page.goto(link + '/reviews/', { waitUntil: 'domcontentloaded', timeout: 60000 });
        await page.waitForTimeout(6000);
        const organization = await page.evaluate(() => {
          const title = document.title.match(/Отзывы о «(.+?)»/);
          const body = document.body.innerText || '';
          const count = body.match(/(\d+)\s*отзыв/);
          const rating = body.match(/Рейтинг\s*\n?\s*([\d][.,]\d)/);
          const reviews = [...new Set([...document.querySelectorAll('[class*="review-text"], [itemprop="reviewBody"]')]
            .map(node => (node.innerText || '').replace(/\nещё[\s\S]*$/, '').replace(/\s+/g, ' ').trim())
            .filter(text => text.length > 30))].slice(0, 6);
          return {
            name: title ? title[1] : null,
            url: location.href.split('?')[0],
            rating: rating ? parseFloat(rating[1].replace(',', '.')) : null,
            reviewCount: count ? parseInt(count[1], 10) : 0,
            reviews,
          };
        });
        if (organization.name || organization.reviews.length) output.organizations.push(organization);
      }
      output.ok = output.organizations.length > 0 || output.coords !== null;
    } catch (error) {
      output.failure = error.message;
    }
    await browser.close();
    result(output);
  })().catch(error => result({ ok: false, failure: error.message }));
}