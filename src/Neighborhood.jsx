import React,{useEffect,useRef,useState} from 'react'
import L from 'leaflet'
import {ArrowUpRight, X} from 'lucide-react'
import {drawStreets} from './Map'

export function Neighborhood({area,limit,selected,select}){
  const root=useRef(null)
  const mapRef=useRef(null)
  const [error,setError]=useState(false)
  const [parking,setParking]=useState(false)
  const showParking=selected ? !!selected.parking : parking
  useEffect(()=>{
    const map=L.map(root.current,{preferCanvas:true,scrollWheelZoom:false,minZoom:12,maxZoom:18})
    mapRef.current=map
    map.attributionControl.addAttribution('© OpenStreetMap')
    const controller=new AbortController()
    fetch('/api/map',{signal:controller.signal}).then(r=>r.json()).then(data=>{
      if(!controller.signal.aborted)drawStreets(map,data)
    }).catch(()=>{if(!controller.signal.aborted)setError(true)})
    const observer=new ResizeObserver(()=>map.invalidateSize())
    observer.observe(root.current)
    return ()=>{controller.abort();observer.disconnect();map.remove()}
  },[area])

  useEffect(()=>{
    const map=mapRef.current
    const layer=L.layerGroup().addTo(map)
    const points=selected?[selected]:area.places.filter(p=>!!p.parking===showParking)
    const path=selected?.path || []
    map.fitBounds([area.center,...points.map(p=>p.point),...path],{padding:[38,42],maxZoom:selected?18:16,animate:false})
    if(path.length){
      const style={weight:5,color:'#165aa7',interactive:false}
      L.polyline(path,style).addTo(layer)
      for(const pair of [[area.center,path[0]],[path.at(-1),selected.point]]){
        L.polyline(pair,{...style,weight:3,dashArray:'4 6'}).addTo(layer)
      }
    }
    for(const p of points){
      const color=p.parking?'#a25326':p.minutes && p.minutes<=limit?'#286337':'#667485'
      const dot=L.circleMarker(p.point,{radius:selected?10:8,color:'white',weight:2,fillColor:color,fillOpacity:1})
      const label=document.createElement('span')
      label.textContent=[p.label,p.name].filter(Boolean).join(' · ')
      dot.bindTooltip(label).on('click',()=>select(p)).addTo(layer)
    }
    L.circleMarker(area.center,{radius:9,color:'#102944',weight:3,fillColor:'#dafa57',fillOpacity:1,interactive:false})
      .bindTooltip('Дом',{permanent:true,direction:'top'}).addTo(layer)
    return ()=>layer.remove()
  },[area,limit,selected,showParking,select])

  function changeMode(value){
    setParking(value)
    select(null)
  }
  return <div className="localmap" id="local-map" tabIndex={-1}>
    <div className="layers">
      <button aria-pressed={!showParking} onClick={()=>changeMode(false)}>Места</button>
      <button aria-pressed={showParking} onClick={()=>changeMode(true)}>Парковки</button>
    </div>
    <div ref={root} aria-label="Карта окружения" className="streets"/>
    {error && <p role="status">Подложка карты не загрузилась. Ссылки на Яндекс Карты доступны ниже.</p>}
    {selected?<div className="route-info">
      <button onClick={()=>changeMode(showParking)} aria-label="Закрыть маршрут"><X size={19}/></button>
      <strong>{selected.name || selected.label}</strong>
      <a href={selected.route} target="_blank" rel="noreferrer">{selected.minutes?'Около '+selected.minutes+' мин · ':''}Маршрут в Яндексе <ArrowUpRight size={15}/></a>
      <small>{pathExplanation(selected)}</small>
    </div>:showParking?<small>Нажмите на коричневую точку, чтобы посмотреть путь до парковки</small>:
      <small><span>В пределах лимита</span> <span>Дальше или нет маршрута</span></small>}
  </div>
}

function pathExplanation(item){
  if(!item.path?.length)return 'На местной карте путь не найден'
  return 'Пунктиром показан примерный подход к дорожной сети. Входы и проходы через двор могут отличаться.'
}
