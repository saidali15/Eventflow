import {useEffect, useRef, useState} from 'react'
import {init,use,type EChartsCoreOption} from 'echarts/core'
import {BarChart,HeatmapChart,LineChart,PieChart,SankeyChart} from 'echarts/charts'
import {DataZoomComponent,GridComponent,LegendComponent,TooltipComponent,VisualMapComponent,GraphicComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'
import {Download, Maximize2, Minimize2, RotateCcw} from 'lucide-react'
import {Button, Empty, Panel} from './ui'
import type {Count,Point,RouteCount} from './api'

use([BarChart,HeatmapChart,LineChart,PieChart,SankeyChart,DataZoomComponent,GridComponent,LegendComponent,TooltipComponent,VisualMapComponent,GraphicComponent,CanvasRenderer])
export const colors = {violet:'#a78bfa',emerald:'#34d399',amber:'#fbbf24',red:'#f87171',muted:'#9999a6',grid:'#252530',blue:'#60a5fa'}
export const statusColor: Record<string,string> = {PENDING:colors.amber,DELIVERED:colors.emerald,FAILED:colors.red,QUEUED:colors.blue}
const base = {backgroundColor:'transparent',animation:false,textStyle:{color:colors.muted,fontFamily:'Geist Variable, sans-serif'},
  tooltip:{trigger:'axis',axisPointer:{type:'cross'},backgroundColor:'#181821',borderColor:'#353542',textStyle:{color:'#eee'},renderMode:'richText'}}
const axis = {axisLine:{lineStyle:{color:colors.grid}},splitLine:{lineStyle:{color:colors.grid,type:'dashed'}},axisLabel:{color:colors.muted}}
type ChartClick = {name?:string;value?:unknown}
export function Canvas({options,label,onClick,height=260}: {options:EChartsCoreOption;label:string;onClick?:(point:ChartClick)=>void;height?:number}) {
  const element = useRef<HTMLDivElement>(null)
  const chart = useRef<ReturnType<typeof init>>(null)
  const click = useRef(onClick)
  useEffect(()=>{click.current=onClick},[onClick])
  useEffect(()=>{
    const node=element.current
    if(!node) return
    const instance=init(node)
    chart.current=instance
    const observer=new ResizeObserver(()=>instance.resize())
    observer.observe(node)
    instance.on('click',point=>click.current?.(point as ChartClick))
    return ()=>{observer.disconnect();instance.dispose();chart.current=null}
  },[])
  useEffect(()=>{chart.current?.setOption(options,true)},[options])
  return <div ref={element} style={{height}} role="img" aria-label={label}/>
}

function download(rows: (string|number)[][], name:string) {
  const csv = rows.map(row=>row.map(value=>'"'+String(value).replaceAll('"','""')+'"').join(',')).join('\n')
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}))
  const anchor=document.createElement('a');anchor.href=url;anchor.download=name+'.csv';anchor.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export function Traffic({events,deliveries,range}: {events:Point[];deliveries:Point[];range?:[string,string]}) {
  const [expanded,setExpanded]=useState(false)
  const [reset,setReset]=useState(0)
  const hasTraffic = events.length > 0 || deliveries.length > 0
  const line=(name:string,data:Point[],color:string)=>({name,data,type:'line',showSymbol:data.length===1,symbolSize:7,lineStyle:{width:2},
    areaStyle:{opacity:.23,color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color},{offset:1,color:'transparent'}]}},itemStyle:{color}})
  return <Panel className={expanded?'expanded panel-chart':'panel-chart'} title="Event traffic" note="Events ingested and delivery obligations recorded"
    action={hasTraffic && <div className="actions"><Button className="icon" aria-label="Reset chart zoom" onClick={()=>setReset(reset+1)}><RotateCcw size={15}/></Button>
      <Button className="icon" aria-label="Export event traffic as CSV" onClick={()=>download([['series','bucket_utc','count'],...events.map(([t,v])=>['events',t,v]),...deliveries.map(([t,v])=>['deliveries',t,v])],'event-traffic')}><Download size={15}/></Button>
      <Button className="icon" aria-label={expanded?'Close chart fullscreen':'Expand chart'} onClick={()=>setExpanded(!expanded)}>{expanded?<Minimize2 size={15}/>:<Maximize2 size={15}/>}</Button></div>}>
    {hasTraffic ? <><Canvas key={reset} height={expanded?Math.max(300,window.innerHeight-180):270} label="Time series for events and deliveries"
      options={{...base,useUTC:true,grid:{left:45,right:22,top:38,bottom:43},legend:{top:2,left:4,textStyle:{color:colors.muted}},
        xAxis:{type:'time',min:range?.[0],max:range?.[1],...axis},yAxis:{type:'value',minInterval:1,...axis},
        dataZoom:[{type:'inside'},{type:'slider',height:12,bottom:8,borderColor:colors.grid,brushSelect:false}],
        series:[line('Events ingested',events,colors.violet),line('Deliveries created',deliveries,colors.emerald)]}}/>
      <details><summary>View traffic data (UTC)</summary><div className="chart-data">{[...events.map(([time,value])=>({time,value,label:'Events'})),...deliveries.map(([time,value])=>({time,value,label:'Deliveries'}))].map(row=><div key={row.label+row.time}><time>{row.time}</time><span>{row.label}</span><b>{row.value}</b></div>)}</div></details></> :
      <Empty text="No traffic was recorded for this time range."/>}
  </Panel>
}
export function Spark({points,color=colors.violet}: {points:Point[];color?:string}) {
  if(points.length<2)return null
  return <Canvas height={32} label="Historical values" options={{animation:false,grid:{left:0,right:0,top:2,bottom:2},
    xAxis:{type:'time',show:false},yAxis:{type:'value',show:false},series:[{type:'line',data:points,showSymbol:false,lineStyle:{color,width:1.5}}]}}/>
}
export function Outcomes({counts,onSelect}: {counts:Count[];onSelect?:(name:string)=>void}) {
  const total=counts.reduce((n,row)=>n+row.value,0)
  return <Panel title="Delivery outcomes" note="Distribution by recorded status">
    {total ? <><Canvas label="Delivery outcome distribution" height={215} onClick={point=>point.name&&onSelect?.(point.name)}
      options={{...base,tooltip:{...base.tooltip,trigger:'item'},series:[{type:'pie',radius:['67%','87%'],center:['50%','51%'],label:{show:false},
        data:counts.map(row=>({...row,itemStyle:{color:statusColor[row.name] ?? colors.violet}}))}],
        graphic:[{type:'text',left:'center',top:'43%',style:{text:String(total),fill:'#fafafa',fontSize:25,fontWeight:'bold'}},
        {type:'text',left:'center',top:'57%',style:{text:'Total deliveries',fill:colors.muted,fontSize:11}}]}}/>
      <div className="chart-legend">{counts.map(row=>{
        const detail = <><i style={{background:statusColor[row.name] ?? colors.violet}}/><span>{row.name.replaceAll('_',' ')}</span><b>{row.value}</b><small>{(row.value/total*100).toFixed(1)}%</small></>
        return onSelect ? <Button className="legend-row" key={row.name} onClick={()=>onSelect(row.name)}>{detail}</Button> :
          <div className="legend-row static" key={row.name}>{detail}</div>
      })}</div></> :
      <Empty text="No delivery obligations in this time range."/>}
  </Panel>
}
export function Heatmap({points,onHour}: {points:[string,number,number][];onHour?:(day:string,hour:number)=>void}) {
  const days=[...new Set(points.map(([day])=>day))].sort()
  return <Panel title="Activity heatmap" note="Hourly event activity · UTC">
    {days.length ? <><Canvas label="Event activity by UTC hour and day" height={Math.max(165,Math.min(days.length*20+80,380))}
      onClick={point=>{const value=point.value as number[];if(value)onHour?.(days[value[1]],value[0])}}
      options={{...base,tooltip:{...base.tooltip,trigger:'item',formatter:(p:{value:number[]})=>days[p.value[1]]+' '+String(p.value[0]).padStart(2,'0')+':00 UTC · '+p.value[2]+' events'},
        grid:{left:88,right:16,top:10,bottom:56},xAxis:{type:'category',data:Array.from({length:24},(_,i)=>String(i).padStart(2,'0')+':00'),...axis},
        yAxis:{type:'category',data:days,...axis},visualMap:{min:0,max:Math.max(1,...points.map(p=>p[2])),orient:'horizontal',bottom:0,left:'center',
          textStyle:{color:colors.muted},inRange:{color:['#242035','#5733a0','#a78bfa']}},
        series:[{type:'heatmap',data:points.map(([d,h,n])=>[h,days.indexOf(d),n]),itemStyle:{borderColor:'#111115',borderWidth:2}}]}}/>
      <details><summary>View hourly counts</summary><div className="chart-data">{points.map(([day,hour,count])=><div key={day+hour}>{onHour ? <Button onClick={()=>onHour(day,hour)}>{day} {String(hour).padStart(2,'0')}:00 UTC</Button> :
        <span>{day} {String(hour).padStart(2,'0')}:00 UTC</span>}<b>{count}</b></div>)}</div></details></> :
      <Empty text="No hourly activity in this time range."/>}
  </Panel>
}
export function Breakdown({title,counts}: {title:string;counts:Count[]}) {
  const rows=counts.slice(0,10).reverse()
  return <Panel title={title}>{rows.length ? <><Canvas label={title} height={220} options={{...base,grid:{containLabel:true,left:10,right:22,top:5,bottom:14},
    xAxis:{type:'value',minInterval:1,...axis},yAxis:{type:'category',data:rows.map(row=>row.name),...axis,axisLabel:{color:colors.muted,width:110,overflow:'truncate'}},
    series:[{type:'bar',data:rows.map(row=>row.value),itemStyle:{color:colors.violet},barMaxWidth:16}]}}/>
    <details><summary>View exact counts</summary><div className="chart-data">{counts.map(row=><div key={row.name}>{row.name}<b>{row.value}</b></div>)}</div></details></> :
    <Empty text="No activity in this time range."/>}</Panel>
}
export function Sankey({routes}: {routes:RouteCount[]}) {
  const nodes=new Map<string,string>();const links=new Map<string,{source:string;target:string;value:number}>()
  for(const row of routes){
    const stages=[['source:'+row.source,row.source],['type:'+row.event_type,row.event_type],
      ['endpoint:'+row.endpoint_id,row.endpoint],['status:'+row.status,row.status]]
    stages.forEach(([id,label],index)=>{
      nodes.set(id,label)
      if(index===0)return
      const source=stages[index-1][0];const key=JSON.stringify([source,id]);const previous=links.get(key)
      links.set(key,{source,target:id,value:(previous?.value ?? 0)+row.value})
    })
  }
  return <Panel title="Routing volume" note="Delivery obligations · up to 60 highest-volume route groups">
    {routes.length ? <><Canvas label="Delivery routing from source through endpoint to status" height={320}
      options={{...base,tooltip:{...base.tooltip,trigger:'item',formatter:(p:{name:string;dataType:string;data:{source?:string;target?:string;value?:number}})=>
        p.dataType==='edge'?(nodes.get(p.data.source ?? '')+' → '+nodes.get(p.data.target ?? '')+' · '+p.data.value+' deliveries'):(nodes.get(p.name) ?? p.name)},
        series:[{type:'sankey',left:12,right:135,nodeAlign:'justify',nodeGap:11,nodeWidth:13,
          label:{color:colors.muted,formatter:(p:{name:string})=>nodes.get(p.name) ?? p.name,width:120,overflow:'truncate'},
          data:[...nodes.keys()].map(name=>({name})),links:[...links.values()],lineStyle:{color:'gradient',opacity:.32}}]}}/>
      <details><summary>View routing counts</summary><div className="chart-data">{routes.map(r=><div key={JSON.stringify([r.source,r.event_type,r.endpoint_id,r.status])}>
        {r.source} → {r.event_type} → {r.endpoint} → {r.status}<b>{r.value}</b></div>)}</div></details></> : <Empty text="No matched deliveries in this time range."/>}
  </Panel>
}
