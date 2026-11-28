import {useMemo,useState,type FormEvent} from 'react'
import {Background,BackgroundVariant,Controls,Handle,Position,ReactFlow,type Edge,type Node,type NodeProps} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {Database,GitFork,Maximize2,Minimize2,Plus,Server,Webhook} from 'lucide-react'
import {request,useApi,type Infrastructure,type RecordRow} from './api'
import {NoScope,useScope} from './shell'
import {columns,DataTable} from './table'
import {Button,Empty,ActionError, ErrorState,Loading,Modal,Panel,Status,SuccessToast,Title,useSuccessNotice} from './ui'

type FlowNode=Node<{label:string;status:string;note:string},'service'>
function ServiceNode({data,selected}:NodeProps<FlowNode>) {
  const Icon=data.label==='PostgreSQL'||data.label==='Redis'?Database:data.label.includes('endpoint')?Webhook:Server
  return <div className={'service-node'+(selected?' chosen':'')}><Handle type="target" position={Position.Left}/>
    <Icon size={17}/><b>{data.label}</b><Status value={data.status}/><Handle type="source" position={Position.Right}/></div>
}
const nodeTypes={service:ServiceNode}
const node=(id:string,label:string,status:string,note:string,x:number,y:number):FlowNode=>({id,type:'service',data:{label,status,note},position:{x,y}})
const edge=(source:string,target:string):Edge=>({id:source+'-'+target,source,target,type:'smoothstep'})
const descriptions:Record<string,string>={
  FastAPI:'Authenticates publishers and management users, validates requests and persists accepted events.',
  PostgreSQL:'Stores tenant configuration, events, delivery obligations and audit history.',
  'Transactional outbox':'Commits publication obligations alongside events and deliveries.',
  'Outbox relay':'Publishes durable obligations using RabbitMQ publisher confirmations.',
  RabbitMQ:'Routes delivery jobs to persistent queues.',
  'RabbitMQ queues':'Buffers jobs and distributes them across competing consumers.',
  Redis:'Provides a shared publishing limit and process heartbeats.',
  'Delivery workers':'Sends signed HTTPS requests and records delivery outcomes.',
  'Retry scheduler':'Stores the next attempt time in PostgreSQL and republishes when due.',
  'Dead-letter queues':'Retains exhausted or rejected jobs for investigation.',
}
export function Diagram({nodes,edges,label}: {nodes:FlowNode[];edges:Edge[];label:string}) {
  const [selected,setSelected]=useState<string>()
  const [expand,setExpand]=useState(false)
  const info=nodes.find(node=>node.id===selected)
  return <Panel title={label} className={expand?'expanded':''} action={<Button className="icon" aria-label={expand?'Close fullscreen':'Expand topology'} onClick={()=>setExpand(!expand)}>{expand?<Minimize2 size={17}/>:<Maximize2 size={17}/>}</Button>}>
    {nodes.length ? <><div className="topology" style={expand?{height:'calc(100vh - 200px)'}:undefined}>
      <ReactFlow key={label} nodes={nodes.map(item=>({...item,selected:item.id===selected}))} edges={edges} nodeTypes={nodeTypes}
        defaultEdgeOptions={{style:{stroke:'#7463a0',strokeWidth:1.5}}} nodesDraggable={false} nodesConnectable={false}
        colorMode="dark" fitView fitViewOptions={{padding:.22,maxZoom:1.25}} minZoom={.15}
        onNodeClick={(_,item)=>setSelected(item.id)} onPaneClick={()=>setSelected(undefined)}>
        <Background variant={BackgroundVariant.Dots} gap={21} color="#33333e"/><Controls showInteractive={false}/>
      </ReactFlow></div>
      <label className="node-select">Inspect node<select value={info?.id ?? ''} onChange={e=>setSelected(e.target.value)}><option value="">Select a node</option>
        {nodes.map(item=><option key={item.id} value={item.id}>{item.data.label}</option>)}</select></label>
      {info && <div className="node-details"><b>{info.data.label}</b> <Status value={info.data.status}/><p>{info.data.note}</p></div>}</> :
      <Empty text="No subscriptions match the selected event type."/>}
  </Panel>
}

