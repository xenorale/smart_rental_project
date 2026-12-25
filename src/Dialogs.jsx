import React, { useEffect, useId, useRef, useState } from 'react';
import { ArrowUpRight, Car, Download, Footprints, Heart, MapPin, Search, Sparkles, Trash2, X } from 'lucide-react';
import { api, autofetchCian, clearImport, importListings, mapsRoute, money, placeReviews, roomName, yandexMapsLink } from './api';

export function Modal({ title, onClose, children, className = '' }) {
  const dialog = useRef(null);
  const titleId = useId();
  useEffect(() => { dialog.current.showModal(); }, []);
  return (
    <dialog ref={dialog} aria-labelledby={titleId} className={'modal ' + className}
      onCancel={event => { event.preventDefault(); onClose(); }}
      onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="modal-inner">
        <div className="modal-heading">
          <h2 id={titleId}>{title}</h2>
          <button className="icon-button" aria-label="Закрыть" onClick={onClose}><X size={22} /></button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function PointEditor({ editor, places, canRemove, onClose, onSave, onRemove, onPick }) {
  const [point, setPoint] = useState(editor.point);
  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState(null);
  const change = (key, value) => setPoint(p => ({ ...p, [key]: value }));
  const isPreset = places.some(p => p.lat === point.lat && p.lon === point.lon);
  const canSubmit = point.name.trim() && Number.isFinite(point.lat) && Number.isInteger(Number(point.limit)) && point.limit >= 1 && point.limit <= 90;

  useEffect(() => {
    if (!query.trim()) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api('/places?q=' + encodeURIComponent(query.trim()), { signal: controller.signal })
        .then(setSuggestions).catch(error => { if (error.name !== 'AbortError') setSuggestions([]); });
    }, 180);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query]);

  const options = query.trim() ? suggestions : [
    ...['kolts24', 'gallery', 'arena'].map(id => places.find(place => place.id === id)),
    ...places.filter(place => !['kolts24', 'gallery', 'arena'].includes(place.id)),
  ].filter(Boolean);

  return (
    <Modal title={editor.isNew ? 'Новая точка' : 'Изменить точку'} onClose={onClose}>
      <form className="point-editor" onSubmit={event => {
        event.preventDefault();
        if (canSubmit) onSave({ ...point, name: point.name.trim(), limit: Number(point.limit) });
      }}>
        <fieldset>
          <legend>Куда нужно добираться</legend>
          <label className="place-search"><Search size={17} />
            <input type="search" aria-label="Адрес или место" value={query} maxLength={80} placeholder="Улица, номер дома или место"
              onChange={event => { setSuggestions(null); setQuery(event.target.value); }} />
          </label>
          <div className="place-list" aria-label="Подсказки адресов">
            {options?.map(place => <button key={place.id} type="button"
              className={point.lat === place.lat && point.lon === place.lon ? 'selected' : ''}
              onClick={() => setPoint(p => ({ ...p, name: place.name, lat: place.lat, lon: place.lon }))}>
              <MapPin size={16} /><span>{place.name}<small>{place.hint}</small></span>
            </button>)}
            {options?.length === 0 && <p>Адрес не найден. Уточните запрос или выберите точку на карте</p>}
            {!options && <p role="status">Ищем адрес…</p>}
          </div>
          <button className="secondary-button map-pick-button" type="button" onClick={() => onPick(point)}>
            <MapPin size={17} /> {isPreset || !Number.isFinite(point.lat) ? 'Выбрать на карте' : 'Перенести точку на карте'}
          </button>
          {Number.isFinite(point.lat) && !isPreset && <label className="field">Название точки
            <input value={point.name} maxLength={80} required onChange={event => change('name', event.target.value)} />
          </label>}
        </fieldset>
        <div className="editor-settings">
          <fieldset>
            <legend>Как добираться</legend>
            <div className="segmented">
              <button type="button" aria-pressed={point.mode === 'walk'} onClick={() => change('mode', 'walk')}><Footprints size={17} /> Пешком</button>
              <button type="button" aria-pressed={point.mode === 'car'} onClick={() => change('mode', 'car')}><Car size={17} /> На машине</button>
            </div>
          </fieldset>
          <label className="field">Макс. минут
            <input type="number" min="1" max="90" required value={point.limit} onChange={event => change('limit', event.target.value)} />
          </label>
        </div>
        <div className="modal-actions">
          {canRemove && <button className="text-button" type="button" onClick={onRemove}>Удалить точку</button>}
          <button className="primary-button" disabled={!canSubmit}>Сохранить</button>
        </div>
      </form>
    </Modal>
  );
}

