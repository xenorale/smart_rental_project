import {Compare,defaults,useLocal} from './Compare'
import {Area, Passport, Visit} from './Area'
import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight, ArrowRight, MapPin, Search, Plus, Check, ListChecks, CircleParking, MapPinned, MessagesSquare, ExternalLink} from 'lucide-react'
import '@fontsource-variable/onest'
import '@fontsource-variable/unbounded'
import './check.css'

async function request(path, data, signal) {
  const res = await fetch('/api/' + path, data ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data), signal
  } : {signal})
  if (!res.ok) throw Error()
  return res.json()
}

function Digest({index,district,days,nearby}) {
  const [data,setData]=useState(null)
  const [attempt,retry]=useState(0)
  useEffect(()=>{
    let active=true
    setData(null)
    const controller=new AbortController()
    request('updates/'+index+'?days='+days+(nearby?'&nearby=true':'')+'&district='+encodeURIComponent(district),null,controller.signal).then(r=>{
      if(active)setData(r)
    }).catch(()=>{if(active)setData({error:true})})
    return ()=>{active=false;controller.abort()}
  },[index,district,days,nearby,attempt])
  if(!data)return <p role="status">Проверяем источники и готовим сводку…</p>
  if(data.error)return <p>Не удалось получить сводку. <button onClick={()=>retry(attempt+1)}>Повторить</button></p>
  const checks=data.checks || []
  const answered=checks.filter(c=>!c.error).length
  const groups=data.groups || []
  const labels={better:'Что улучшилось',problem:'С чем столкнулись жители',repair:'Ремонт и восстановление',plan:'Что планировали'}
  const checked=checks.reduce((sum,c)=>sum+c.count,0)
  return <div className="digest">
    <h4>{data.target}</h4>
    {nearby && <small>В сводке только публикации с распознанным адресом в радиусе 3 км по прямой. </small>}
    <small>За {days} дней · проверено записей: {checked}. Доступна только часть архива.</small>
    {data.archived>0 && <p>Из локального архива · {data.archived}</p>}
    {data.archive_error && <p>Архив недоступен. Показываем только текущий поиск.</p>}
    {data.unavailable?<><p>Материалы найдены, но локальная модель не завершила разбор. <button onClick={()=>retry(attempt+1)}>Повторить</button></p>
      {!!data.unclassified?.length && <details><summary>Посмотреть совпадения без оценки · {data.unclassified.length}</summary>
        {data.unclassified.map(i=><p key={i.url}><a href={i.url} target="_blank" rel="noreferrer">{i.date} · {i.source} ↗</a><br/>{i.text}</p>)}
      </details>}</>:!answered && !groups.length?<p>Источники не ответили. Оценить ситуацию пока нельзя.</p>:!groups.length?
      <p>{data.matched?'Нашли упоминания, но не смогли уверенно определить, что изменилось.':'Недостаточно данных для вывода об улучшениях или перебоях.'} {nearby?'Это не означает, что в районе ничего не происходило.':'Соседние дома и корпуса в сводку не входят.'}</p>:<>
      {Object.entries(labels).map(([kind,label])=>groups.some(g=>g.kind===kind) && <section className="outcome" key={kind}>
        <h5>{label}</h5>
        {groups.filter(g=>g.kind===kind).map(g=><article key={[g.topic,g.summary,g.address].join("|")}>
        <b>{g.topic}</b>{g.address && <div className="event-address">{g.address}</div>}<p>{g.summary}</p>
        <div className="citations">{g.sources.map(i=><a key={i.url} href={i.url} target="_blank" rel="noreferrer">{i.date.split('-').reverse().join('.')} · {i.source || 'Источник'} ↗</a>)}</div>
      </article>)}</section>)}
      <small>Даты публикаций. Несколько сообщений могут касаться одного события.</small>
    </>}
    <details><summary>Как проверили · {answered} из {checks.length} источников</summary>
      <p>Доступные записи за выбранный период. Полнота архива не гарантирована. {data.model && 'Классификация · '+data.model}</p>
      {checks.map(c=><div key={c.name}>{c.name} · {c.error||[c.count,c.oldest && " · с "+c.oldest].join("")}{c.partial && " · "+c.partial}</div>)}
      {groups.flatMap(g=>g.sources.map(i=><p key={i.url}><a href={i.url} target="_blank" rel="noreferrer">{i.date} · {i.source} ↗</a><br/>{i.text}</p>))}
    </details>
  </div>
}

