import {Compare,defaults,useLocal} from './Compare'
import {Area, Passport, Visit} from './Area'
import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight, ArrowRight, MapPin, Search, Plus} from 'lucide-react'
import '@fontsource-variable/onest'
import '@fontsource-variable/unbounded'
import './check.css'

async function request(path, data) {
  const res = await fetch('/api/' + path, data && {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  })
  if (!res.ok) throw Error()
  return res.json()
}

function Digest({index,district,days}) {
  const [data,setData]=useState(null)
  const [attempt,retry]=useState(0)
  useEffect(()=>{
    let active=true
    setData(null)
    request('updates/'+index+'?days='+days+(district?'&nearby=true':'')+'&district='+encodeURIComponent(district)).then(r=>{
      if(active)setData(r)
    }).catch(()=>{if(active)setData({error:true})})
    return ()=>{active=false}
  },[index,district,days,attempt])
  if(!data)return <p role="status">Проверяем источники и готовим сводку…</p>
  if(data.error || data.unavailable)return <p>{data.unavailable?'Материалы найдены, но локальная модель не завершила разбор.':'Не удалось получить сводку.'} <button onClick={()=>retry(attempt+1)}>Повторить</button></p>
  const answered=data.checks.filter(c=>!c.error).length
  const groups=data.groups || []
  const labels={better:'Что улучшилось',problem:'С чем столкнулись жители',repair:'Ремонт и восстановление',plan:'Что планировали'}
  const checked=data.checks.reduce((sum,c)=>sum+c.count,0)
  return <div className="digest">
    <h4>{data.target}</h4>
    {district && <small>В сводке только публикации с распознанным адресом в радиусе 3 км по прямой. </small>}
    <small>За {days} дней · проверено записей: {checked}. Доступна только часть архива.</small>
    {data.archived>0 && <p>Из локального архива · {data.archived}</p>}
    {data.archive_error && <p>Архив недоступен. Показываем только текущий поиск.</p>}
    {!answered && !groups.length?<p>Источники не ответили. Оценить ситуацию пока нельзя.</p>:!groups.length?
      <p>{data.matched?'Нашли упоминания, но не смогли уверенно определить, что изменилось.':'Недостаточно данных для вывода об улучшениях или перебоях.'} {district?'Это не означает, что в районе ничего не происходило.':'Соседние дома и корпуса в сводку не входят.'}</p>:<>
      {Object.entries(labels).map(([kind,label])=>groups.some(g=>g.kind===kind) && <section className="outcome" key={kind}>
        <h5>{label}</h5>
        {groups.filter(g=>g.kind===kind).map(g=><article key={g.topic+g.summary}>
        <b>{g.topic}</b><p>{g.summary}</p>
        <small>Публикации · {[...new Set(g.sources.map(i=>i.date.slice(5).split('-').reverse().join('.')))].join(', ')}</small>
      </article>)}</section>)}
      <small>Даты публикаций. Несколько сообщений могут касаться одного события.</small>
    </>}
    <details><summary>Как проверили · {answered} из {data.checks.length} источников</summary>
      <p>Доступные записи за выбранный период. Полнота архива не гарантирована. {data.model && 'Классификация · '+data.model}</p>
      {data.checks.map(c=><div key={c.name}>{c.name} · {c.error||[c.count,c.oldest && " · с "+c.oldest].join("")}</div>)}
      {groups.flatMap(g=>g.sources.map(i=><p key={i.url}><a href={i.url} target="_blank" rel="noreferrer">{i.date} · {i.source} ↗</a><br/>{i.text}</p>))}
    </details>
  </div>
}

