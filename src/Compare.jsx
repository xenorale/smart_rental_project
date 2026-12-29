import React,{useEffect,useRef,useState} from 'react'
import {ArrowUpRight, Trash2, X} from 'lucide-react'
import './Compare.css'

export const categories={stop:'Остановка',shop:'Продукты',park:'Парк',pharmacy:'Аптека',school:'Школа',kindergarten:'Детский сад',clinic:'Поликлиника',hospital:'Больница'}
export const defaults={limit:10,keys:['stop','shop','park','pharmacy']}

export function useLocal(key,initial){
  const [storageFailed,setStorageFailed]=useState(false)
  const [value,setValue]=useState(()=>{
    try{
      const data=JSON.parse(localStorage.getItem('blizhe.'+key))
      if(key==='priorities'){
        const keys=Array.isArray(data?.keys)?[...new Set(data.keys.filter(k=>typeof k==='string' && Object.hasOwn(categories,k)))]:[]
        return keys.length && Number.isInteger(data.limit) && data.limit>=5 && data.limit<=25?{keys,limit:data.limit}:initial
      }
      if(!['history','comparison'].includes(key))return data??initial
      if(!Array.isArray(data))return initial
      const homes=[]
      for(const row of data){
        if(!Number.isSafeInteger(row?.id)||row.id<0||typeof row.name!=='string'||!row.name.trim()||homes.some(x=>x.id===row.id))continue
        const home={id:row.id,name:row.name}
        if(key==='comparison' && typeof row.rent==='string' && /^\d{1,7}$/.test(row.rent))home.rent=row.rent
        homes.push(home)
        if(homes.length===(key==='history'?5:3))break
      }
      return homes
    }
    catch{return initial}
  })
  useEffect(()=>{
    try{
      localStorage.setItem('blizhe.'+key,JSON.stringify(value))
      setStorageFailed(false)
    }catch{setStorageFailed(true)}
  },[key,value])
  return [value,setValue,storageFailed]
}

export function score(area,{keys,limit}){
  const known=area.places.filter(p=>keys.includes(p.kind)&&p.minutes!=null)
  const matches=known.filter(p=>p.minutes<=limit)
  return {known,matches,percent:known.length?Math.round(100*matches.length/known.length):null}
}

export function Compare({saved,change,choose,close,prefs}){
  const ref=useRef(null)
  const [areas,setAreas]=useState({})
  const [attempt,retry]=useState(0)
  useEffect(()=>{
    ref.current.showModal()
    const controller=new AbortController()
    for(const entry of saved){
      fetch('/api/area/'+entry.id,{signal:controller.signal}).then(r=>r.ok?r.json():null).then(data=>{
        if(!controller.signal.aborted)setAreas(old=>({...old,[entry.id]:data?.name===entry.name && Array.isArray(data.places)?data:null}))
      }).catch(()=>{if(!controller.signal.aborted)setAreas(old=>({...old,[entry.id]:null}))})
    }
    return ()=>controller.abort()
  },[attempt])
  const rents=saved.filter(s=>s.rent).map(s=>Number(s.rent))
  const minimum=Math.min(...rents)
  const money=n=>n.toLocaleString('ru-RU')+' ₽'
  const row=(title,render,local=false)=><tr key={title}><th scope="row">{title}</th>{saved.map(s=><td key={s.id}>{local||areas[s.id]?render(areas[s.id],s):areas[s.id]===null?'Нет данных':'…'}</td>)}</tr>
  return <dialog ref={ref} className="compare" aria-label="Сравнение домов" onCancel={close}>
    <div className="compare-title"><h2>Сравнение домов</h2>
      <button className="close" aria-label="Закрыть сравнение" onClick={close}><X/></button></div>
    <p>Ваш лимит пешком · {prefs.limit} мин. Измените приоритеты в отчёте любого дома.</p>
    {saved.some(s=>areas[s.id]===null)&&<div className="compare-error" role="status">Не удалось проверить часть адресов. Указанные цены сохранены в таблице.
      <button onClick={()=>{setAreas({});retry(attempt+1)}}>Повторить</button></div>}
    <table style={{'--homes':saved.length}} aria-label="Доступность и стоимость жилья">
      <thead><tr><th>Воронеж</th>{saved.map(s=><th scope="col" key={s.id}><button disabled={!areas[s.id]} onClick={()=>{close();choose(s)}}>{s.name} <ArrowUpRight size={17}/></button>
        <button aria-label={'Убрать '+s.name} onClick={()=>{change(saved.filter(x=>x.id!==s.id));if(saved.length===1)close()}}><Trash2 size={16}/> Убрать</button></th>)}</tr></thead>
      <tbody>
        {row('Район',a=>a.district||'Не определён')}
        {row('В пределах лимита',a=>{
          const {matches,known,percent}=score(a,prefs)
          return <strong>{percent==null?'Нет маршрутов':matches.length+' из '+known.length+' · '+percent+'%'}</strong>
        })}
        {row('Есть маршруты',a=>score(a,prefs).known.length+' из '+prefs.keys.length)}
        {prefs.keys.map(k=>row(categories[k],a=>{
          const p=a.places.find(p=>p.kind===k)
          return p?.minutes!=null?<a target="_blank" rel="noreferrer" href={p.route}>
            <span className={p.minutes<=prefs.limit?'fits':''}>{p.minutes<=prefs.limit?'✓ ':''}{p.minutes} мин ↗</span>
            {p.name && <small>{p.name}</small>}
          </a>:'Нет маршрута'
        }))}
        {row('Аренда, ₽/мес.',(_,s)=><input inputMode="numeric" aria-label={'Аренда '+s.name} placeholder="Цена, ₽" value={s.rent||''} onChange={e=>{
          const rent=e.target.value.replace(/\s/g,'')
          if(/^\d{0,7}$/.test(rent))change(saved.map(x=>x.id===s.id?{...x,rent}:x))
        }}/>,true)}
        {row('За год без ЖКУ',(_,s)=>s.rent?<strong>{money(12*s.rent)}</strong>:'—',true)}
        {rents.length>=2 && row('Разница за год',(_,s)=>!s.rent?'—':Number(s.rent)===minimum?'Минимум':'+ '+money(12*(s.rent-minimum)),true)}
      </tbody>
    </table>
    <p>Процент учитывает только известные маршруты. Цены вводите вы. Сравнение хранится в этом браузере.</p>
    <button className="dark" onClick={()=>{
      ref.current.close()
      close()
      const field=document.querySelector('.search input')
      field.focus()
      field.select()
    }}>Найти другой дом</button>
  </dialog>
}