function Evidence({index, flat, district}) {
  const [attempt,retry]=useState(0)
  const [results, setResults] = useState(null)
  const [extra,setExtra] = useState('')
  const manual=extra.split('\n').map(s=>s.trim()).filter(Boolean)
  const invalid=manual.length>6 || manual.some(s=>s.length>450)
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
    {!results.manual && !!results.items.length && <button disabled={summary==='Идёт локальный разбор…'} onClick={()=>analyse(results.items)}>Разобрать найденные фрагменты</button>}
    <div aria-live="polite">{typeof summary==='string'?<p>{summary}</p>:summary && <>
      <h3>Разбор цитат · {summary.model}</h3>
      {['pros','cons'].map(k=>summary[k].map(i=><p key={i.source}><b>{k==='pros'?'Плюс':'Минус'}</b> · «{i.quote}» [{i.source}]</p>))}
    </>}</div>
    <details open={results.manual || false} hidden={!results.items.length}><summary>Фрагменты · {results.items.length}</summary>
    {results.items.map((i,n)=><p key={n}>[{n+1}] {i.date && <b>{i.date} · </b>}{i.text} {i.url?<a href={i.url} target="_blank" rel="noreferrer">Источник ↗</a>:'· Ваш текст'}</p>)}
    </details>
    <details><summary>Добавить отзывы для локального разбора</summary>
      <textarea aria-label="Отзывы" placeholder="По одному отзыву на строку, до 6 строк по 450 знаков" value={extra} onChange={e=>setExtra(e.target.value)}/>
      {invalid && <p role="alert">Оставьте до 6 непустых строк по 450 знаков</p>}
      <button disabled={!manual.length || invalid || summary==='Идёт локальный разбор…'} onClick={()=>{
        const items=manual.map(text=>({text}))
        setResults({items,manual:true})
        analyse(items)
      }}>Разобрать только мои тексты</button>
    </details>
  </>
}

function Report({address,saved,change,compare,prefs,setPrefs}) {
  const included=saved.some(x=>x.id===address.id && x.name===address.name)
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
  const [areaAttempt,reloadArea]=useState(0)
  const [days,setDays]=useState(30)
  const [more,setMore]=useState(false)
  const [tab,setTab]=useState('Дом')
  const [flat,setFlat]=useState('')
  const [unit,setUnit]=useState('')
  const [district,setDistrict]=useState('')
  useEffect(()=>{
    const controller=new AbortController()
    setArea(null)
    request('area/'+address.id,null,controller.signal).then(data=>{
      if(controller.signal.aborted)return
      setArea(data)
      if(data.district)setDistrict(data.district)
    }).catch(()=>{if(!controller.signal.aborted)setArea({error:true})})
    return ()=>controller.abort()
  },[address.id,areaAttempt])
  useEffect(()=>{
    const report=document.getElementById('report')
    report.focus({preventScroll:true})
    report.scrollIntoView()
  },[])
  return <section id="report" tabIndex={-1} aria-label="Отчёт о доме">
    <div className="report-kicker"><MapPin size={16}/> Воронеж{district && ' · '+district+' район'}</div>
    <h2>{address.name}</h2>
    <a className="map-link" target="_blank" rel="noreferrer" href={'https://yandex.ru/maps/193/voronezh/?text='+encodeURIComponent('Воронеж, '+address.name)}>Открыть в Яндекс Картах <ExternalLink size={16}/></a>
    <div className="actions">
      <button className="dark" aria-pressed={included} onClick={()=>{
        if(included)change(saved.filter(x=>x.id!==address.id))
        else if(saved.length<3 || saved.some(x=>x.id===address.id))change([...saved.filter(x=>x.id!==address.id),address])
        else compare()
      }}>{included && <Check size={17}/>}{included?'Убрать из сравнения':saved.length===3?'Выберите, какой дом убрать':'Добавить к сравнению'}</button>
      {saved.length>0 && <button onClick={compare}>Сравнить · {saved.length}/3</button>}
      <button onClick={()=>{const input=document.querySelector('.search input');input.focus();input.select()}}>Другой адрес</button>
    </div>
    <nav className="jump" aria-label="Разделы отчёта">
      <a href="#events"><MessagesSquare/>Отзывы и события</a>
      <a href="#nearby"><MapPinned/>Пешком</a>
      <a href="#parking"><CircleParking/>Парковки</a>
      <a href="#visit"><ListChecks/>На просмотре</a>
    </nav>
    <div className="columns"><div>
      <Passport data={passport} retry={()=>retry(attempt+1)}/>
      <h3 id="events">Отзывы и события</h3>
      <nav className="scopes" aria-label="Объект проверки">
      {['Дом','Квартира','Район'].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>{setTab(t);setMore(false)}}>{t}</button>)}
      </nav>
      {tab==='Квартира' && <form onSubmit={e=>{e.preventDefault();setUnit(flat)}}>
        <p>При поиске номер квартиры вместе с адресом уйдёт во внешние поисковые системы.</p>
        <input aria-label="Квартира" required pattern="[0-9]{1,5}" placeholder="Номер квартиры" value={flat} onChange={e=>{setFlat(e.target.value); setUnit('')}}/>
        <button>Искать по квартире</button></form>}
      {tab!=='Квартира' && <div className="news">
        <div className="period">{[30,180].map(n=><button key={n} aria-pressed={days===n} onClick={()=>setDays(n)}>{n} дней</button>)}</div>
        {tab==='Дом' && <Digest key={'home'+days} index={address.id} district="" days={days}/>}
        {tab==='Район' && <Digest key={'nearby'+days} index={address.id} district={district} days={days} nearby/>}
        {tab==='Район' && !district?<p>Для поиска отдельных отзывов не удалось определить название района. Сводка в радиусе 3 км доступна по координатам дома.</p>:
          <button aria-expanded={more} onClick={()=>setMore(!more)}>{more?'Скрыть отзывы':'Поиск отзывов и ручной разбор'}</button>}
      </div>}
      {(tab==='Квартира'?unit:more && (tab!=='Район'||district)) && <>
        {tab==='Район' && <p>Дополнительный поиск по всему району · {district} район</p>}
        <Evidence key={tab==='Квартира'?tab+unit:tab==='Район'?tab+district:tab} index={address.id} flat={tab==='Квартира'?unit:''} district={tab==='Район'?district:''}/>
      </>}
      <Visit data={passport}/>
    </div><Area retry={()=>reloadArea(areaAttempt+1)} area={area} prefs={prefs} setPrefs={setPrefs}/></div>
  </section>
}