function Evidence({index, flat, district}) {
  const [attempt,retry]=useState(0)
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
    setResults(null);setSummary(null)
    request('evidence',{index,flat,district}).then(data=>{
      if(!active)return
      setResults(data)
    }).catch(()=>{if(active)setResults({failed:true,items:[]})})
    return ()=>{active=false}
  },[attempt])
  if(!results)return <p role="status">Ищем упоминания в сети…</p>
  return <>
    <p>{results.manual?'Ваши отзывы':results.failed?'Отзывы не загрузились. '+(results.reason || 'Сервер поиска недоступен.'):results.items.length?'Поисковые фрагменты без подтверждённой даты.':'Фрагментов в поиске отзывов: '+(results.checked||0)+'. Совпадений по адресу и теме нет.'}</p>
    {results.failed && <button onClick={()=>retry(attempt+1)}>Повторить поиск</button>}
    {results.query && <a href={'https://yandex.ru/search/?text='+encodeURIComponent(results.query)} target="_blank" rel="noreferrer">Проверить в Яндексе ↗</a>}
    <div aria-live="polite">{typeof summary==='string'?<p>{summary}</p>:summary && <>
      <h3>Разбор цитат · {summary.model}</h3>
      {['pros','cons'].map(k=>summary[k].map(i=><p key={i.source}><b>{k==='pros'?'Плюс':'Минус'}</b> · «{i.quote}» [{i.source}]</p>))}
    </>}</div>
    <details open={results.manual || false} hidden={!results.items.length}><summary>Фрагменты · {results.items.length}</summary>
    {results.items.map((i,n)=><p key={n}>[{n+1}] {i.date && <b>{i.date} · </b>}{i.text} {i.url?<a href={i.url} target="_blank" rel="noreferrer">Источник ↗</a>:'· Ваш текст'}</p>)}
    </details>
    <details><summary>Добавить отзывы для локального разбора</summary>
      <textarea aria-label="Отзывы" placeholder="По одному отзыву на строку, до 6 строк по 450 знаков" value={extra} onChange={e=>setExtra(e.target.value)}/>
      <button disabled={!extra.trim() || extra.trim().split('\n').length>6 || extra.split('\n').some(s=>s.length>450) || summary==='Идёт локальный разбор…'} onClick={()=>{
        const items=extra.trim().split('\n').filter(s=>s.trim()).map(text=>({text:text.trim()}))
        setResults({items,manual:true})
        analyse(items)
      }}>Разобрать только мои тексты</button>
    </details>
  </>
}

function Report({address,saved,change,compare,prefs,setPrefs}) {
  const included=saved.some(x=>x.id===address.id)
  const [passport,setPassport]=useState(null)
  const [attempt,retry]=useState(0)
  useEffect(()=>{
    let active=true
    setPassport(null)
    request('passport/'+address.id).then(data=>{
      if(active){setPassport(data);setDistrict(d=>d||data.district||'')}
    }).catch(()=>{if(active)setPassport({error:'Справочник недоступен'})})
    return ()=>{active=false}
  },[attempt])
  const [area,setArea]=useState(null)
  const [days,setDays]=useState(30)
  const [more,setMore]=useState(false)
  const [tab,setTab]=useState('Дом')
  const [flat,setFlat]=useState('')
  const [unit,setUnit]=useState('')
  const [district,setDistrict]=useState('')
  useEffect(()=>{
    request('area/'+address.id).then(data=>{setArea(data);if(data.district)setDistrict(data.district)}).catch(()=>setArea({error:true}))
    document.getElementById('report').scrollIntoView()
  },[])
  return <section id="report">
    <h2>{address.name}</h2>
    <a target="_blank" rel="noreferrer" href={'https://yandex.ru/maps/193/voronezh/?text='+encodeURIComponent('Воронеж, '+address.name)}>Открыть в Яндекс Картах ↗</a>
    <div className="actions">
      <button className="dark" aria-pressed={included} onClick={()=>{
        if(included)change(saved.filter(x=>x.id!==address.id))
        else if(saved.length<3)change([...saved,address])
        else compare()
      }}>{included?'Убрать из сравнения':saved.length===3?'Выберите, какой дом убрать':'Добавить к сравнению'}</button>
      {saved.length>0 && <button onClick={compare}>Сравнить · {saved.length}/3</button>}
      <button onClick={()=>{const input=document.querySelector('.search input');input.focus();input.select()}}>Другой адрес</button>
    </div>
    <div className="columns"><div>
      <Passport data={passport} retry={()=>retry(attempt+1)}/>
      <h3>Отзывы и события</h3>
      <nav className="scopes" aria-label="Объект проверки">
      {['Дом','Квартира','Район'].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>{setTab(t);setMore(false)}}>{t}</button>)}
      </nav>
      {tab==='Квартира' && <form onSubmit={e=>{e.preventDefault();setUnit(flat)}}>
        <p>При поиске номер квартиры вместе с адресом уйдёт во внешние поисковые системы.</p>
        <input aria-label="Квартира" required pattern="[0-9]{1,5}" placeholder="Номер квартиры" value={flat} onChange={e=>{setFlat(e.target.value); setUnit('')}}/>
        <button>Искать по квартире</button></form>}
      {tab==='Район' && !area && !district && <p>Определяем район…</p>}
      {tab!=='Квартира' && <div className="news">
        <div className="period">{[30,180].map(n=><button key={n} aria-pressed={days===n} onClick={()=>setDays(n)}>{n} дней</button>)}</div>
        {tab==='Дом' && <Digest key={'home'+days} index={address.id} district="" days={days}/>}
        {tab==='Район' && (district?<Digest key={district+days} index={address.id} district={district} days={days}/>:area && <select aria-label="Район" value="" onChange={e=>setDistrict(e.target.value)}><option value="">Выберите район</option>{area.districts?.map(d=><option key={d}>{d}</option>)}</select>)}
        <button aria-expanded={more} onClick={()=>setMore(!more)}>{more?'Скрыть отзывы':'Поиск отзывов и ручной разбор'}</button>
      </div>}
      {(tab==='Квартира'?unit:more) && <Evidence key={tab==='Квартира'?tab+unit:tab==='Район'?tab+district:tab} index={address.id} flat={tab==='Квартира'?unit:''} district={tab==='Район'?district:''}/>}
      <Visit data={passport}/>
    </div><Area area={area} prefs={prefs} setPrefs={setPrefs}/></div>
  </section>
}

