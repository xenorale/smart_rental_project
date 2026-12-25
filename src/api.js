const HUMAN_ERRORS = {
  'Input should be a valid integer': 'Введите целое число',
  'Input should be a valid number': 'Введите число',
  'Input should be greater than or equal to 0': 'Значение не может быть меньше нуля',
  'Input should be greater than or equal to 1': 'Значение должно быть не меньше 1',
  'Input should be less than or equal to 90': 'Не больше 90 минут',
  'String should have at least 1 character': 'Заполните обязательное поле',
  'String should have at most 80 characters': 'Слишком длинное значение',
  'Object parsed from boolean instead of dict': 'Некорректные данные запроса',
};

function describeError(result) {
  const detail = result.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    const messages = detail.map(item => {
      const text = item.msg || '';
      const tail = text.split(', ').pop();
      return HUMAN_ERRORS[tail] || (tail && /[а-я]/i.test(tail) ? tail : '');
    }).filter(Boolean);
    if (messages.length) return [...new Set(messages)].join('. ');
  }
  return 'Не удалось загрузить данные. Попробуйте ещё раз';
}

export async function api(path, options = {}) {
  const response = await fetch('/api' + path, options);
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    throw new Error(describeError(result));
  }
  return response.json();
}

export function searchHomes(query, signal) {
  return api('/search', {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(query),
  });
}

export function importListings(payload, signal) {
  return api('/import', {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function clearImport(signal) {
  return api('/import', { method: 'DELETE', signal });
}

export function autofetchCian(pages = 1, signal) {
  return api('/autofetch?pages=' + pages, { method: 'POST', signal });
}

export function placeReviews(address, withSummary = false, signal) {
  return api('/places/reviews?address=' + encodeURIComponent(address) + '&with_summary=' + (withSummary ? 1 : 0), { signal });
}

export function yandexMapsLink(address) {
  const query = /воронеж/i.test(address) ? address : address + ', Воронеж';
  return 'https://yandex.ru/maps/?text=' + encodeURIComponent(query);
}

export const money = value => new Intl.NumberFormat('ru-RU').format(value) + ' ₽';
export const roomName = rooms => rooms === 0 ? 'Студия' : rooms === null || rooms === undefined ? 'Комнаты не указаны' : rooms + '-комнатная';

export function mapsRoute(home, point) {
  const params = new URLSearchParams({
    rtext: home.lat + ',' + home.lon + '~' + point.lat + ',' + point.lon,
    rtt: point.mode === 'car' ? 'auto' : 'pd',
  });
  return 'https://yandex.ru/maps/?' + params;
}