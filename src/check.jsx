import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight, ArrowRight, MapPin, Search, Plus} from 'lucide-react'
import '@fontsource-variable/manrope'
import './check.css'

async function request(path, data) {
  const res = await fetch('/api/' + path, data && {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  })
  if (!res.ok) throw Error()
  return res.json()
}

function Evidence({index, flat, district}) {
  const [results, setResults] = useState(null)
  const [extra,setExtra] = useState('')
  const [summary,setSummary] = useState(null)
  async function analyse(items) {
    setSummary('Идёт локальный разбор…')
    try { setSummary(await request('analyse',items.map(i=>i.text))) }
    catch { setSummary('Не удалось получить точные цитаты. Проверьте тексты ниже и запуск Ollama.') }
  }
  useEffect(()=>{
    let active=true
    request('evidence',{index,flat,district}).then(data=>{
      if(!active)return
      setResults(data)
      if(data.items.length) analyse(data.items)
    }).catch(()=>setResults({failed:true,items:[]}))
    return ()=>{active=false}
  },[])
  if(!results)return <p role="status">Ищем упоминания в сети…</p>
  return <>
    <p>{results.manual?'Ваши отзывы':results.failed?'Поиск не вернул ответ. Можно добавить отзыв вручную.':results.items.length?'Фрагменты поисковой выдачи. Проверьте контекст в источниках.':'Упоминаний с точным совпадением не нашли.'}</p>
    {results.query && <a href={'https://yandex.ru/search/?text='+encodeURIComponent(results.query)} target="_blank" rel="noreferrer">Проверить в Яндексе ↗</a>}
    <div aria-live="polite">{typeof summary==='string'?<p>{summary}</p>:summary && <>
      <h3>Разбор цитат · {summary.model}</h3>
      {['pros','cons'].map(k=>summary[k].map(i=><p key={i.source}><b>{k==='pros'?'Плюс':'Минус'}</b> · «{i.quote}» [{i.source}]</p>))}
    </>}</div>
    {results.items.map((i,n)=><p key={n}>[{n+1}] {i.text} {i.url?<a href={i.url} target="_blank" rel="noreferrer">Источник ↗</a>:'· Ваш текст'}</p>)}
    <details><summary>Добавить отзывы для локального разбора</summary>
      <textarea aria-label="Отзывы" placeholder="По одному отзыву на строку, до 6 строк по 450 знаков" value={extra} onChange={e=>setExtra(e.target.value)}/>
      <button disabled={!extra.trim() || extra.trim().split('\n').length>6 || extra.split('\n').some(s=>s.length>450) || summary==='Идёт локальный разбор…'} onClick={()=>{
        const items=extra.trim().split('\n').filter(s=>s.trim()).map(text=>({text}))
        setResults({items,manual:true})
        analyse(items)
      }}>Разобрать только мои тексты</button>
    </details>
  </>
}

function Report({address}) {
  const [area,setArea]=useState(null)
  const [tab,setTab]=useState('Дом')
  const [flat,setFlat]=useState('')
  const [unit,setUnit]=useState('')
  const [district,setDistrict]=useState('')
  useEffect(()=>{
    request('area/'+address.id).then(setArea).catch(()=>setArea({error:true}))
    document.getElementById('report').scrollIntoView()
  },[])
  return <section id="report">
    <h2>{address.name}</h2>
    <a target="_blank" rel="noreferrer" href={'https://yandex.ru/maps/193/voronezh/?text='+encodeURIComponent('Воронеж, '+address.name)}>Открыть в Яндекс Картах ↗</a>
    <div className="columns"><div>
      {['Дом','Квартира','Район'].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>setTab(t)}>{t}</button>)}
      {tab==='Квартира' && <form onSubmit={e=>{e.preventDefault();setUnit(flat)}}>
        <p>При поиске номер квартиры вместе с адресом уйдёт во внешние поисковые системы.</p>
        <input aria-label="Квартира" required pattern="[0-9]{1,5}" placeholder="Номер квартиры" value={flat} onChange={e=>{setFlat(e.target.value); setUnit('')}}/>
        <button>Искать по квартире</button></form>}
      {tab==='Район' && <p><select aria-label="Район" value={district} onChange={e=>setDistrict(e.target.value)}><option value="">Выберите район</option>{area?.districts?.map(d=><option key={d}>{d}</option>)}</select></p>}
      {(tab==='Дом'||(tab==='Квартира'?unit:district)) && <Evidence key={tab+unit+district} index={address.id} flat={tab==='Квартира'?unit:''} district={tab==='Район'?district:''}/>}
    </div><aside><h3>Рядом с домом</h3>
      {area?.places?.map(i=><p key={i.label}>{i.label}<br/><a href={i.osm} target="_blank" rel="noreferrer">{i.value} ↗</a></p>)}
      {area && !area.places?.length && <p>Нет данных о местах рядом</p>}
      <small>По прямой в пределах 1,5 км · © OpenStreetMap</small>
      <h3>Парковка</h3><p>Платность у дома не подтверждена. Сверьте участок улицы с городской картой.</p>
      <a href="https://vrnparking.ru/ru/" target="_blank" rel="noreferrer">Парковки Воронежа ↗</a>
    </aside></div>
  </section>
}

