// @vitest-environment jsdom
import {act,cleanup,fireEvent,render,renderHook,screen,waitFor} from '@testing-library/react'
import {afterEach,describe,expect,it,vi} from 'vitest'
import {eventPayload,request,ApiError,useApi} from './api'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import type {ReactNode} from 'react'
import {CopyButton,Empty,Json,Status,SuccessToast} from './ui'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
describe('console primitives',()=>{
  it('describes unavailable and pending outcomes in text',()=>{
    render(<><Status value="Not configured"/><Status value="PENDING"/><Empty text="No attempts recorded."/></>)
    expect(screen.getByText('Not configured')).toBeTruthy()
    expect(screen.getByText('PENDING')).toBeTruthy()
    expect(screen.getByText('No attempts recorded.')).toBeTruthy()
  })
  it('preserves nested JSON and copies the complete value',async()=>{
    const copy=vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator',{clipboard:{writeText:copy}})
    render(<Json value={{order:{amount:7}}}/>)
    fireEvent.click(screen.getByRole('button',{name:'Copy'}))
    expect(copy).toHaveBeenCalledWith(JSON.stringify({order:{amount:7}},null,2))
    expect(await screen.findByText('Copied')).toBeTruthy()
  })
  it('validates object payloads',()=>{
    expect(eventPayload.safeParse([]).success).toBe(false)
    expect(eventPayload.safeParse({amount:3}).success).toBe(true)
  })
  it('normalizes API errors',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({error:{message:'Forbidden',request_id:'r1'}}),{status:403})))
    await expect(request('/test')).rejects.toMatchObject({status:403,message:'Forbidden',requestId:'r1'})
    await expect(request('/test')).rejects.toBeInstanceOf(ApiError)
  })
  it('surfaces clipboard rejection',async()=>{
    vi.stubGlobal('navigator',{clipboard:{writeText:vi.fn().mockRejectedValue(new Error('Denied'))}})
    render(<CopyButton value="example"/>)
    fireEvent.click(screen.getByRole('button',{name:'Copy'}))
    expect(await screen.findByText('Copy failed')).toBeTruthy()
  })
})

describe('success toast',()=>{
  it('restarts the dismissal timer for a new operation',()=>{
    vi.useFakeTimers()
    try {
      const dismiss = vi.fn()
      const {rerender,unmount} = render(<SuccessToast notice={{id:1,message:'Changes saved.'}} onDismiss={dismiss}/>)
      expect(screen.getByRole('status').textContent).toBe('Changes saved.')
      vi.advanceTimersByTime(2000)
      rerender(<SuccessToast notice={{id:2,message:'API key revoked.'}} onDismiss={dismiss}/>)
      vi.advanceTimersByTime(2599)
      expect(dismiss).not.toHaveBeenCalled()
      vi.advanceTimersByTime(1)
      expect(dismiss).toHaveBeenCalledOnce()
      unmount()
    } finally {
      vi.useRealTimers()
    }
  })
  it('can be dismissed manually',()=>{
    const dismiss = vi.fn()
    render(<SuccessToast notice={{id:1,message:'API key revoked.'}} onDismiss={dismiss}/>)
    fireEvent.click(screen.getByRole('button',{name:'Dismiss notification'}))
    expect(dismiss).toHaveBeenCalledOnce()
  })
})

it('restores the Copy label after feedback',async()=>{
  vi.useFakeTimers()
  try {
    vi.stubGlobal('navigator',{clipboard:{writeText:vi.fn().mockResolvedValue(undefined)}})
    render(<CopyButton value="example"/>)
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Copy'}))})
    expect(screen.getByRole('button',{name:'Copied'})).toBeTruthy()
    act(()=>{vi.advanceTimersByTime(2600)})
    expect(screen.getByRole('button',{name:'Copy'})).toBeTruthy()
  } finally {
    vi.useRealTimers()
  }
})



it('advances the rolling analytics window on refresh without changing query identity',async()=>{
  const fetchSpy=vi.fn().mockImplementation(async()=>new Response('{}'))
  vi.stubGlobal('fetch',fetchSpy)
  const now=vi.spyOn(Date,'now')
  const first=Date.parse('2026-11-29T12:00:00Z')
  now.mockReturnValue(first)
  const cache=new QueryClient({defaultOptions:{queries:{retry:false}}})
  const path='/environments/example/analytics'
  const {result,unmount}=renderHook(()=>useApi(path,['environment'],{rollingMinutes:15}),{
    wrapper:({children}:{children:ReactNode})=><QueryClientProvider client={cache}>{children}</QueryClientProvider>,
  })
  try {
    await waitFor(()=>expect(result.current.isSuccess).toBe(true))
    now.mockReturnValue(first+10000)
    await act(async()=>{await result.current.refetch()})
    const urls=fetchSpy.mock.calls.map(([url])=>new URL(url,'http://localhost').searchParams)
    expect(urls.map(u=>u.get('end'))).toEqual(['2026-11-29T12:00:00.000Z','2026-11-29T12:00:10.000Z'])
    expect(urls[1].get('start')).toBe('2026-11-29T11:45:10.000Z')
    expect(cache.getQueryCache().getAll()).toHaveLength(1)
  } finally {
    unmount()
    cache.clear()
    now.mockRestore()
  }
})
