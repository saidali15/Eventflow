import {Link,NavLink,Route,Routes} from 'react-router-dom'
import {Activity,ArrowLeft,GitFork,Radio} from 'lucide-react'
import {Dashboard} from './overview'
import {Breakdown} from './charts'
import {Diagram} from './topology'
import type {ComponentProps} from 'react'
import {Brand,Button,Panel,Status,Title} from './ui'
import type {Analytics,Point} from './api'

const base=Date.UTC(2026,0,14)
const iso=(offset:number)=>new Date(base+offset*3600000).toISOString()
const events:Point[]=Array.from({length:48},(_,i)=>[iso(i/2),Math.round(74+19*Math.sin(i*.31)+13*Math.sin(i*1.14)+(i===31?64:0))])
const deliveries:Point[]=events.map(([date,value],i)=>[date,Math.round(value*(1.62+.13*Math.cos(i*.41)))])
const totalEvents=events.reduce((sum,[,value])=>sum+value,0)
const total=deliveries.reduce((sum,[,value])=>sum+value,0)
const data:Analytics={
  start:iso(0),end:iso(24),interval:'30 minutes',total_events:totalEvents,total_deliveries:total,pending_deliveries:63,
  active_endpoints:12,failed_deliveries:104,events,deliveries,
  delivery_statuses:[{name:'DELIVERED',value:total-193},{name:'PENDING',value:63},{name:'FAILED',value:104},{name:'RETRY_SCHEDULED',value:26}],
  event_types:[{name:'order.created',value:1240},{name:'device.offline',value:550},{name:'payment.completed',value:920},{name:'deployment.completed',value:506}],
  sources:[{name:'orders-api',value:1240},{name:'payments',value:920},{name:'device-gateway',value:550},{name:'deploy-agent',value:506}],
  heatmap:Array.from({length:168},(_,i)=>['2026-01-'+String(8+Math.floor(i/24)).padStart(2,'0'),i%24,
    Math.max(0,Math.round(18+15*Math.sin(i*.23)+6*Math.sin(i*1.9)))]),
  routing:[
    {source:'orders-api',event_type:'order.created',endpoint:'Inventory',endpoint_id:'1',status:'DELIVERED',value:1050},
    {source:'orders-api',event_type:'order.created',endpoint:'Fulfillment',endpoint_id:'2',status:'DELIVERED',value:921},
    {source:'payments',event_type:'payment.completed',endpoint:'Ledger',endpoint_id:'3',status:'DELIVERED',value:820},
    {source:'device-gateway',event_type:'device.offline',endpoint:'Incident desk',endpoint_id:'4',status:'FAILED',value:104},
    {source:'deploy-agent',event_type:'deployment.completed',endpoint:'Audit warehouse',endpoint_id:'5',status:'PENDING',value:63},
  ],
  recent:['order.created','payment.completed','device.offline','deployment.completed'].map((name,i)=>
    ({id:'demo-'+i,event_type:name,created_at:iso(23-i/2),source:['orders-api','payments','device-gateway','deploy-agent'][i]})),
}
const demoServices = ['Publisher','FastAPI','PostgreSQL','Outbox relay','RabbitMQ','Delivery workers','Customer endpoints']
const demoNodes: ComponentProps<typeof Diagram>['nodes'] = demoServices.map((label,index)=>({
  id:String(index), type:'service', position:{x:(index%4)*230,y:Math.floor(index/4)*130},
  data:{label,status:'Synthetic example',note:'Deterministic demo topology. This service represents an example deployment.'},
}))
const demoEdges = demoServices.slice(1).map((_,index)=>({id:'demo-edge-'+index,source:String(index),target:String(index+1),type:'smoothstep'}))

export default function Demo() {
  return <div className="shell demo-shell"><aside className="sidebar"><header><Brand/></header><nav><section>
    <h2>Demo workspace</h2><NavLink to="/demo" end><Radio size={17}/> Command Center</NavLink>
    <NavLink to="/demo/analytics"><GitFork size={17}/> Analytics</NavLink><NavLink to="/demo/infrastructure"><GitFork size={17}/> Topology</NavLink><NavLink to="/demo/traces"><Activity size={17}/> Traces</NavLink>
  </section></nav><footer><Link to="/login"><ArrowLeft size={16}/> Sign in</Link></footer></aside><main className="content">
    <header className="demo-banner"><Status value="Demo mode"/><span>Deterministic synthetic data · Read-only</span><Button asChild><Link to="/login">Open live workspace</Link></Button></header>
    <Routes><Route path="infrastructure" element={<><Title name="Infrastructure Explorer" note="Inspect a synthetic deployment and its dependencies."/>
      <Diagram label="Example deployment" nodes={demoNodes} edges={demoEdges}/>
      <Panel title="Sample queue and workers"><div className="service-strip"><div><b>Ready messages</b><strong>380</strong></div>
        <div><b>Unacknowledged</b><strong>18</strong></div><div><b>Active workers</b><strong>8</strong></div></div></Panel></>}/>
      <Route path="traces" element={<><Title name="Trace waterfall" note="Synthetic spans for a sample webhook delivery."/><Panel title="order.created · example trace">
      <div className="waterfall">{[['API request',0,38],['Authentication',6,10],['Database transaction',17,21],['Queue wait',38,27],['Worker dispatch',65,35],['Webhook HTTP request',72,24]].map(([name,start,duration])=>
        <div key={String(name)}><span>{name}</span><div><i style={{marginLeft:start+'%',width:duration+'%'}}/></div><code>{duration} ms</code></div>)}</div></Panel></>}/>
      <Route path="analytics" element={<><Title name="Analytics" note="Explore synthetic event volumes and delivery routes."/><Dashboard data={data} advanced demo/>
        <Breakdown title="Synthetic webhook latency distribution" counts={[{name:'0–50 ms',value:2900},{name:'50–100 ms',value:2050},{name:'100–200 ms',value:840},{name:'200–400 ms',value:193},{name:'400+ ms',value:14}]}/></>}/>
      <Route path="*" element={<><Title name="Command Center" note="Explore sample event traffic and delivery outcomes."/><Dashboard data={data} demo/></>}/></Routes>
  </main></div>
}
