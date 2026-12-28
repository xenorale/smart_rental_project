import React,{useEffect,useRef,useState} from 'react'
import {ArrowUpRight, Trash2, X} from 'lucide-react'

export const categories={stop:'Остановка',shop:'Продукты',park:'Парк',pharmacy:'Аптека',school:'Школа',kindergarten:'Детский сад',clinic:'Поликлиника',hospital:'Больница'}
export const defaults={limit:10,keys:['stop','shop','park','pharmacy']}

export function useLocal(key,initial){
  const [value,setValue]=useState(()=>{
    try{
      const data=JSON.parse(localStorage.getItem('blizhe.'+key))
      if(key==='priorities'){
        const keys=Array.isArray(data?.keys)?[...new Set(data.keys.filter(k=>Object.hasOwn(categories,k)))]:[]
        return keys.length && Number.isInteger(data.limit) && data.limit>=5 && data.limit<=25?{keys,limit:data.limit}:initial
      }
      return Array.isArray(data)?data.filter(x=>Number.isInteger(x?.id)&&typeof x.name==='string').slice(0,key==='history'?5:3):initial
    }
    catch{return initial}
  })
  useEffect(()=>{
    try{localStorage.setItem('blizhe.'+key,JSON.stringify(value))}catch{}
  },[key,value])
  return [value,setValue]
}

export function score(area,{keys,limit}){
  const known=area.places.filter(p=>keys.includes(p.kind)&&p.minutes!=null)
  const matches=known.filter(p=>p.minutes<=limit)
  return {known,matches,percent:known.length?Math.round(100*matches.length/known.length):null}
}

export function Compare({saved,change,choose,close,prefs}){
  const ref=useRef(null)
  const [areas,setAreas]=useState({})
  useEffect(()=>{
    ref.current.showModal()
    const controller=new AbortController()
    for(const entry of saved){
      fetch('/api/area/'+entry.id,{signal:controller.signal}).then(r=>r.json()).then(data=>{
        setAreas(old=>({...old,[entry.id]:data.name===entry.name && Array.isArray(data.places)?data:null}))
      }).catch(()=>{if(!controller.signal.aborted)setAreas(old=>({...old,[entry.id]:null}))})
    }
    return ()=>controller.abort()
  },[])
  const row=(title,render)=><tr key={title}><th scope="row">{title}</th>{saved.map(s=><td key={s.id}>{areas[s.id]?render(areas[s.id],s):areas[s.id]===null?'Нет данных':'…'}</td>)}</tr>
  return <dialog ref={ref} className="compare" aria-label="Сравнение домов" onCancel={close}>
    <button className="close" aria-label="Закрыть сравнение" onClick={close}><X/></button>
    <h2>Сравнение домов</h2>
    <p>Ваш лимит пешком · {prefs.limit} мин. Измените приоритеты в отчёте любого дома.</p>
    <div className="table-scroll"><table>
      <thead><tr><th>Воронеж</th>{saved.map(s=><th key={s.id}><button disabled={!areas[s.id]} onClick={()=>{close();choose(s)}}>{s.name} <ArrowUpRight size={17}/></button>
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
          return p?.minutes!=null?<a className={p.minutes<=prefs.limit?'fits':''} target="_blank" rel="noreferrer" href={p.route}>{p.minutes<=prefs.limit?'✓ ':''}{p.minutes} мин ↗</a>:'Нет маршрута'
        }))}
        {row('Аренда, ₽/мес.',(_,s)=><input type="number" min="0" max="9999999" aria-label={'Аренда '+s.name} placeholder="Цена, ₽" value={s.rent||''} onChange={e=>{
          const rent=e.target.value
          if(/^\d{0,7}$/.test(rent))change(saved.map(x=>x.id===s.id?{...x,rent}:x))
        }}/>)}
        {row('За год без ЖКУ',(_,s)=>Number(s.rent)>0?(12*s.rent).toLocaleString('ru-RU')+' ₽':'—')}
      </tbody>
    </table></div>
    <p>Процент учитывает только известные маршруты. Цены вводите вы. Данные сохраняются в этом браузере.</p>
    <button className="dark" onClick={()=>{close();document.querySelector('.search input').focus();document.querySelector('.search input').select()}}>Найти другой дом</button>
  </dialog>
}
