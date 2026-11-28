import {StrictMode, Suspense, lazy, useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {BrowserRouter, Navigate, Route, Routes, useNavigate} from 'react-router-dom'
import {QueryClient, QueryClientProvider, useQueryClient} from '@tanstack/react-query'
import '@fontsource-variable/geist'
import {ApiError, DEMO} from './api'
import {Auth, Shell} from './shell'
import {Loading} from './ui'
import './style.css'

const Overview = lazy(() => import('./overview'))
const Workspace = lazy(() => import('./workspace'))
const Explorer = lazy(() => import('./explorer'))
const Studio = lazy(() => import('./studio'))
const Topology = lazy(() => import('./topology'))
const Guide = lazy(() => import('./guide'))
const Demo = lazy(() => import('./demo'))
const client = new QueryClient({defaultOptions:{queries:{staleTime:15000,
  retry:(count, error) => count < 1 && (!(error instanceof ApiError) || error.status >= 500)}}})

function App() {
  const navigate = useNavigate()
  const cache = useQueryClient()
  useEffect(() => {
    const expired = () => { cache.clear(); navigate('/login', {replace:true}) }
    window.addEventListener('eventflow-session-expired', expired)
    return () => window.removeEventListener('eventflow-session-expired', expired)
  }, [cache, navigate])
  return <Suspense fallback={<Loading/>}><Routes>
    <Route path="/login" element={<Auth key="login"/>}/><Route path="/register" element={<Auth key="register" registration/>}/>
    {DEMO && <Route path="/demo/*" element={<Demo/>}/>}
    <Route element={<Shell/>}>
      <Route index element={<Overview/>}/><Route path="analytics" element={<Overview analytics/>}/>
      <Route path="studio" element={<Studio/>}/>
      <Route path="infrastructure" element={<Topology/>}/><Route path="health" element={<Topology health/>}/>
      <Route path="routing" element={<Topology routing/>}/>
      {['events','deliveries','audit'].map(kind => <Route key={kind} path={kind} element={<Explorer kind={kind}/>}/>)}
      {['events','deliveries','endpoints'].map(kind => <Route key={kind} path={kind+'/:id'} element={<Explorer kind={kind}/>}/>)}
      {['organizations','projects','environments','keys','endpoints','members','account'].map(kind =>
        <Route key={kind} path={kind} element={<Workspace key={kind} kind={kind}/>}/>)}
      {['reference','guide','traces'].map(kind => <Route key={kind} path={kind} element={<Guide kind={kind}/>}/>)}
    </Route><Route path="*" element={<Navigate to="/" replace/>}/>
  </Routes></Suspense>
}

createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}>
  <BrowserRouter><App/></BrowserRouter></QueryClientProvider></StrictMode>)


