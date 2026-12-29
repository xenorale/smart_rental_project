import {categories,score,defaults} from './Compare'
import {Neighborhood} from './Neighborhood'
import React,{useState} from 'react'
import {MapPin, Footprints, ArrowUpRight, CircleParking, Printer} from 'lucide-react'

function Place({item,onShow}) {
  const tie = item.seconds!=null && item.alternatives?.[0]?.seconds!=null && item.alternatives[0].minutes===item.minutes
  const time = item.seconds==null ? '' : Math.floor(item.seconds/60)+' мин '+item.seconds%60+' с'
  return <><div className="place">
    <div><b>{item.label}</b><br/><a href={item.map} target="_blank" rel="noreferrer">{item.name || 'Показать на карте'} ↗</a>
      <div className="pin-actions">
        {item.point && <button className="on-map" onClick={()=>onShow(item)}><MapPin size={14}/>{item.path?.length?'Показать путь':'На карте'}</button>}
        {item.osm_source && <a target="_blank" rel="noreferrer" href={item.osm_source}>OSM ↗</a>}
      </div>
      {item.source && <div className="access"><a href={item.source} target="_blank" rel="noreferrer">Справочник сети ↗</a> · до дома, вход не уточнён</div>}
      {item.parking && <div className="access">{item.parking.access}<br/>{item.parking.barrier} · <a href={item.parking.source} target="_blank" rel="noreferrer">OSM ↗</a></div>}</div>
    <a className="walk" title={time && "Расчётное время · "+time} target="_blank" rel="noreferrer" href={item.route}>
      <span><Footprints size={16}/> {item.minutes ? '~'+item.minutes+' мин' : 'Маршрут'} <ArrowUpRight size={14}/></span>
      <small>{item.meters<10?'менее 10':Math.round(item.meters/10)*10} м по прямой</small>
    </a>
  </div>
    {!!item.alternatives?.length && <details className="variants" open={!!tie}><summary>Другие варианты · {item.alternatives.length}</summary>
      {tie && <small>До округления первый путь занимает {time}, второй {Math.floor(item.alternatives[0].seconds/60)} мин {item.alternatives[0].seconds%60} с. Это оценка по карте.</small>}
      {item.alternatives.map(p=><Place key={p.osm_source||p.map} item={p} onShow={onShow}/>)}
    </details>}
  </>
}

