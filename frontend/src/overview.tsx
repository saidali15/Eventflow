import {useState} from 'react'
import {Link,useNavigate} from 'react-router-dom'
import {Activity,ArrowUpRight,Clock,GitFork,Layers3,Radio,RefreshCw,Server,Webhook} from 'lucide-react'
import {number,stamp,useApi,type Analytics,type Infrastructure,type Page,type RecordRow} from './api'
import {Breakdown,Heatmap,Outcomes,Sankey,Spark,Traffic} from './charts'
import {NoScope,useScope} from './shell'
import {Button,Empty,ErrorState,Loading,Panel,Status,Title} from './ui'

export function Dashboard({data,advanced=false,demo=false}: {data:Analytics;advanced?:boolean;demo?:boolean}) {
  const navigate=useNavigate()
  const duration=(Date.parse(data.end)-Date.parse(data.start))/3600000
  const success=data.delivery_statuses.find(row=>row.name==='DELIVERED')?.value ?? 0
  const terminal = success + data.failed_deliveries
  const deliveryRate = demo ? data.total_deliveries : terminal
  const compare = (current:number, previous?:number) => previous === undefined ? undefined :
    (current > previous ? '+' : '') + number(current - previous) + ' vs prior period'
  const metrics=[
    {label:'Total events',value:number(data.total_events),icon:Radio,to:'/events',points:data.events,note:compare(data.total_events,data.previous_events)},
    {label:'Total deliveries',value:number(data.total_deliveries),icon:Layers3,to:'/deliveries',points:data.deliveries,note:compare(data.total_deliveries,data.previous_deliveries)},
    {label:'Pending deliveries',value:number(data.pending_deliveries),icon:Clock,to:'/deliveries?status=PENDING'},
    {label:'Delivery success rate',value:deliveryRate?(success/deliveryRate*100).toFixed(1)+'%':'—',icon:Activity,to:'/analytics',note:demo?'Synthetic outcomes':terminal?'Delivered ÷ completed':'No completed deliveries'},
    {label:'Average throughput',value:(data.total_events/duration).toLocaleString(undefined,{maximumFractionDigits:2})+'/h',icon:Activity,to:'/analytics',points:data.events},
    {label:'P95 latency',value:demo?'184 ms':'—',icon:Clock,to:'/analytics',note:demo?'Synthetic observation':'Awaiting delivery observations'},
    {label:'Active endpoints',value:number(data.active_endpoints),icon:Webhook,to:'/endpoints',note:'Current configuration'},
    {label:'Failed deliveries',value:number(data.failed_deliveries),icon:GitFork,to:'/deliveries?status=FAILED'},
  ]
  return <div className="dashboard"><div className="metrics">{metrics.map(({label,value,icon:Icon,to,points,note})=><article className="metric" key={label}>
    <div><span className="metric-icon"><Icon size={16}/></span>{!demo && <Link title={'Open '+label} aria-label={'Open '+label} to={to}><ArrowUpRight size={15}/></Link>}</div>
    <h2>{label}</h2><strong title={note}>{value}</strong>{note && <small>{note}</small>}{points && <Spark points={points}/>}
  </article>)}</div>
  <div className="chart-grid"><Traffic events={data.events} deliveries={data.deliveries} range={[data.start,data.end]}/>
    <Outcomes counts={data.delivery_statuses} onSelect={demo?undefined:status=>navigate('/deliveries?status='+encodeURIComponent(status))}/></div>
  <Heatmap points={data.heatmap} onHour={demo?undefined:(day,hour)=>{
    const start=new Date(day+'T00:00:00Z');start.setUTCHours(hour)
    navigate('/events?'+new URLSearchParams({start:start.toISOString(),end:new Date(+start+3600000).toISOString()}))
  }}/>
  {advanced && <><div className="equal-grid"><Breakdown title="Events by type" counts={data.event_types}/><Breakdown title="Events by source" counts={data.sources}/></div><Sankey routes={data.routing}/></>}
  <Panel title="Recent events" note="Latest accepted events in the selected range">
    {data.recent.length ? <div className="activity">{data.recent.map(row=><div key={row.id}><Radio size={16}/>
      {demo ? <b>{String(row.event_type)}</b> : <Link to={'/events/'+row.id}>{String(row.event_type)}</Link>}
      <span>{String(row.source)}</span><time>{stamp(row.created_at)}</time></div>)}</div> : <Empty text="Publish an event to populate this activity feed."/>}
  </Panel>
  {!demo && <div className="equal-grid">
    <Panel title="Recently configured endpoints">{data.recent_endpoints?.length ? <div className="activity">
      {data.recent_endpoints.map(row=><div key={row.id}><Webhook size={15}/><Link to={'/endpoints/'+row.id}>{row.name}</Link><span>{row.status}</span><time>{stamp(row.created_at)}</time></div>)}
    </div> : <Empty text="No endpoints were created in this range."/>}</Panel>
    <Panel title="Recent delivery obligations">{data.recent_deliveries?.length ? <div className="activity">
      {data.recent_deliveries.map(row=><div key={row.id}><Layers3 size={15}/><Link to={'/deliveries/'+row.id}>{row.id.slice(0,12)}</Link><span>{row.status}</span><time>{stamp(row.created_at)}</time></div>)}
    </div> : <Empty text="No deliveries were recorded in this range."/>}</Panel>
  </div>}</div>
}