function App(){
  const [saved,change]=useLocal('comparison',[])
  const [recent,remember]=useLocal('history',[])
  const [prefs,setPrefs]=useLocal('priorities',defaults)
  const [comparing,compare]=useState(false)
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
  function choose(a){
    const home={id:a.id,name:a.name}
    remember([home,...recent.filter(x=>x.id!==a.id)].slice(0,5))
    setQ(a.name); setOptions([]);setError('');setAddress(home)
    if(address?.id===a.id)document.getElementById('report').scrollIntoView()
  }
  return <>
    <header><a className="logo" href="/"><img src="/icon.svg" width="36" alt=""/>ближе.</a><a href="#how">Как это работает</a><a href="#faq">Вопросы</a>{saved.length>0 && <button className="saved" onClick={()=>compare(true)}>Сравнить · {saved.length}</button>}<span><MapPin size={17}/> Воронеж</span></header>
    <main>
      <div className="hero" onPointerMove={e=>{
        if(e.pointerType!=='mouse')return
        const rect=e.currentTarget.getBoundingClientRect()
        e.currentTarget.style.setProperty('--x',e.clientX-rect.left+'px')
        e.currentTarget.style.setProperty('--y',e.clientY-rect.top+'px')
      }}>
        <h1>Как здесь<br/><em>живётся?</em></h1>
        <p>Проверьте дом перед переездом.<br/>От этажности до прогулки за продуктами.</p>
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
      {recent.length>0 && <div className="recent"><strong>Недавние</strong>{recent.map(a=><button key={a.id} onClick={()=>choose(a)}>{a.name}</button>)}<button onClick={()=>remember([])}>Очистить историю</button></div>}
      {comparing && <Compare saved={saved} change={change} close={()=>compare(false)} choose={choose} prefs={prefs}/>}
      {address && <Report key={address.id} address={address} saved={saved} change={change} compare={()=>compare(true)} prefs={prefs} setPrefs={setPrefs}/>}
      <section id="how"><h2>Что узнаете о жилье</h2>
        <div className="topics">{[['Квартира','Проверьте упоминания конкретной квартиры или добавьте отзывы вручную.'],['Дом','Узнайте год постройки, материал стен и есть ли в доме лифт.'],['Район','Проверьте, успеете ли дойти до школы, парка и остановки за 10 минут.']].map(([title,desc],i)=><details key={title} style={{'--photo':'url(/'+['flat','building','district'][i]+'.png)'}}><summary><small>0{i+1} /</small>{title}<Plus/></summary><p>{desc}</p></details>)}</div>
      </section>
      <div className="guide"><div><small>Проверка перед переездом</small><h2>Пройдите свой<br/>обычный маршрут</h2></div><div><p>Задайте время на дорогу пешком. Посмотрите, какие места укладываются в ваш лимит, и откройте маршрут до каждого в Яндекс Картах.</p><button onClick={()=>document.querySelector('.search input').focus()}>Проверить адрес <ArrowRight size={20}/></button></div></div>
      <section id="faq"><h2>Вопросы</h2>
        <details><summary>Откуда данные?</summary><p>Адрес дома передаём поисковикам. Проверяем фрагменты выдачи, где встречается адрес. Там могут быть объявления и чужие мнения. Номер квартиры отправляем только при отдельном поиске по квартире.</p></details>
        <details><summary>Как работает разбор?</summary><p>Локальная модель выделяет плюсы и минусы из добавленных вручную отзывов. Показываем только цитаты, найденные в исходном тексте. Модель может ошибиться со смыслом. Добавленные вручную отзывы обрабатываются локально.</p></details>
      </section>
    </main><footer>ближе. <a href="#top">Наверх ↑</a></footer>
  </>
}
createRoot(document.getElementById('root')).render(<App/>)
