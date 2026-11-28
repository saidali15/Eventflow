import {useMutation, useQueryClient} from "@tanstack/react-query"
import {useState} from 'react'
import {Link, useParams, useSearchParams} from 'react-router-dom'
import {RefreshCw, ArrowUpRight} from 'lucide-react'
import {request, stamp, useApi, type Infrastructure, type Page, type RecordRow} from './api'
import {NoScope, useScope} from './shell'
import {columns, DataTable, Pagination} from './table'
import {Button, CopyButton, Empty, ActionError, ErrorState, Json, Loading, Modal, Panel, Status, SuccessToast, Title, useSuccessNotice} from './ui'

const names: Record<string,string> = {events:'Event Stream', deliveries:'Deliveries', audit:'Audit Logs', endpoints:'Endpoint'}
const rowLink = (kind:string,id:unknown) => <Link className="table-link mono" to={'/'+kind+'/'+String(id)}>{String(id).slice(0,12)}<ArrowUpRight size={12}/></Link>
const time: [string,string,(row:RecordRow)=>string] = ['created_at','Timestamp',r=>stamp(r.created_at)]
const deliveryFields = columns(['id','Delivery ID',r=>rowLink('deliveries',r.id)],
  ['event_id','Event ID',r=>rowLink('events',r.event_id)],['event_type','Event type'],['endpoint_name','Endpoint'],['status','Status'],
  ['attempt_count','Attempts'],['last_attempt_at','Last attempt',r=>stamp(r.last_attempt_at)],
  ['next_retry_at','Next retry',r=>stamp(r.next_retry_at)],time)

export default function Explorer({kind}: {kind:string}) {
  const {id} = useParams()
  const scope = useScope()
  if (id) return <Detail key={kind+id+scope.key.join('/')} kind={kind} id={id}/>
  return <Listing key={kind+scope.key.join('/')} kind={kind}/>
}