export default function Topology({health=false,routing=false}: {health?:boolean;routing?:boolean}) {
  const scope=useScope()
  if(routing) return scope.env?<Routing key={scope.key.join('/')} env={scope.env.id}/>:
    <><Title name="Event Routing" note="Configure how event types map to endpoints."/><NoScope/></>
  return <InfrastructurePanel health={health}/>
}
function InfrastructurePanel({health}: {health:boolean}) {
  const scope=useScope()
  const api=useApi<Infrastructure>('/infrastructure',[scope.user.id],{refresh:true})
  const [target,setTarget]=useState(false)
  const architecture = [
    ['External applications',0,0],['API gateway',1,0],['FastAPI',2,0],['PostgreSQL',3,0],
    ['Transactional outbox',0,1],['Outbox relay',1,1],['RabbitMQ',2,1],
    ['RabbitMQ queues',3,1],['Delivery workers',4,1],['Customer endpoints',5,1],
    ['Redis',2,2],['Retry scheduler',3,2],['Dead-letter queues',4,2],
  ] as const
  const shown = target ? architecture : architecture.filter(([name]) =>
    name === 'External applications' || (api.data?.components[name] !== undefined &&
      api.data.components[name] !== 'Not configured'))
  const names = new Set<string>(shown.map(([name])=>name))
  const nodes = shown.map(([name,x,y])=>node(name,name,api.data?.components[name] ?? 'Unknown',
    descriptions[name] ?? 'Architecture boundary for EventFlow integrations.',x*225,y*125))
  const ingress = names.has('API gateway') ? [edge('External applications','API gateway'),edge('API gateway','FastAPI')] :
    [edge('External applications','FastAPI')]
  const connections = [...ingress, edge('FastAPI','PostgreSQL'),edge('PostgreSQL','Transactional outbox'),
    edge('Transactional outbox','Outbox relay'),edge('Outbox relay','RabbitMQ'),edge('RabbitMQ','RabbitMQ queues'),
    edge('RabbitMQ queues','Delivery workers'),edge('Delivery workers','Customer endpoints'),
    edge('FastAPI','Redis'),edge('Delivery workers','Retry scheduler'),edge('Retry scheduler','Transactional outbox'),
    edge('RabbitMQ queues','Dead-letter queues')].filter(link=>names.has(link.source) && names.has(link.target))
  return <><Title name={health?'System Health':'Infrastructure Explorer'} note="Inspect service health and how events move through EventFlow."
    action={<Button disabled={api.isFetching} onClick={()=>void api.refetch()}>Refresh health</Button>}/>
    {api.isPending?<Loading/>:api.error?<ErrorState error={api.error}/>:<>
      {!health && <><div className="tabs"><Button className={!target?'selected':''} aria-pressed={!target} onClick={()=>setTarget(false)}>Configured services</Button>
        <Button className={target?'selected':''} aria-pressed={target} onClick={()=>setTarget(true)}>Full topology</Button></div>
        {target && <p className="topology-note">This view includes optional services. Open Configured services to see what this instance uses.</p>}
        <Diagram nodes={nodes} edges={connections} label={target?'Full delivery topology':'Current architecture'}/></>}
      <Panel title="Component status"><div className="service-strip">{Object.entries(api.data.components).map(([name,status])=><div key={name}><b>{name}</b><Status value={status}/></div>)}</div></Panel>
      <Panel title="Platform capabilities"><div className="service-strip">{Object.entries(api.data.capabilities).map(([name,on])=><div key={name}><b>{name.replaceAll('_',' ')}</b><Status value={on?'Enabled':'Not enabled'}/></div>)}</div></Panel>
    </>}
  </>
}
function Routing({env}: {env:string}) {
  const scope=useScope()
  const base='/environments/'+env
  const subs=useApi<RecordRow[]>(base+'/subscriptions',scope.key)
  const endpoints=useApi<RecordRow[]>(base+'/endpoints',scope.key)
  const [filter,setFilter]=useState('')
  const [create,setCreate]=useState(false)
  const [removing,setRemoving]=useState<RecordRow>()
  const client=useQueryClient()
  const feedback=useSuccessNotice()
  const mutation=useMutation({mutationFn:({path,method,body}: {path:string;method:string;body?:object})=>
    request(path,{method,body:body?JSON.stringify(body):undefined}),onSuccess:(_,variables)=>{
      feedback.showNotice(variables.method==='DELETE'?'Subscription removed.':variables.method==='POST'?'Subscription created.':'Subscription updated.')
      setCreate(false);setRemoving(undefined);void client.invalidateQueries({queryKey:['api']})
    }})
  const rows=useMemo(()=>subs.data?.filter(row=>!filter || row.event_type===filter) ?? [],[subs.data,filter])
  const types=[...new Set(subs.data?.map(row=>String(row.event_type)) ?? [])]
  const shown=[...new Set(rows.map(row=>String(row.event_type)))]
  const destinations=[...new Map(rows.map(row=>[String(row.endpoint_id),row])).values()]
  const nodes=[
    ...shown.map((type,i)=>node('type-'+type,type,'Event type','Exact subscription match for '+type,0,i*103)),
    ...destinations.map((row,i)=>node(String(row.endpoint_id),String(row.endpoint_name),String(row.endpoint_status),
      String(endpoints.data?.find(item=>item.id===row.endpoint_id)?.url ?? ''),300,i*103)),
  ]
  const edges=rows.map(row=>({...edge('type-'+row.event_type,String(row.endpoint_id)),style:row.is_active?undefined:{stroke:'#555',strokeDasharray:'5 5'}}))
  function add(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    const body=new FormData(event.currentTarget)
    mutation.mutate({path:'/endpoints/'+body.get('endpoint')+'/subscriptions',method:'POST',body:{event_type:body.get('event_type')}})
  }
  return <><Title name="Event Routing" note="Inspect configured routes and exact event-type subscriptions."
    action={scope.writer && <Button className="primary" disabled={!endpoints.data?.length} onClick={()=>{mutation.reset();setCreate(true)}}><Plus size={16}/> New subscription</Button>}/>
    <SuccessToast notice={feedback.notice} onDismiss={feedback.dismissNotice}/>
    {mutation.error&&!create&&!removing&&<ActionError error={mutation.error}/>}
    {subs.isPending||endpoints.isPending?<Loading/>:subs.error||endpoints.error?<ErrorState error={subs.error||endpoints.error}/>:<>
      <div className="filters"><label><GitFork size={14}/> Event type<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="">All event types</option>
        {types.map(type=><option key={type}>{type}</option>)}</select></label></div>
      <Diagram nodes={nodes} edges={edges} label="Configured routes"/>
      <Panel title="Subscriptions"><DataTable rows={rows} fields={columns(['event_type','Event type'],['endpoint_name','Endpoint'],
        ['is_active','Status',row=><Status value={row.is_active?'ACTIVE':'INACTIVE'}/>],['actions','Actions',row=>scope.writer &&
          <div className="actions"><Button disabled={mutation.isPending} onClick={()=>mutation.mutate({path:'/subscriptions/'+row.id,method:'PATCH',body:{is_active:!row.is_active}})}>{row.is_active?'Deactivate':'Activate'}</Button>
            <Button className="danger" onClick={()=>{mutation.reset();setRemoving(row)}}>Remove</Button></div>])}/></Panel>
    </>}
    {create && <Modal title="New subscription" onClose={()=>setCreate(false)}><form className="form" onSubmit={add}>
      <label>Endpoint<select name="endpoint" required>{endpoints.data?.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
      <label>Event type<input name="event_type" placeholder="order.created" required maxLength={120} pattern={'[A-Za-z0-9][A-Za-z0-9_.\\-]*'}/></label>
      {mutation.error&&<ActionError error={mutation.error}/>}<Button className="primary" disabled={mutation.isPending}>Create subscription</Button>
    </form></Modal>}
    {removing && <Modal title="Remove subscription" onClose={()=>setRemoving(undefined)}><p>Future events will stop matching this subscription.</p>
      {mutation.error&&<ActionError error={mutation.error}/>}<Button className="danger" disabled={mutation.isPending}
        onClick={()=>mutation.mutate({path:'/subscriptions/'+removing.id,method:'DELETE'})}>Confirm removal</Button></Modal>}
  </>
}
