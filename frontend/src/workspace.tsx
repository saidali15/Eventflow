import {useState, type FormEvent} from 'react'
import {Link, useSearchParams} from 'react-router-dom'
import {useMutation, useQueryClient} from '@tanstack/react-query'
import {ArrowUpRight, Plus} from 'lucide-react'
import {publisherUrl, request, stamp, useApi, type RecordRow} from './api'
import {NoScope, useScope} from './shell'
import {columns, DataTable} from './table'
import {Button, CopyButton, ActionError, ErrorState, Loading, Modal, Panel, SuccessToast, Title, useSuccessNotice} from './ui'

const configs: Record<string,{title:string; noun:string; note:string; base:string}> = {
  organizations:{title:'Organization',noun:'organization',note:'Manage organizations and their workspace settings.',base:'/organizations'},
  projects:{title:'Projects',noun:'project',note:'Group environments by application or service.',base:'/projects'},
  environments:{title:'Environments',noun:'environment',note:'Isolate credentials, routing and event history.',base:'/environments'},
  keys:{title:'API Keys',noun:'API key',note:'Manage environment-scoped publishing credentials.',base:'/api-keys'},
  endpoints:{title:'Endpoints',noun:'endpoint',note:'Manage webhook destinations and their configuration.',base:'/endpoints'},
  members:{title:'Team Members',noun:'member',note:'Grant workspace access to existing EventFlow accounts.',base:'/members'},
}

