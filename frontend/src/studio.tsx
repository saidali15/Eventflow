import {lazy, Suspense, useState, type CSSProperties, type FormEvent} from 'react'
import {Link} from 'react-router-dom'
import {useQueryClient} from '@tanstack/react-query'
import {Braces, Send} from 'lucide-react'
import {API, eventPayload, eventTypePattern} from './api'
import {NoScope, useScope} from './shell'
import {Button, Empty, ActionError, Json, Loading, Panel, Status, Title} from './ui'

const Editor = lazy(()=>import('./studio-editor'))
const templates: Record<string,[string,object]> = {
  'sensor.reading':['raspberry-pi',{device_id:'pi-01',temperature_c:23.6}],
  'order.created':['orders',{order_id:'ORD-1001',amount:5000,currency:'INR'}],
  'payment.completed':['payments',{payment_id:'PAY-1001',amount:5000}],
  'device.offline':['device-monitor',{device_id:'sensor-17',site:'north'}],
  'deployment.failed':['deployments',{service:'api',revision:'9a012f'}],
  'user.registered':['accounts',{user_id:'usr-1001'}],
  'custom.event':['example',{}],
}
type Result = {status:number; duration:number; body:unknown; event?:string; deliveries?:number; headers:Record<string,string>}

export default function Studio() {
  const scope = useScope()
  return scope.env ? <Publisher key={scope.key.join('/')} environment={scope.env.name} environmentId={scope.env.id}/> :
    <><Title name="Developer Studio" note="Compose and publish events through the ingestion API."/><NoScope/></>
}
function Publisher({environment,environmentId}: {environment:string;environmentId:string}) {
  const [eventType,setType] = useState('');
  const [source,setSource] = useState('');
  const [external,setExternal] = useState('');
  const [key,setKey] = useState('');
  const [payload,setPayload] = useState('{}');
  const [result,setResult] = useState<Result>();
  const [error,setError] = useState<Error>();
  const [busy,setBusy] = useState(false);
  const [requestWidth,setRequestWidth] = useState(50);
  const client=useQueryClient()
  const deployTemplate=(name:string)=>{
    const template=templates[name]
    if(template){setType(name);setSource(template[0]);setPayload(JSON.stringify(template[1],null,2));setError(undefined)}
  }
  function parse() { return eventPayload.parse(JSON.parse(payload)) }
  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(undefined);setResult(undefined)
    let data
    try {data=parse()} catch {setError(new Error('Payload must be a valid JSON object.'));return}
    if (!eventTypePattern.test(eventType)) {setError(new Error('Use letters, digits, dots, underscores or hyphens for the event type.'));return}
    if (!/^ef_[0-9a-f]{20}\.[A-Za-z0-9_-]{32,80}$/.test(key.trim())) {
      setError(new Error('Paste the complete API key from its creation dialog, including the part after the dot.'))
      return
    }
    setBusy(true)
    const start=performance.now()
    try {
      const response=await fetch(API+'/events',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+key.trim(),'X-EventFlow-Environment':environmentId},
        body:JSON.stringify({event_type:eventType,source,external_event_id:external || null,payload:data})})
      const body=await response.json()
      const headers=Object.fromEntries(['content-type','x-request-id'].flatMap(name=>{
        const value=response.headers.get(name);return value ? [[name,value]] : []
      }))
      setResult({status:response.status,duration:Math.round(performance.now()-start),body,
        event:response.ok?body.event_id:undefined,deliveries:response.ok?body.created_deliveries:undefined,headers})
      if(response.ok) await client.invalidateQueries({queryKey:['api']})
    } catch (err) {setError(err instanceof Error ? err : new Error('Connection failed.'))}
    finally {setBusy(false)}
  }
  return <><Title name="Developer Studio" note="Publish a real event and inspect the API response."
    action={<label className="studio-divider">Request pane width<input type="range" min="35" max="65"
      value={requestWidth} onChange={event=>setRequestWidth(Number(event.target.value))}/></label>}/>
    <div className="studio-grid" style={{'--request-width':requestWidth/100} as CSSProperties}><Panel title="Request" note={'POST '+API+'/events'}>
      <form className="form" onSubmit={publish}>
        <p className="hint">Use an API key for {environment}. The credential determines where this event is stored.</p>
        <label>Example template<select defaultValue="" onChange={e=>deployTemplate(e.target.value)}><option value="">Choose a template</option>
          {Object.keys(templates).map(name=><option key={name}>{name}</option>)}</select></label>
        <div className="fields-two"><label>Event type<input required maxLength={120} placeholder="order.created" value={eventType} onChange={e=>setType(e.target.value)}/></label>
          <label>Source<input required maxLength={120} placeholder="order-service" value={source} onChange={e=>setSource(e.target.value)}/></label></div>
        <label>External event ID<input maxLength={200} value={external} onChange={e=>setExternal(e.target.value)}/></label>
        <label>Environment API key<input type="password" required autoComplete="off" value={key} onChange={e=>setKey(e.target.value)}/></label>
        <div className="editor-label"><span id="payload-label">JSON payload</span><Button type="button" onClick={()=>{
          try {setPayload(JSON.stringify(parse(),null,2));setError(undefined)} catch {setError(new Error('Payload must be a valid JSON object.'))}
        }}><Braces size={14}/> Format</Button></div>
        <div className="editor-frame"><Suspense fallback={<Loading/>}><Editor value={payload} onChange={setPayload}/></Suspense></div>
        <details><summary>Request preview</summary><pre className="wrap">{'Content-Type: application/json\nAuthorization: Bearer ••••••••\nX-EventFlow-Environment: '+environmentId+'\n\n'+JSON.stringify({event_type:eventType,source,external_event_id:external || null},null,2)+'\n\nPayload\n'+payload}</pre></details>
        {error && <ActionError error={error}/>}
        <Button className="primary" type="submit" disabled={busy}><Send size={16}/> {busy?'Publishing…':'Publish event'}</Button>
        <p className="hint">Matching endpoints receive pending delivery records. Configured workers process those records asynchronously.</p>
      </form>
    </Panel><Panel title="Response" note="Response body and request timing">
      {result ? <><div className="response-summary"><Status value={result.status===202?'Accepted':'FAILED'}/> <b>HTTP {result.status}</b> <span>{result.duration} ms</span></div>
        {result.event && <p><Link className="accent" to={'/events/'+result.event}>Open event and {result.deliveries} pending deliveries</Link></p>}
        <Json value={result.body}/><details><summary>Response headers</summary><Json value={result.headers}/></details></> :
        busy ? <Loading/> : <Empty text="Publish an event to inspect its response."/>}
    </Panel></div>
  </>
}
