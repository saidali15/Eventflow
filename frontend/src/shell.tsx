import {useEffect, useState} from 'react'
import {Link, NavLink, Navigate, Outlet, useLocation, useNavigate, useOutletContext} from 'react-router-dom'
import {useMutation, useQueryClient} from '@tanstack/react-query'
import {useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Activity, ArrowRight, AudioLines, BookOpen, Boxes, Braces, ChevronRight, CircleHelp, Command, Database, Eye, EyeOff, Fingerprint, Folder, Gauge, GitFork, History, KeyRound, Layers3, LogOut, PanelLeft, Plus, Radio, Server, TerminalSquare, Users, Webhook} from 'lucide-react'
import {ApiError, DEMO, request, useApi, type Infrastructure, type User, type Workspace} from './api'
import {Brand, Button, Empty, ActionError, ErrorState, Loading, Modal} from './ui'

export const navigation = [
  {group:'Platform', items:[
    ['Command Center','/',Gauge],['Event Stream','/events',Radio],['Deliveries','/deliveries',Layers3],
    ['Endpoints','/endpoints',Webhook],['Event Routing','/routing',GitFork],['Developer Studio','/studio',TerminalSquare],
  ]},
  {group:'Observability',items:[['Analytics','/analytics',AudioLines],['Infrastructure Explorer','/infrastructure',Boxes],
    ['System Health','/health',Activity],['Traces','/traces',Fingerprint]]},
  {group:'Developers',items:[['API Keys','/keys',KeyRound],['API Reference','/reference',Braces],['Integration Guide','/guide',BookOpen]]},
  {group:'Settings',items:[['Organization','/organizations',Server],['Projects','/projects',Folder],['Environments','/environments',Database],
    ['Team Members','/members',Users],['Audit Logs','/audit',History],['Account Settings','/account',CircleHelp]]},
] as const

const authSchema = z.object({email:z.string().email(),password:z.string().min(1).max(128),full_name:z.string()})
type AuthFields = z.infer<typeof authSchema>

export function Auth({registration = false}: {registration?: boolean}) {
  const form = useForm<AuthFields>({resolver:zodResolver(authSchema),defaultValues:{full_name:'',email:'',password:''}})
  const [showPassword,setShowPassword] = useState(false)
  const navigate = useNavigate()
  const client = useQueryClient()
  const auth = useMutation({mutationFn: async (values: AuthFields) => {
    const {email,password,full_name} = values
    return request<User>(registration ? '/auth/register' : '/auth/login', {
      method:'POST',body:JSON.stringify(registration ? {email,password,full_name} : {email,password}),
    })
  },onSuccess:({data})=>{client.clear();client.setQueryData(['api','/auth/me'],data);navigate('/',{replace:true})}})
  return <main className="auth-layout">
    <section className="auth-form" aria-labelledby="auth-heading">
      <header className="auth-masthead"><Link to="/login" aria-label="EventFlow sign in"><Brand/></Link>
        {DEMO && <Link className="auth-demo" to="/demo">View demo <ArrowRight size={15}/></Link>}
      </header>
      <div className="auth-content">
        <div className="auth-intro">
          <h1 id="auth-heading">{registration ? 'Create your account' : 'Sign in to EventFlow'}</h1>
          <p>{registration ? 'Set up your account to start publishing events.' : 'Access your event streams, routing, and delivery history.'}</p>
        </div>
        <form className="form" onSubmit={form.handleSubmit(values => auth.mutate(values))} aria-busy={auth.isPending}>
          {registration && <label>Full name<input required maxLength={120} autoComplete="name" {...form.register('full_name')}/></label>}
          <label>Email<input type="email" required autoComplete="email" placeholder="you@example.com" {...form.register('email')}/></label>
          <div className="auth-field"><label htmlFor="auth-password">Password</label>
            <div className="auth-password"><input id="auth-password" type={showPassword?'text':'password'} required
              minLength={registration ? 12 : 1} maxLength={128} autoComplete={registration ? 'new-password' : 'current-password'}
              aria-describedby={registration ? 'password-hint' : undefined} {...form.register('password')}/>
              <Button type="button" className="auth-reveal" aria-label={showPassword?'Hide password':'Show password'}
                onClick={()=>setShowPassword(value=>!value)}>{showPassword?<EyeOff size={18}/>:<Eye size={18}/>}</Button>
            </div>
            {registration && <small id="password-hint">Use at least 12 characters.</small>}
          </div>
          {Object.values(form.formState.errors).map((error,index) => <ErrorState key={index} error={new Error(error.message)}/>)}
          {auth.error && <ActionError error={auth.error}/>}
          <Button type="submit" className="primary auth-submit" disabled={auth.isPending}>
            {auth.isPending ? (registration?'Creating account…':'Signing in…') : (registration?'Create account':'Sign in')}
            <ArrowRight size={17}/>
          </Button>
        </form>
        <p className="auth-switch">{registration ? 'Already have an account?' : 'New to EventFlow?'}{' '}
          <Link to={registration ? '/login' : '/register'}>{registration ? 'Sign in' : 'Create an account'}</Link>
        </p>
      </div>
    </section>
    <aside className="auth-visual" aria-hidden="true">
      <div className="auth-caption">
        <span className="auth-caption-rule"/>
        <h2>Reliable events.<br/>Intelligent delivery.</h2>
      </div>
    </aside>
  </main>
}