function Listing({kind}: {kind:string}) {
  const scope = useScope()
  const [params,setParams] = useSearchParams()
  const [offset,setOffset] = useState(0)
  const filters = kind==='events' ? [['search','Search'],['event_type','Event type'],['source','Source']] :
    kind==='deliveries' ? [['event_type','Event type']] : [['action','Action'],['resource_type','Resource type']]
  const scopePath = kind==='audit' ? scope.org && '/organizations/'+scope.org.id : scope.env && '/environments/'+scope.env.id
  const query = new URLSearchParams(params)
  query.set('offset',String(offset))
  const data = useApi<Page>(scopePath ? scopePath+'/'+kind+'?'+query : undefined,scope.key,{refresh:true})
  const endpoints = useApi<RecordRow[]>(kind==='deliveries' && scope.env ? '/environments/'+scope.env.id+'/endpoints' : undefined,scope.key)
  const update = (field:string,value:string) => {
    const next = new URLSearchParams(params)
    if(value) next.set(field,value); else next.delete(field)
    setOffset(0);setParams(next,{replace:true})
  }
  const fields = kind==='deliveries' ? deliveryFields : kind==='audit' ? columns(time,['actor_name','Actor'],['action','Action'],
    ['resource_type','Resource'],['resource_id','Resource ID'],['details','Metadata',r=><code>{JSON.stringify(r.details)}</code>]) :
    columns(time,['id','Event ID',r=>rowLink('events',r.id)],['event_type','Event type'],['source','Source'],
      ['external_event_id','External ID'],['environment_id','Environment',()=>scope.env?.name],['delivery_count','Deliveries'],
      ['preview','Inspect',r=><details className="event-preview"><summary>Preview</summary>
        <dl><dt>ID</dt><dd className="mono">{r.id}</dd><dt>Source</dt><dd>{String(r.source)}</dd></dl>
        <CopyButton value={r.id} label="Copy event ID"/></details>],
      ['delivery_statuses','Outcomes',r=>Object.entries((r.delivery_statuses ?? {}) as Record<string,number>).map(([status,count])=>
        <span className="inline-status" key={status}><Status value={status}/> {count}</span>)])
  return <><Title name={names[kind]} note={kind==='events'?'Inspect the persisted event log and its delivery obligations.':kind==='deliveries'?'Track delivery obligations by endpoint and status.':'Review administrative changes and accepted events.'}
    action={scopePath && <Button onClick={()=>void data.refetch()} disabled={data.isFetching}><RefreshCw size={15}/> Refresh now</Button>}/>
    {!scopePath ? <NoScope/> : <Panel>
      <div className="filters">{filters.map(([field,label])=><label key={field}>{label}<input value={params.get(field) ?? ''} onChange={e=>update(field,e.target.value)}/></label>)}
        {kind!=='audit' && ['start','end'].map(field=><label key={field}>{field==='start'?'From (UTC)':'Before (UTC)'}<input type="date"
          value={params.get(field)?.slice(0,10) ?? ''} onChange={e=>update(field,e.target.value ? e.target.value+'T00:00:00Z' : '')}/></label>)}
        {kind==='events' && <label>Order<select value={params.get('sort') ?? 'desc'} onChange={e=>update('sort',e.target.value)}><option value="desc">Newest first</option><option value="asc">Oldest first</option></select></label>}
        {kind==='deliveries' && <><label>Status<select value={params.get('status') ?? ''} onChange={e=>update('status',e.target.value)}><option value="">All statuses</option>
          {['PENDING','QUEUED','PROCESSING','RETRY_SCHEDULED','DELIVERED','FAILED','CANCELLED'].map(status=><option key={status}>{status}</option>)}</select></label>
          <label>Endpoint<select value={params.get('endpoint_id') ?? ''} onChange={e=>update('endpoint_id',e.target.value)}><option value="">All endpoints</option>
            {endpoints.data?.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label></>}
      </div>
      {data.isPending ? <Loading/> : data.error ? <ErrorState error={data.error}/> :
        <><DataTable rows={data.data.items} fields={fields}/><Pagination page={data.data} onChange={setOffset}/></>}
    </Panel>}
  </>
}

function Detail({kind,id}: {kind:string;id:string}) {
  const scope = useScope()
  const [tab,setTab] = useState('Overview')
  const [offset,setOffset] = useState(0)
  const item = useApi<RecordRow>('/'+kind+'/'+id,scope.key,{refresh:true})
  const cache = useQueryClient()
  const feedback = useSuccessNotice()
  const capabilities = useApi<Infrastructure>(scope.admin && kind!=='events' ? '/infrastructure' : undefined, [scope.user.id])
  const [replayOpen,setReplayOpen] = useState(false)
  const signing = useMutation({mutationFn:()=>request<{secret:string}>('/endpoints/'+id+'/signing-secret')})
  const replay = useMutation({mutationFn:()=>request('/deliveries/'+id+'/replay',{method:'POST'}),
    onSuccess:()=>{setReplayOpen(false);feedback.showNotice('Delivery replay queued.');void cache.invalidateQueries({queryKey:['api']})}})

  const visible = item.data?.environment_id === scope.env?.id
  const tabs = kind==='events' ? ['Overview','Payload','Deliveries'] : kind==='deliveries' ? ['Overview','Attempts'] : ['Overview','Subscriptions','Deliveries']
  const relatedPath = tab==='Attempts'?'/deliveries/'+id+'/attempts?offset='+offset :
    tab==='Deliveries' ? (kind==='events'?'/events/'+id+'/deliveries?offset='+offset:'/environments/'+scope.env?.id+'/deliveries?endpoint_id='+id+'&offset='+offset) : undefined
  const related = useApi<Page>(visible ? relatedPath : undefined,scope.key,{refresh:true})
  const subs = useApi<RecordRow[]>(visible && tab==='Subscriptions' ? '/endpoints/'+id+'/subscriptions' : undefined,scope.key)
  const title = kind==='events' ? String(item.data?.event_type ?? 'Event') : kind==='deliveries' ? 'Delivery details' : item.data?.name ?? 'Endpoint'
  const fields = kind==='events' ? ['source','external_event_id','environment_id','created_at'] :
    kind==='deliveries' ? ['status','event_id','endpoint_id','target_url','attempt_count','created_at','last_attempt_at','next_retry_at','completed_at'] :
      ['url','description','status','timeout_seconds','created_at','updated_at']
  return <><Title name={visible?title:names[kind]} note={visible?id:'Inspect a record in the selected environment.'}
    action={visible && <>
      <CopyButton value={id} label="Copy ID"/>
      {scope.admin && capabilities.data?.capabilities.delivery_processing && kind==='endpoints' &&
        <Button disabled={signing.isPending} onClick={()=>signing.mutate()}>Show signing secret</Button>}
      {scope.admin && capabilities.data?.capabilities.manual_replay && kind==='deliveries' && item.data?.status==='FAILED' &&
        <Button onClick={()=>{replay.reset();setReplayOpen(true)}}>Replay delivery</Button>}
    </>}/>
    <SuccessToast notice={feedback.notice} onDismiss={feedback.dismissNotice}/>
    {signing.error && <ActionError error={signing.error}/>}
    {signing.data && <Modal title="Webhook signing secret" onClose={()=>signing.reset()}>
      <p>Share this secret with the endpoint operator to verify EventFlow webhook signatures.</p>
      <CopyButton value={signing.data.data.secret} label="Copy signing secret"/>
    </Modal>}
    {replayOpen && <Modal title="Replay this delivery?" onClose={()=>setReplayOpen(false)}>
      <p>This queues another attempt to send the original event to the recorded destination.</p>
      {replay.error && <ActionError error={replay.error}/>}
      <Button className="primary" disabled={replay.isPending} onClick={()=>replay.mutate()}>Queue replay</Button>
    </Modal>}
    {item.isPending ? <Loading/> : item.error ? <ErrorState error={item.error}/> : !visible ?
      <Empty text="This record is outside the selected environment."/> :
      <Panel><div className="tabs" aria-label="Details">{tabs.map(label=><Button key={label} className={tab===label?'selected':''}
        onClick={()=>{setTab(label);setOffset(0)}}>{label}</Button>)}</div>
        {tab==='Overview' && <><dl className="details">{fields.map(field=><div key={field}><dt>{field.replaceAll('_',' ')}</dt>
          <dd>{field==='status' ? <Status value={String(item.data[field])}/> : field==='event_id' ? rowLink('events',item.data[field]) :
            field.endsWith('_at') ? stamp(item.data[field]) : String(item.data[field] ?? '—')}</dd></div>)}</dl>
          {kind==='deliveries' && <div className="timeline"><Status value="PENDING"/><span>Delivery obligation recorded</span><time>{stamp(item.data.created_at)}</time></div>}
          {kind==='endpoints' && <><Button asChild><Link to="/routing">Manage event subscriptions</Link></Button>
            <p className="hint">Delivery success and latency depend on recorded attempts.</p></>}</>}
        {tab==='Payload' && <Json value={item.data.payload}/>}
        {tab==='Subscriptions' && (subs.isPending ? <Loading/> : subs.error ? <ErrorState error={subs.error}/> :
          <DataTable rows={subs.data} fields={columns(['event_type','Event type'],['is_active','Active'],time)}/>)}
        {relatedPath && (related.isPending ? <Loading/> : related.error ? <ErrorState error={related.error}/> : <>
          <DataTable rows={related.data.items} fields={tab==='Deliveries'?deliveryFields:columns(time,['attempt_number','Attempt'],['status','Status'],
            ['http_status_code','HTTP status'],['duration_ms','Duration (ms)'],['error_code','Error'])} empty={tab==='Attempts'?'No delivery attempts have been recorded.':'No delivery obligations were recorded.'}/>
          <Pagination page={related.data} onChange={setOffset}/></>)}
      </Panel>}
  </>
}