function Setup() {
  const scope=useScope()
  const base=scope.env && '/environments/'+scope.env.id
  const keys=useApi<RecordRow[]>(base && base+'/api-keys',scope.key)
  const endpoints=useApi<RecordRow[]>(base && base+'/endpoints',scope.key)
  const subs=useApi<RecordRow[]>(base && base+'/subscriptions',scope.key)
  const events=useApi<{items:RecordRow[]}>(base && base+'/events?limit=1',scope.key)
  const steps:[string,string,boolean][]=[
    ['Organization','/organizations',!!scope.org],['Project','/projects',!!scope.project],
    ['Environment','/environments',!!scope.env],['API key','/keys',!!keys.data?.length],
    ['Endpoint','/endpoints',!!endpoints.data?.length],['Subscription','/routing',!!subs.data?.length],
    ['First event','/studio',!!events.data?.items.length],
  ]
  if(steps.every(step=>step[2]))return null
  return <Panel title="Workspace setup" note={steps.filter(step=>step[2]).length+' of 7 steps complete'}>
    <div className="setup">{steps.map(([label,path,complete])=><Link key={path} to={path}><Status value={complete?'ACTIVE':'PENDING'}/>{label}<ArrowUpRight size={14}/></Link>)}</div>
  </Panel>
}

const ranges=[['15','Last 15 minutes'],['60','Last hour'],['360','Last 6 hours'],['1440','Last 24 hours'],['10080','Last 7 days'],['43200','Last 30 days'],['custom','Custom range']]
const toIso = (value:string) => value ? new Date(value).toISOString() : ''
export default function Overview({analytics=false}: {analytics?:boolean}) {
  const scope=useScope()
  const [range,setRange]=useState('1440')
  const [live,setLive]=useState(true)
  const [start,setStart]=useState('')
  const [end,setEnd]=useState('')
  const dates = {start:toIso(start),end:toIso(end)}
  const custom = range==='custom'
  const path = scope.env ? '/environments/'+scope.env.id+'/analytics' : undefined
  const data = useApi<Analytics>(custom
    ? path && dates.start && dates.end ? path+'?'+new URLSearchParams(dates) : undefined
    : path,scope.key,{refresh:live,rollingMinutes:custom?undefined:Number(range)})
  const health=useApi<Infrastructure>('/infrastructure',[scope.user.id],{refresh:live})
  const audit=useApi<Page>(!analytics && scope.admin && scope.org ? '/organizations/'+scope.org.id+'/audit?limit=6' : undefined,scope.key,{refresh:live})
  const refresh = ()=> {
    if (path && (!custom || (dates.start && dates.end))) void data.refetch()
    if (!analytics) void health.refetch()
    if (!analytics && scope.admin && scope.org) void audit.refetch()
  }
  return <><Title name={analytics?'Analytics':'Command Center'} note={analytics?'Explore event volume, delivery outcomes and historical routes.':'Monitor event activity and delivery obligations across your environment.'}
    action={<><select aria-label="Time range" value={range} onChange={e=>setRange(e.target.value)}>{ranges.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>
      <Button aria-pressed={live} onClick={()=>setLive(!live)}>Auto-refresh {live?'on':'off'}</Button>
      <Button onClick={refresh} disabled={data.isFetching||(!analytics&&health.isFetching)}><RefreshCw size={15}/> Refresh now</Button></>}/>
    {data.dataUpdatedAt>0 && <p className="refresh-label">Updated {new Date(data.dataUpdatedAt).toLocaleTimeString()} · {live?'Every 10 seconds':'Manual refresh'}</p>}
    {!analytics && <section className="dashboard-entry" aria-label="Environment and publishing controls">
      <div><span>Workspace</span><strong>{scope.env?.name ?? 'Select an environment'}</strong></div>
      <div className="actions"><Button asChild><Link to="/guide">Integration guide</Link></Button>
        <Button className="primary" asChild><Link to="/studio"><Radio size={15}/> Publish event</Link></Button></div>
    </section>}
    {!analytics && <Setup/>}
    {range==='custom' && <Panel><div className="filters"><label>From<input type="datetime-local" value={start} onChange={e=>setStart(e.target.value)}/></label>
      <label>To<input type="datetime-local" value={end} onChange={e=>setEnd(e.target.value)}/></label></div></Panel>}
    {!scope.env ? <NoScope/> : custom && (!dates.start || !dates.end) ? <Empty text="Choose the start and end of your time range."/> :
      data.data ? <>{data.error && <ErrorState error={data.error}/>}<Dashboard data={data.data} advanced={analytics}/></> : data.error ? <ErrorState error={data.error}/> : <Loading/>}
    {!analytics && scope.admin && scope.org && <Panel title="Recent organization changes"
      action={<Button asChild><Link to="/audit">Open audit log</Link></Button>}>
      {audit.isPending ? <Loading/> : audit.error ? <ErrorState error={audit.error}/> : audit.data.items.length ?
        <div className="activity">{audit.data.items.map(row=><div key={row.id}><Activity size={15}/>
          <b>{String(row.action)}</b><span>{String(row.actor_name)}</span><time>{stamp(row.created_at)}</time>
        </div>)}</div> : <Empty text="No audit records have been written."/>}
    </Panel>}
    {!analytics && <Panel title="Infrastructure" note="Current platform health and capability status" action={<Button asChild><Link to="/infrastructure"><Server size={15}/> Explore topology</Link></Button>}>
      {health.isPending ? <Loading/> : health.error ? <ErrorState error={health.error}/> : <div className="service-strip">
        {['FastAPI','PostgreSQL','RabbitMQ','Redis','Outbox relay','Delivery workers'].map(name=><div key={name}><b>{name}</b><Status value={health.data.components[name] ?? 'Unknown'}/></div>)}
      </div>}
    </Panel>}
  </>
}