export default function Workspace({kind}: {kind:string}) {
  const scope = useScope()
  const client = useQueryClient()
  const [params,setParams] = useSearchParams()
  const [editing,setEditing] = useState<RecordRow>()
  const [confirm,setConfirm] = useState<RecordRow>()
  const [secret,setSecret] = useState<{value:string; scope:string}>()
  const {notice,showNotice,dismissNotice} = useSuccessNotice()
  const config = configs[kind]
  const path = !config ? undefined :
    kind==='organizations' ? config.base :
      kind==='projects' ? scope.org && '/organizations/'+scope.org.id+config.base :
        kind==='members' ? scope.org && '/organizations/'+scope.org.id+config.base :
          kind==='environments' ? scope.project && '/projects/'+scope.project.id+config.base :
            scope.env && '/environments/'+scope.env.id+config.base
  const data = useApi<RecordRow[]>(path,scope.key)
  const scopeId = scope.key.join('/')
  const create = params.get('create') === '1'
  const allowed = kind==='organizations' || (kind==='endpoints' ? scope.writer : scope.admin)
  const close = () => {setParams({});setEditing(undefined);setConfirm(undefined);mutation.reset()}
  const mutation = useMutation({
    mutationFn: async ({url,method,body}: {url:string;method:string;body?:object}) =>
      (await request<RecordRow>(url,{method,body:body ? JSON.stringify(body) : undefined})).data,
    onSuccess:(result,{method})=>{
      close()
      if (typeof result?.secret !== 'string') {
        const message = method==='DELETE' ? (kind==='keys'?'API key revoked.':'Member removed.') : 'Changes saved.'
        showNotice(message)
      }
      if (typeof result?.secret==='string') setSecret({value:result.secret,scope:scopeId})
      void client.invalidateQueries({queryKey:['api']})
    }
  })
  const protectedRole = (row: RecordRow) => kind==='members' && scope.org?.role!=='OWNER' && ['OWNER','ADMIN'].includes(String(row.role))
  const editPath = (row: RecordRow) => (kind==='members' ? path : config.base)+'/'+row.id

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!path) return
    const form = new FormData(event.currentTarget)
    const body: Record<string, unknown> = Object.fromEntries(form)
    if (kind==='keys') {
      if (body.expires_at) body.expires_at = new Date(String(body.expires_at)).toISOString()
      else delete body.expires_at
    }
    if (kind==='endpoints') body.timeout_seconds = Number(body.timeout_seconds)
    mutation.mutate({url:editing ? editPath(editing) : path,method:editing?'PATCH':'POST',body})
  }

  if (kind==='account') return <><Title name="Account Settings" note="Your EventFlow identity and session."/>
    <Panel title="Profile"><dl className="details"><dt>Name</dt><dd>{scope.user.full_name}</dd><dt>Email</dt><dd>{scope.user.email}</dd>
      <dt>User ID</dt><dd className="mono">{scope.user.id}</dd></dl></Panel></>
  const actions = <Button className="primary" onClick={()=>{dismissNotice();mutation.reset();setParams({create:'1'})}}><Plus size={16}/> New {config.noun}</Button>
  const fields = kind==='keys' ? columns(['name','Name'],['key_prefix','Prefix'],['status','Status'],
    ['expires_at','Expiration',r=>stamp(r.expires_at)],['last_used_at','Last used',r=>stamp(r.last_used_at)]) :
    kind==='members' ? columns(['full_name','Name'],['email','Email'],['role','Role']) :
      kind==='endpoints' ? columns(['name','Name',r=><Link className="table-link" to={'/endpoints/'+r.id}>{r.name}<ArrowUpRight size={13}/></Link>],
        ['url','URL'],['status','Status'],['timeout_seconds','Timeout (s)'],['subscription_count','Subscriptions']) :
        columns(['name','Name'],['slug','Slug'],['status','Status'],...(kind==='organizations' ? [['role','Your role'] as [string,string]] : []))
  fields.push(...columns(['created_at','Created',r=>stamp(r.created_at)],['actions','Actions',r=><div className="actions">
    {(kind==='organizations' ? r.role==='OWNER'||r.role==='ADMIN' : allowed) && !protectedRole(r) && kind!=='keys' &&
      <Button onClick={()=>{mutation.reset();setEditing(r)}}>Edit</Button>}
    {allowed && !protectedRole(r) && ((kind==='keys' && r.status==='ACTIVE') || kind==='members') &&
      <Button className="danger" onClick={()=>{mutation.reset();setConfirm(r)}}>{kind==='keys'?'Revoke':'Remove'}</Button>}
  </div>]))
  const edit = !!editing
  const roles = scope.org?.role==='OWNER' ? ['VIEWER','MEMBER','ADMIN','OWNER'] : ['VIEWER','MEMBER']
  return <><Title name={config.title} note={config.note} action={allowed && path ? actions : undefined}/>
    <SuccessToast notice={notice} onDismiss={dismissNotice}/>
    {!path ? <NoScope/> : data.isPending ? <Loading/> : data.error ? <ErrorState error={data.error}/> :
      <Panel title={config.title}><DataTable rows={data.data} fields={fields}/></Panel>}
    {(create || edit) && path && (allowed || (kind==='organizations' && edit)) && <Modal title={(edit?'Edit ':'New ')+config.noun} onClose={close}>
      <form className="form" onSubmit={save}>
        {kind==='members' ? <>{!edit && <label>Registered email<input type="email" name="email" required/></label>}
          <label>Role<select name="role" defaultValue={String(editing?.role ?? 'MEMBER')}>{roles.map(role=><option key={role}>{role}</option>)}</select></label></> :
          <><label>Name<input name="name" required maxLength={120} defaultValue={editing?.name}/></label>
          {['organizations','projects','environments'].includes(kind) && <label>Slug<input name="slug" required maxLength={80}
            pattern="[a-z0-9]+(-[a-z0-9]+)*" placeholder="my-workspace" defaultValue={editing?.slug}/></label>}
          {kind==='endpoints' && <><label>Webhook URL<input type="url" name="url" required placeholder="https://example.com/webhooks" defaultValue={String(editing?.url ?? '')}/></label>
            <label>Timeout (seconds)<input type="number" name="timeout_seconds" min="1" max="60" required defaultValue={Number(editing?.timeout_seconds ?? 10)}/></label></>}
          {['endpoints','projects'].includes(kind) && <label>Description<textarea name="description" maxLength={2000} defaultValue={editing?.description}/></label>}
          {edit && <label>Status<select name="status" defaultValue={editing.status}><option>ACTIVE</option><option>INACTIVE</option></select></label>}
          {kind==='keys' && <label>Expiration (optional, local time)<input type="datetime-local" name="expires_at"/></label>}</>}
        {mutation.error && <ActionError error={mutation.error}/>}<Button className="primary" type="submit" disabled={mutation.isPending}>{edit?'Save changes':'Create '+config.noun}</Button>
      </form>
    </Modal>}
    {secret?.scope===scopeId && <Modal title="Copy your API key" onClose={()=>{setSecret(undefined);mutation.reset()}}>
      <p>This is the only time the full secret is available. Copy it to your secret manager.</p>
      <pre className="wrap mono">{secret.value}</pre><CopyButton value={secret.value}/>
      <h3>cURL</h3><pre className="wrap">{'curl -X POST '+publisherUrl()+' -H "Authorization: Bearer $EVENTFLOW_KEY" -H "Content-Type: application/json" -d \'{"event_type":"order.created","source":"example","payload":{}}\''}</pre>
      <h3>Python</h3><pre className="wrap">{'httpx.post(url, headers={"Authorization": "Bearer " + os.environ["EVENTFLOW_KEY"]}, json=event)'}</pre>
    </Modal>}
    {confirm && <Modal title={kind==='keys'?'Revoke API key':'Remove member'} onClose={close}>
      <p>{kind==='keys'?'This credential will stop accepting events immediately.':'The member will lose access to this organization.'}</p>
      {mutation.error && <ActionError error={mutation.error}/>}
      <Button className="danger" disabled={mutation.isPending} onClick={()=>mutation.mutate({method:'DELETE',url:editPath(confirm)})}>Confirm {kind==='keys'?'revocation':'removal'}</Button>
    </Modal>}
  </>
}