export type Scope = {
  user: User; org?: Workspace; project?: Workspace; env?: Workspace;
  orgs: Workspace[]; projects: Workspace[]; environments: Workspace[];
  writer: boolean; admin: boolean; key: string[]; scopeError?: Error
}
export function useScope() {return useOutletContext<Scope>()}

export function Shell() {
  const user = useApi<User>('/auth/me')
  const location = useLocation()
  const navigate = useNavigate()
  const client = useQueryClient()
  const [selection,setSelection] = useState({org:'',project:'',env:''})
  const [collapsed,setCollapsed] = useState(false)
  const [menu,setMenu] = useState(false)
  const [palette,setPalette] = useState(false)
  const [search,setSearch] = useState('')
  const orgQuery = useApi<Workspace[]>(user.data ? '/organizations' : undefined, [user.data?.id ?? ''])
  const orgs = orgQuery.data ?? []
  const org = orgs.find(row=>row.id===selection.org) ?? orgs[0]
  const projectQuery = useApi<Workspace[]>(org ? '/organizations/'+org.id+'/projects' : undefined, [user.data?.id ?? '',org?.id ?? ''])
  const projects = projectQuery.data ?? []
  const project = projects.find(row=>row.id===selection.project) ?? projects[0]
  const envQuery = useApi<Workspace[]>(project ? '/projects/'+project.id+'/environments' : undefined, [user.data?.id ?? '',org?.id ?? '',project?.id ?? ''])
  const environments = envQuery.data ?? []
  const env = environments.find(row=>row.id===selection.env) ?? environments[0]
  const admin = org?.role === 'ADMIN' || org?.role === 'OWNER'
  const writer = admin || org?.role === 'MEMBER'
  const health = useApi<Infrastructure>(user.data ? '/infrastructure' : undefined, [user.data?.id ?? ''],{refresh:true})
  const logout = useMutation({mutationFn:()=>request('/auth/logout',{method:'POST'}),
    onSuccess:()=>{client.clear();navigate('/login',{replace:true})}})
  useEffect(()=>{
    const shortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase()==='k') {
        event.preventDefault();setSearch('');setPalette(value=>!value)
      }
    }
    window.addEventListener('keydown',shortcut)
    return ()=>window.removeEventListener('keydown',shortcut)
  },[])
  if (user.isPending) return <Loading/>
  if (user.error instanceof ApiError && user.error.status === 401) return <Navigate to="/login" replace/>
  if (user.error || !user.data) return <ErrorState error={user.error}/>
  const scope: Scope = {user:user.data,org,project,env,orgs,projects,environments,admin,writer,
    key:[user.data.id,org?.id ?? '',project?.id ?? '',env?.id ?? ''],
    scopeError:orgQuery.error ?? projectQuery.error ?? envQuery.error ?? undefined}
  const current = navigation.flatMap(group=>[...group.items]).find(([,path])=>path==='/' ? location.pathname==='/' : location.pathname.startsWith(path))?.[0] ?? 'Workspace'
  const groups = navigation.map(group=>({...group,items:group.items.filter(([,path])=>
    (path!=='/audit' || admin) && (path!=='/traces' || health.data?.capabilities.distributed_tracing))}))
  const selectEnv = (id: string) => {setSelection({...selection,env:id}); if (location.pathname.split('/').length>2) navigate('/')}
  return <div className={'shell'+(collapsed?' collapsed':'')+(menu?' mobile-open':'')}>
    {menu && <button type="button" className="navigation-backdrop" tabIndex={-1} aria-label="Close navigation" onClick={()=>setMenu(false)}/>}
    <aside className="sidebar" id="workspace-navigation" onKeyDown={event=>{if(event.key==='Escape')setMenu(false)}}><header><Link to="/" onClick={()=>setMenu(false)}><Brand/></Link><Button className="icon desktop-toggle" aria-label={collapsed?'Expand sidebar':'Collapse sidebar'} onClick={()=>setCollapsed(!collapsed)}><PanelLeft size={17}/></Button></header>
      <nav>{groups.map(group=><section key={group.group}><h2>{group.group}</h2>{group.items.map(([label,path,Icon])=>
        <NavLink key={path} to={path} end={path==='/'} title={label} onClick={()=>setMenu(false)}><Icon size={17}/><span>{label}</span></NavLink>
      )}</section>)}</nav>
      <footer>{DEMO && <NavLink to="/demo" title="Demo workspace"><Plus size={16}/><span>Demo workspace</span></NavLink>}
        <button className="profile" onClick={()=>{setMenu(false);navigate('/account')}} title="Account settings"><span className="avatar">{user.data.full_name.slice(0,2).toUpperCase()}</span><span><b>{user.data.full_name}</b><small>{user.data.email}</small></span></button>
      </footer>
    </aside>
    <div className="shell-main"><header className="topbar">
      <Button className="icon mobile-toggle" aria-label="Toggle navigation" aria-controls="workspace-navigation" aria-expanded={menu} onClick={()=>setMenu(!menu)}><PanelLeft size={18}/></Button>
      <div className="context">
        <select aria-label="Organization" value={org?.id ?? ''} onChange={e=>{setSelection({org:e.target.value,project:'',env:''}); if(location.pathname.split('/').length>2) navigate('/')}}>
          {!orgs.length && <option value="">Organization</option>}{orgs.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select><ChevronRight size={13}/>
        <select aria-label="Project" value={project?.id ?? ''} onChange={e=>{setSelection({...selection,project:e.target.value,env:''}); if(location.pathname.split('/').length>2) navigate('/')}}>
          {!projects.length && <option value="">Project</option>}{projects.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select><ChevronRight size={13}/>
        <select className={'environment '+(env?.slug ?? '')} aria-label="Environment" value={env?.id ?? ''} onChange={e=>selectEnv(e.target.value)}>
          {!environments.length && <option value="">Environment</option>}{environments.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select>
      </div>
      <div className="top-actions"><Link className="health-link" to="/health"><i className={health.data?.components.PostgreSQL==='Operational'?'up':''}/><span>{health.data?.components.PostgreSQL==='Operational'?'API & database operational':'System health'}</span></Link>
        <Button aria-label="Command palette" onClick={()=>{setSearch('');setPalette(true)}}><Command size={15}/><span className="shortcut">K</span></Button>
        <Button className="icon" aria-label="Sign out" disabled={logout.isPending} onClick={()=>logout.mutate()}><LogOut size={17}/></Button>
      </div>
    </header><main className="content"><div className="breadcrumb">Workspace <ChevronRight size={13}/> {current}</div>
      {scope.scopeError && <ErrorState error={scope.scopeError}/>}
      {logout.error && <ActionError error={logout.error}/>}
      <Outlet key={scope.key.join('/')} context={scope}/>
    </main></div>
    {palette && <Modal title="Command palette" onClose={()=>setPalette(false)}>
      <input autoFocus aria-label="Search commands" placeholder="Find a page or switch environment…" value={search} onChange={e=>setSearch(e.target.value)}/>
      <div className="command-list">{[
        ...groups.flatMap(group=>group.items.map(([label,path])=>({label,run:()=>navigate(path)}))),
        ...(writer && env ? [{label:'Create endpoint',run:()=>navigate('/endpoints?create=1')}] : []),
        ...(admin && env ? [{label:'Create API key',run:()=>navigate('/keys?create=1')}] : []),
        ...environments.map(row=>({label:'Switch to '+row.name,run:()=>selectEnv(row.id)})),
      ].filter(command=>command.label.toLowerCase().includes(search.toLowerCase())).map(command=>
        <Button key={command.label} onClick={()=>{command.run();setPalette(false)}}>{command.label}<ArrowRight size={14}/></Button>)}</div>
    </Modal>}
  </div>
}
export function NoScope() {
  const {org,project} = useScope()
  const [path,label] = !org ? ['/organizations','Create an organization'] : !project ? ['/projects','Set up a project'] : ['/environments','Set up an environment']
  return <Empty text="Select an environment to open this workspace."><Button asChild className="primary"><Link to={path}>{label}<ArrowRight size={16}/></Link></Button></Empty>
}