function App(){
  const [q,setQ]=useState('')
  const [options,setOptions]=useState([])
  const [error,setError]=useState('')
  const [address,setAddress]=useState(null)
  const [focus,setFocus]=useState(false)
  useEffect(()=>{
    let active=true
    if(q.trim().length<2 || address)return
    const timer=setTimeout(()=>request('addresses?q='+encodeURIComponent(q)).then(rows=>{
      if(active)setOptions(rows)
    }).catch(()=>{if(active)setError('Справочник недоступен')}),180)
    return ()=>{active=false;clearTimeout(timer)}
  },[q,address])
  function choose(a){setQ(a.name); setOptions([]);setError('');setAddress(a)}
  return <>
    <header><a className="logo" href="/"><img src="/icon.svg" width="36" alt=""/>ближе.</a><a href="#how">Как это работает</a><a href="#faq">Вопросы</a><span><MapPin size={17}/> Воронеж</span></header>
    <main>
      <div className="hero">
        <h1>Как здесь<br/><em>живётся?</em></h1>
        <p>Узнайте, что пишут о доме и районе,<br/>и проверьте, что есть рядом</p>
        <form className="search" onFocus={()=>setFocus(true)} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setFocus(false)}} onSubmit={async e=>{
          e.preventDefault()
          if(address)return document.getElementById('report').scrollIntoView()
          const input=e.currentTarget.querySelector('input')
          const value=input.value
          try{
            const rows=await request('addresses?q='+encodeURIComponent(value))
            if(input.value!==value)return
            if(rows.length===1 || rows[0]?.name.toLowerCase()===value.toLowerCase())choose(rows[0])
            else setError(rows.length?'Уточните дом в списке':'Дом не найден. Проверьте улицу и номер.')
          }catch{setError('Справочник недоступен')}
        }}>
          <Search size={22}/><input aria-label="Адрес" autoComplete="off" required minLength={2} maxLength={100} placeholder="Улица и номер дома" value={q} onKeyDown={e=>{if(e.key==='Escape')setFocus(false)}} onChange={e=>{setQ(e.target.value);setAddress(null);setOptions([]);setError('');setFocus(true)}}/>
          <button>Проверить <ArrowUpRight size={22}/></button>
          {focus && options.length>0 && <div className="options">{options.map(a=><button type="button" key={a.id} onClick={()=>choose(a)}>{a.name}</button>)}</div>}
        </form>
        {error?<p role="alert">{error}</p>:<button className="example" onClick={()=>{setAddress(null);setQ('Кольцовская улица, 10');setError('');document.querySelector('.search input').focus()}}>Например, <u>Кольцовская, 10</u></button>}
      </div>
      {address && <Report key={address.id} address={address}/>}
      <section id="how"><h2>Что узнаете о жилье</h2>
        <div className="topics">{[['Квартира','Проверьте упоминания конкретной квартиры или добавьте отзывы вручную.'],['Дом','Посмотрите, что пишут о подъезде, слышимости и дворе.'],['Район','Найдите ближайшие остановки, магазины и парки. Сравните с отзывами жителей.']].map(([title,desc],i)=><details key={title}><summary><small>0{i+1} /</small>{title}<Plus/></summary><p>{desc}</p></details>)}</div>
      </section>
      <section id="faq"><h2>Вопросы</h2>
        <details><summary>Откуда данные?</summary><p>Адрес дома передаём поисковикам. Проверяем фрагменты выдачи, где встречается адрес. Там могут быть объявления и чужие мнения. Номер квартиры отправляем только при отдельном поиске по квартире.</p></details>
        <details><summary>Как работает разбор?</summary><p>Локальная модель выделяет плюсы и минусы. Показываем только цитаты, найденные в исходном тексте. Модель может ошибиться со смыслом. Добавленные вручную отзывы обрабатываются локально.</p></details>
      </section>
    </main><footer>ближе. <a href="#top">Наверх ↑</a></footer>
  </>
}
createRoot(document.getElementById('root')).render(<App/>)