export function Area({area,prefs,setPrefs,retry}){
  const [selected,select]=useState(null)
  function show(item){
    select(item)
    const map=document.getElementById('local-map')
    map?.focus({preventScroll:true})
    map?.scrollIntoView({block:'center'})
  }
  const {keys,limit}=prefs
  const family=keys.includes('school')&&keys.includes('kindergarten')
  function setFamily(){
    const base=keys.filter(k=>!['school','kindergarten'].includes(k))
    const next=family?base:[...base,'school','kindergarten']
    setPrefs({...prefs,keys:next.length?next:defaults.keys})
  }
  if(!area)return <aside role="status">Строим пешие маршруты…</aside>
  if(area.error)return <aside>Не удалось загрузить окружение. <button onClick={retry}>Повторить загрузку</button></aside>
  const parking=['parking','free','paid']
  const places=area.places.filter(p=>!parking.includes(p.kind)).sort((a,b)=>
    Number(keys.includes(b.kind))-Number(keys.includes(a.kind)) || (a.seconds??Infinity)-(b.seconds??Infinity))
  const lots=area.places.filter(p=>parking.includes(p.kind))
  const {known,matches,percent}=score(area,prefs)
  const within=p=>p.minutes!=null && p.minutes<=limit
  return <aside id="nearby">
    <div className="rating">
      <small>Пешая доступность {percent!=null && '· '+percent+'%'}</small>
      <h3>{known.length?matches.length+' из '+known.length:'Нет маршрутов'} <span>за {limit} мин</span></h3>
      <input type="range" min="5" max="25" step="1" value={limit} aria-label="Минут пешком" onChange={e=>setPrefs({...prefs,limit:+e.target.value})}/>
      <div>{matches.map(p=>p.label).join(' · ') || 'Пока ничего в пределах лимита'}</div>
      <label className="family"><input type="checkbox" role="switch" checked={family} onChange={()=>setFamily()}/> Учесть школу и детский сад</label>
      <details className="priorities"><summary>Что важно рядом · {keys.length}</summary>
        {Object.entries(categories).map(([k,title])=><label key={k}><input type="checkbox" checked={keys.includes(k)} disabled={keys.includes(k)&&keys.length===1} onChange={()=>setPrefs({...prefs,keys:keys.includes(k)?keys.filter(x=>x!==k):[...keys,k]})}/>{title}</label>)}
        <button onClick={()=>setPrefs(defaults)}>Сбросить настройки</button>
      </details>
      {known.length<keys.length && <small>Не входят в расчёт · {keys.filter(k=>!known.some(p=>p.kind===k)).map(k=>categories[k]).join(', ')}. Нет отметки или пути.</small>}
    </div>
    {area.center && <Neighborhood area={area} limit={limit} selected={selected} select={select}/>}
    <h3>Рядом с домом</h3>
    <small>Нажмите на время, чтобы сверить маршрут в Яндекс Картах.</small>
    <details className="method"><summary>Как выбраны места и рассчитано время</summary>
      <p>Ищем в радиусе 1,5 км. Сначала сравниваем время по пешеходной сети до округления, при равном времени выбираем ближайшую точку по прямой. Скорость 4,8 км/ч. Светофоры и точные входы не учтены.</p>
      <p>У школ, садов и медучреждений дополнительно проверяем название. Прикрепление и приём по ОМС не проверены. В оценку входят только ваши категории с известным маршрутом.</p>
    </details>
    <h4>До {limit} мин пешком</h4>
    {places.filter(within).map(p=><Place key={p.kind} item={p} onShow={show}/>)}
    {!places.some(within) && <p>Нет подходящих маршрутов</p>}
    {places.some(p=>!within(p)) && <details open><summary>Дальше или без маршрута</summary>
      {places.filter(p=>!within(p)).map(p=><Place key={p.kind} item={p} onShow={show}/>)}
    </details>}
    <h3 id="parking"><CircleParking/> Парковки до 500 м</h3>
    <small>До шести ближайших стоянок по прямой, а также другие тарифы и ближайшая с общим доступом по OSM. Ворота рядом могут вести в соседний двор.</small>
    {lots.map(p=><Place key={p.parking.source} item={p} onShow={show}/>)}
    <p>{!lots.length?'На карте нет подходящих отметок. ':''}Данные © OpenStreetMap. Проверьте знаки и доступ во двор на месте.</p>
    {area.center && <p><a target="_blank" rel="noreferrer" href={`https://yandex.ru/maps/193/voronezh/?ll=${area.center[1]},${area.center[0]}&z=18&text=парковки`}>Парковки у дома в Яндекс Картах ↗</a></p>}
    <a href="https://vrnparking.ru/ru/" target="_blank" rel="noreferrer">Тарифы и зоны Воронежа ↗</a>
  </aside>
}

export function Passport({data,retry}){
  return <div className="passport">
    <h3>Паспорт дома</h3>
    {!data?<p>Сверяем адрес с DomData и OSSDoc…</p>:data.error?<p>{data.error} <button onClick={retry}>Повторить</button></p>:<>
      <div className="facts">{Object.entries(data.facts).map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
      {!Object.keys(data.facts).length && <p>Характеристики не указаны</p>}
      <a target="_blank" rel="noreferrer" href={data.url}>{data.district && data.district+' район · '}{data.source} ↗</a>
    </>}
  </div>
}

export function Visit({data}){
  const tasks=['Послушать улицу с открытыми и закрытыми окнами','Проверить напор воды и следы протечек','Уточнить платежи за отопление зимой','Посмотреть двор и парковку после 19:00']
  if(data?.facts?.['Лифтов']==='0')tasks.push('Пройти до этажа пешком и проверить ширину лестницы')
  if(data?.facts?.['Перекрытия']?.startsWith('Дерев'))tasks.push('Уточнить состояние перекрытий и дату ремонта')
  const [done,setDone]=useState([])
  return <div className="visit" id="visit"><h3>На просмотре · {done.filter(t=>tasks.includes(t)).length}/{tasks.length}</h3>
    {tasks.map(t=><label key={t}><input type="checkbox" checked={done.includes(t)} onChange={e=>setDone(e.target.checked?[...done,t]:done.filter(i=>i!==t))}/>{t}</label>)}
    <button onClick={()=>window.print()}><Printer size={18}/> Распечатать отчёт</button></div>
}