function App(){
  const [saved,change,saveFailed]=useLocal('comparison',[])
  const [recent,remember,historyFailed]=useLocal('history',[])
  const [prefs,setPrefs,prefsFailed]=useLocal('priorities',defaults)
  const [comparing,compare]=useState(false)
  const [q,setQ]=useState('')
  const [options,setOptions]=useState([])
  const [error,setError]=useState('')
  const [address,setAddress]=useState(null)
  const [focus,setFocus]=useState(false)
  const [cursor,setCursor]=useState(-1)
  const pending=useRef(null)
  const inputRef=useRef(null)
  const lookup=async (value,submit=false)=>{
    pending.current?.abort()
    const controller=new AbortController()
    pending.current=controller
    try{
      const rows=await request('addresses?q='+encodeURIComponent(value),null,controller.signal)
      if(controller.signal.aborted || inputRef.current.value!==value)return
      setOptions(rows)
      if(submit){
        const exact=rows.filter(a=>a.exact)
        if(exact.length===1)return choose(exact[0])
        setError(rows.length?'Уточните дом в списке':'Дом не найден. Проверьте улицу и номер.')
        inputRef.current.focus()
        setFocus(true)
      }
    }catch{
      if(!controller.signal.aborted)setError('Справочник недоступен')
    }
  }
  useEffect(()=>{
    if(q.trim().length<2 || address)return
    const timer=setTimeout(()=>{if(!pending.current)lookup(q)},180)
    return ()=>clearTimeout(timer)
  },[q,address])
  function edit(value){
    pending.current?.abort()
    pending.current=null
    setQ(value);setAddress(null);setOptions([]);setError('');setFocus(true);setCursor(-1)
  }
  async function reopen(home){
    pending.current?.abort()
    const controller=new AbortController()
    pending.current=controller
    try{
      const rows=await request('addresses?q='+encodeURIComponent(home.name),null,controller.signal)
      if(controller.signal.aborted)return
      const current=rows.find(a=>a.name===home.name)
      if(current)return choose(current)
      edit(home.name)
      setError('Адрес изменился в справочнике. Выберите дом заново.')
      inputRef.current.focus()
    }catch{
      if(!controller.signal.aborted)setError('Не удалось проверить сохранённый адрес')
    }
  }
  function handleKeys(e){
    if(e.key==='Escape'){setFocus(false);setCursor(-1)}
    if(!options.length || !['ArrowUp','ArrowDown'].includes(e.key))return
    e.preventDefault()
    const next=e.key==='ArrowDown'?(cursor+1)%options.length:cursor<=0?options.length-1:cursor-1
    setFocus(true)
    setCursor(next)
    document.getElementById('home-'+next)?.scrollIntoView({block:'nearest',behavior:'instant'})
  }
  function choose(a){
    pending.current?.abort()
    setCursor(-1)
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
        <form className="search" onFocus={()=>setFocus(true)} onBlur={e=>{
          if(!e.currentTarget.contains(e.relatedTarget)){setFocus(false);setCursor(-1)}
        }} onSubmit={e=>{
          e.preventDefault()
          if(address)return document.getElementById('report').scrollIntoView()
          if(focus && options[cursor])return choose(options[cursor])
          lookup(q,true)
        }}>
          <Search size={22}/>
          <input ref={inputRef} aria-label="Адрес" aria-autocomplete="list" aria-expanded={focus && !!options.length}
            aria-controls="addresses" aria-activedescendant={focus && options[cursor]?'home-'+cursor:undefined}
            role="combobox" autoComplete="off" required minLength={2} maxLength={100}
            placeholder="Улица и номер дома" value={q} onKeyDown={handleKeys} onChange={e=>edit(e.target.value)}/>
          <button>Проверить <ArrowUpRight size={22}/></button>
          <div className="options" id="addresses" role="listbox" aria-label="Подходящие дома" hidden={!focus || !options.length}>
            {options.map((a,i)=><button type="button" key={a.id} role="option" aria-selected={i===cursor}
              tabIndex={-1} id={'home-'+i} onMouseDown={e=>e.preventDefault()} onClick={()=>choose(a)}>
              <MapPin size={16}/>{a.name}
            </button>)}
          </div>
        </form>
        {error?<p role="alert">{error}</p>:<button className="example" onClick={()=>{edit('Кольцовская улица, 10');inputRef.current.focus()}}>Например, <u>Кольцовская, 10</u></button>}
      </div>
      {(saveFailed||historyFailed||prefsFailed) && <p role="status">Браузер не сохраняет изменения. Они доступны до перезагрузки страницы.</p>}
      {recent.length>0 && <div className="recent"><strong>Недавние</strong>{recent.map(a=><button key={a.id} onClick={()=>reopen(a)}>{a.name}</button>)}<button onClick={()=>remember([])}>Очистить историю</button></div>}
      {comparing && <Compare saved={saved} change={change} close={()=>compare(false)} choose={choose} prefs={prefs}/>}
      {address && <Report key={address.id} address={address} saved={saved} change={change} compare={()=>compare(true)} prefs={prefs} setPrefs={setPrefs}/>}
      <section id="how"><h2>Что узнаете о жилье</h2>
        <div className="topics">{[['Квартира','Проверьте упоминания конкретной квартиры или добавьте отзывы вручную.'],['Дом','Узнайте год постройки, материал стен и есть ли в доме лифт.'],['Район','Проверьте, успеете ли дойти до школы, парка и остановки за 10 минут.']].map(([title,desc],i)=><details key={title} style={{'--photo':'url(/'+['flat','building','district'][i]+'.png)'}}><summary><small>0{i+1} /</small>{title}<Plus/></summary><p>{desc}</p></details>)}</div>
      </section>
      <div className="guide"><div><small>Проверка перед переездом</small><h2>Пройдите свой<br/>обычный маршрут</h2></div><div><p>Задайте время на дорогу пешком. Посмотрите, какие места укладываются в ваш лимит, и откройте маршрут до каждого в Яндекс Картах.</p><button onClick={()=>document.querySelector('.search input').focus()}>Проверить адрес <ArrowRight size={20}/></button></div></div>
      <section id="faq"><h2>Вопросы</h2>
        <details><summary>Откуда данные?</summary><p>Подсказки адресов работают локально. Паспорт проверяем по DomData и OSSDoc, места и пути по OpenStreetMap и справочнику «Фармии». Для сводки проверяем доступные городские каналы и новостные ленты. При поиске отзывов адрес уходит во внешние поисковые системы. Номер квартиры отправляем только при отдельном поиске по квартире.</p></details>
        <details><summary>Как работает разбор?</summary><p>Локальная модель сортирует публикации по темам и помогает выделить плюсы и минусы из найденных фрагментов или ваших отзывов. Показываем только цитаты, найденные в исходном тексте. Модель может ошибиться со смыслом. Добавленные вручную отзывы обрабатываются локально.</p></details>
      </section>
    </main><footer>ближе. <a href="#top">Наверх ↑</a></footer>
  </>
}
createRoot(document.getElementById('root')).render(<App/>)
