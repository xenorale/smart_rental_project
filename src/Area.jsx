import React,{useState} from 'react'
import {Footprints, ArrowUpRight, CircleParking, Printer} from 'lucide-react'

function Place({item}) {
  return <div className="place">
    <div><b>{item.label}</b><br/><a href={item.map} target="_blank" rel="noreferrer">{item.name || 'Точка на карте'} ↗</a></div>
    <a className="walk" target="_blank" rel="noreferrer" href={item.route}>
      <span><Footprints size={16}/> {item.minutes ? item.minutes+' мин' : 'Маршрут'} <ArrowUpRight size={14}/></span>
      <small>{item.meters<10?'менее 10':Math.round(item.meters/10)*10} м по прямой</small>
    </a>
  </div>
}

export function Area({area}){
  const [limit,setLimit]=useState(10)
  const [family,setFamily]=useState(false)
  if(!area)return <aside role="status">Строим пешие маршруты…</aside>
  if(area.error)return <aside>Не удалось загрузить карту района. Обновите страницу.</aside>
  const parking=['parking','free','paid']
  const places=area.places.filter(p=>!parking.includes(p.kind))
  const lots=area.places.filter(p=>parking.includes(p.kind))
  const keys=['shop','park','pharmacy','stop',...(family?['school','kindergarten']:[])]
  const known=places.filter(p=>keys.includes(p.kind)&&p.minutes)
  const matches=known.filter(p=>p.minutes<=limit)
  return <aside>
    <div className="rating">
      <small>Пешая доступность</small>
      <h3>{matches.length} из {keys.length} <span>за {limit} мин</span></h3>
      <input type="range" min="5" max="25" step="5" value={limit} aria-label="Минут пешком" onChange={e=>setLimit(+e.target.value)}/>
      <div>Магазин, парк, аптека и остановка</div>
      <label className="family"><input type="checkbox" role="switch" checked={family} onChange={()=>setFamily(!family)}/> Учесть школу и детский сад</label>
      {known.length<keys.length && <small>Нет маршрута или отметки для {keys.length-known.length} из выбранных категорий</small>}
    </div>
    <h3>Рядом с домом</h3>
    <small>Ближайшие точки по прямой до 1,5 км. Время пешком рассчитано по дорожной сети до отметки на карте. Нажмите на минуты, чтобы сверить путь в Яндекс Картах.</small>
    {places.map(p=><Place key={p.kind} item={p}/>)}
    <h3><CircleParking/> Парковки до 500 м</h3>
    {lots.map(p=><Place key={p.kind} item={p}/>)}
    <p>{!lots.length?'На карте нет подходящих отметок. ':''}Данные © OpenStreetMap. Проверьте знаки и доступ во двор на месте.</p>
    <a href="https://vrnparking.ru/ru/" target="_blank" rel="noreferrer">Тарифы и зоны Воронежа ↗</a>
  </aside>
}

export function Passport({data,retry}){
  return <div className="passport">
    <h3>Паспорт дома</h3>
    {!data?<p>Сверяем адрес с DomData…</p>:data.error?<p>{data.error} <button onClick={retry}>Повторить</button></p>:<>
      <div className="facts">{Object.entries(data.facts).map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
      {!Object.keys(data.facts).length && <p>Характеристики не указаны</p>}
      <a target="_blank" rel="noreferrer" href={data.url}>{data.district && data.district+' район · '}DomData ↗</a>
    </>}
  </div>
}

export function Visit({data}){
  const tasks=['Послушать улицу с открытыми и закрытыми окнами','Проверить напор воды и следы протечек','Уточнить платежи за отопление зимой','Посмотреть двор и парковку после 19:00']
  if(data?.facts?.['Лифтов']==='0')tasks.push('Пройти до этажа пешком и проверить ширину лестницы')
  if(data?.facts?.['Перекрытия']?.startsWith('Дерев'))tasks.push('Уточнить состояние перекрытий и дату ремонта')
  const [done,setDone]=useState([])
  return <div className="visit"><h3>На просмотре · {done.filter(t=>tasks.includes(t)).length}/{tasks.length}</h3>
    {tasks.map(t=><label key={t}><input type="checkbox" checked={done.includes(t)} onChange={e=>setDone(e.target.checked?[...done,t]:done.filter(i=>i!==t))}/>{t}</label>)}
    <button onClick={()=>window.print()}><Printer size={18}/> Распечатать отчёт</button></div>
}