const sections = [['flat', 'Квартира'], ['building', 'Дом'], ['district', 'Район']];

export function ImportDialog({ sources, onClose, onDone }) {
  const [source, setSource] = useState(sources[0]?.id ?? 'cian');
  const [url, setUrl] = useState('');
  const [html, setHtml] = useState('');
  const [pending, setPending] = useState(false);
  const [autoPending, setAutoPending] = useState(false);
  const [error, setError] = useState('');
  const importedTotal = sources.reduce((sum, item) => sum + item.imported, 0);

  async function submit(event) {
    event.preventDefault();
    setPending(true);
    setError('');
    try {
      const result = await importListings({ source, url: url.trim() || null, html: html.trim() || null });
      onDone(result);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setPending(false);
    }
  }

  async function autofetch() {
    setAutoPending(true);
    setError('');
    try {
      const result = await autofetchCian(1);
      onDone(result);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setAutoPending(false);
    }
  }

  async function remove() {
    setPending(true);
    try {
      await clearImport();
      onDone({ imported: 0, skipped: 0, total: 0, cleared: true });
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setPending(false);
    }
  }

  const chosen = sources.find(item => item.id === source);
  return (
    <Modal title="Импорт объявлений" onClose={onClose} className="import-modal">
      <form onSubmit={submit} className="import-form">
        <p className="import-hint">
          Cian и Avito закрывают страницы от автоматических запросов. Самый надёжный способ: откройте выдачу
          площадки в браузере, сохраните страницу (Ctrl+S) и вставьте её HTML сюда. Можно также просто дать ссылку —
          сервер попробует загрузить её сам.
        </p>
        <button type="button" className="primary-button auto-fetch-button" onClick={autofetch} disabled={pending || autoPending}>
          <Download size={16} /> {autoPending ? 'Открываем браузер и собираем Cian…' : 'Автоматически собрать с Циана'}
        </button>
        <p className="import-hint small">
          Сервер откроет страницу Циана в настоящем браузере и добавит свежие объявления с адресами и координатами.
        </p>
        <div className="segmented import-sources" role="group" aria-label="Площадка">
          {sources.map(item => <button key={item.id} type="button" aria-pressed={source === item.id} onClick={() => setSource(item.id)}>
            {item.label}{item.imported > 0 && <b>{item.imported}</b>}
          </button>)}
        </div>
        <label className="field">Ссылка на выдачу
          <input type="url" value={url} maxLength={500} placeholder={chosen?.url} onChange={event => setUrl(event.target.value)} />
        </label>
        <label className="field">HTML сохранённой страницы
          <textarea value={html} rows={5} maxLength={2_000_000} placeholder="Можно оставить пустым, если дали ссылку"
            onChange={event => setHtml(event.target.value)} />
        </label>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="modal-actions import-actions">
          {importedTotal > 0 && <button type="button" className="text-button" onClick={remove} disabled={pending}><Trash2 size={15} /> Очистить импорт</button>}
          <button type="submit" className="primary-button" disabled={pending || (!url.trim() && !html.trim())}>
            <Download size={16} /> {pending ? 'Загружаем…' : 'Импортировать'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function SummaryBlock({ result }) {
  return <div className="review-summary" aria-live="polite">
    {[['pros', 'Плюсы'], ['cons', 'Минусы']].map(([key, title]) => <div key={key}>
      <strong>{title}</strong>
      {result[key].length ? result[key].map(item => <p key={item.source}>«{item.quote}» <small>Отзыв {item.source}</small></p>) : <p>Недостаточно данных</p>}
    </div>)}
    <small>Локальная модель {result.model}</small>
  </div>;
}

function PlaceReviews({ address }) {
  const [data, setData] = useState(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function collect() {
    setPending(true);
    setError('');
    try {
      setData(await placeReviews(address, true));
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setPending(false);
    }
  }

  return <section className="review-section place-reviews" aria-label="Район вокруг дома">
    <h3><MapPin size={19} /> Что рядом с домом</h3>
    <p>Организации рядом с адресом и их рейтинги на Яндекс Картах — косвенный показатель удобства района.
      Публичных отзывов о конкретных домах нет (2ГИС блокирует ботов), поэтому показываем живые данные о окружении.</p>
    {!data && <button type="button" className="secondary-button" onClick={collect} disabled={pending}>
      {pending ? 'Открываем Яндекс Карты…' : 'Показать окружение'} <ArrowUpRight size={16} />
    </button>}
    {error && <p className="error" role="alert">{error}</p>}
    {data && <>
      {data.organizations.length ? data.organizations.map(organization => <article key={organization.url} className="place-org">
        <div className="place-org-heading">
          <strong>{organization.name}</strong>
          {organization.rating != null && <span className="place-rating">★ {organization.rating.toFixed(1)}</span>}
          <small>{organization.reviewCount} отзывов</small>
        </div>
        <a className="route-link" href={organization.url} target="_blank" rel="noreferrer"
          aria-label={'Отзывы на Яндекс Картах: ' + organization.name}>Отзывы на Яндекс Картах <ArrowUpRight size={13} /></a>
        {organization.reviews.slice(0, 2).map((review, index) => <p key={index}>«{review.length > 180 ? review.slice(0, 180) + '…' : review}»</p>)}
      </article>) : <p>Яндекс не нашёл организаций рядом с этим адресом</p>}
      {data.summary && <SummaryBlock result={data.summary} />}
    </>}
  </section>;
}

function PropertyNotes({ homeId, address }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [scope, setScope] = useState('flat');
  const [summary, setSummary] = useState({});
  const [pending, setPending] = useState(null);
  const [errors, setErrors] = useState({});
  const summaryRequest = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    api('/homes/' + homeId, { signal: controller.signal }).then(value => setData(value.sections))
      .catch(error => { if (error.name !== 'AbortError') setError(error.message); });
    return () => { controller.abort(); summaryRequest.current?.abort(); };
  }, [homeId]);

  async function summarize() {
    setPending(scope);
    setErrors(previous => ({ ...previous, [scope]: '' }));
    const controller = new AbortController();
    summaryRequest.current = controller;
    try {
      const value = await api('/homes/' + homeId + '/summary?scope=' + scope, { method: 'POST', signal: controller.signal });
      setSummary(previous => ({ ...previous, [scope]: value }));
    } catch (error) {
      if (!controller.signal.aborted) setErrors(previous => ({ ...previous, [scope]: error.message }));
    } finally {
      if (!controller.signal.aborted) setPending(null);
    }
  }

  const current = data?.[scope];
  const result = summary[scope];
  return <section className="property-notes" aria-label="Квартира, дом и район">
    <div className="section-tabs" role="group" aria-label="Что посмотреть">
      {sections.map(([key, label]) => <button key={key} type="button" aria-pressed={scope === key} onClick={() => setScope(key)}>{label}</button>)}
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {current && <>
      <dl className="fact-list">
        {current.facts.map(fact => <div key={fact.label}>
          <dt>{fact.label}</dt>
          <dd>{fact.osm ? <a href={fact.osm} target="_blank" rel="noreferrer" title="Объект на OpenStreetMap">{fact.value} <ArrowUpRight size={13} /></a> : fact.value}</dd>
        </div>)}
      </dl>
      {scope === 'district' && current.facts.some(fact => fact.osm) && <p className="nearby-note">Расстояния по прямой · OpenStreetMap</p>}
      <section className="review-section">
        <h3><Sparkles size={19} /> Что пишут</h3>
        <p>Демонстрационные отзывы</p>
        {!result && !!current.reviews.length && <button className="secondary-button" onClick={summarize} disabled={pending !== null}>
          {pending === scope ? 'Читаем отзывы…' : 'Сделать сводку'} <ArrowUpRight size={16} />
        </button>}
        {errors[scope] && <p className="error" role="alert">{errors[scope]}</p>}
        {result && <SummaryBlock result={result} />}
        <details className="raw-reviews" key={scope}>
          <summary>Исходные отзывы</summary>
          {current.reviews.length ? <ol>{current.reviews.map(review => <li key={review}>{review}</li>)}</ol> : <p>Отзывов пока нет</p>}
        </details>
      </section>
      {scope === 'building' && address && <PlaceReviews address={address} />}
    </>}
  </section>;
}

export function HomeDetails({ home, points, saved, onSave, onClose }) {
  return (
    <Modal title={home.address} onClose={onClose} className="home-modal">
      {home.photo
        ? <img className="detail-photo" src={home.photo} alt="Пример интерьера" />
        : <div className="detail-photo photo-placeholder" role="img" aria-label="Фото нет"><MapPin size={26} /><span>Фото объявления не импортировано</span></div>}
      <div className="detail-price">
        <div>
          <strong>{money(home.price)}</strong> <span>/ мес.</span>
          <p>{roomName(home.rooms)}{home.area != null ? ` · ${home.area} м²` : ''} · этаж {home.floor}{home.source && home.source !== 'demo' ? ` · ${home.source === 'cian' ? 'Cian' : 'Avito'}` : ''}</p>
          {home.url && <a className="route-link" href={home.url} target="_blank" rel="noreferrer">Исходное объявление <ArrowUpRight size={13} /></a>}
          <a className="route-link" href={yandexMapsLink(home.address)} target="_blank" rel="noreferrer"
            aria-label={'Адрес на Яндекс Картах: ' + home.address}>Адрес на Яндекс Картах <ArrowUpRight size={13} /></a>
        </div>
        <button className={'icon-button favorite' + (saved ? ' saved' : '')}
          aria-label={saved ? 'Убрать из избранного' : 'В избранное'} aria-pressed={saved} onClick={onSave}><Heart size={20} /></button>
      </div>
      {home.times?.length > 0 && <div className="detail-routes">
        <h3>Время в пути</h3>
        {home.times.map((time, index) => {
          const point = points[index];
          return <div key={index}>
            <span className={'point-index marker-' + index}>{index + 1}</span>
            <span>{point?.name || 'Точка ' + (index + 1)}</span>
            <strong>{time} мин</strong>
            {point && <a className="route-link" href={mapsRoute(home, point)} target="_blank" rel="noreferrer"
              aria-label={'Маршрут в Яндекс Картах: ' + point.name}>На карте <ArrowUpRight size={13} /></a>}
          </div>;
        })}
        <p>{home.routeSource === 'traffic' ? 'Автомобильное время с пробками на момент подбора' : 'Расчёт по OpenStreetMap, без учёта пробок'}</p>
      </div>}
      {home.offers.length > 1 && <details className="detail-offers">
        <summary>{home.offers.length} объявления об этой квартире <ArrowUpRight size={15} /></summary>
        {home.offers.map(offer => <div key={offer.name}>{offer.name}<strong>{money(offer.price)}</strong></div>)}
      </details>}
      <PropertyNotes homeId={home.id} address={home.address} />
    </Modal>
  );
}
