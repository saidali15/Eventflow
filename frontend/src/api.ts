import {useQuery} from '@tanstack/react-query'
import {z} from 'zod'

export const API = (import.meta.env.VITE_API_BASE || '/api/v1').replace(/\/$/, '')
export const DEMO = import.meta.env.VITE_DEMO_ENABLED !== 'false'
export const eventTypePattern = /^[A-Za-z0-9][A-Za-z0-9_.-]*$/
export const eventPayload = z.record(z.string(),z.unknown())

export class ApiError extends Error {
  constructor(public status: number, message: string, public requestId?: string) { super(message) }
}

export async function request<T>(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers)
  if (options.body) headers.set('Content-Type', 'application/json')
  const response = await fetch(API + path, {credentials: 'same-origin', ...options, headers})
  const data = response.status === 204 ? undefined : await response.json().catch(() => undefined)
  if (!response.ok) {
    if (response.status === 401 && !headers.has('Authorization') && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event('eventflow-session-expired'))
    }
    throw new ApiError(response.status, data?.error?.message ?? 'The API request failed.', data?.error?.request_id)
  }
  return {data: data as T, status: response.status, headers: response.headers}
}

export const operationalRefreshMs = 10000

export function useApi<T>(path: string | undefined, scope: readonly string[] = [],
  {refresh=false, rollingMinutes}: {refresh?:boolean; rollingMinutes?:number} = {}) {
  return useQuery({
    queryKey: ['api', ...scope, path, ...(rollingMinutes === undefined ? [] : [rollingMinutes])], enabled: !!path,
    refetchInterval: refresh ? operationalRefreshMs : false,
    queryFn: async ({signal}) => {
      if (!path) throw new Error('No API path is selected.')
      if (rollingMinutes === undefined) return (await request<T>(path, {signal})).data
      const end = Date.now()
      const dates = new URLSearchParams({
        start: new Date(end-rollingMinutes*60000).toISOString(),
        end: new Date(end).toISOString(),
      })
      return (await request<T>(path+'?'+dates,{signal})).data
    },
  })
}

export type RecordRow = {
  id: string; created_at: string; name?: string; slug?: string; status?: string; description?: string
  [field: string]: unknown
}
export type User = {id: string; email: string; full_name: string}
export type Workspace = RecordRow & {name: string; slug: string; role?: 'OWNER' | 'ADMIN' | 'MEMBER' | 'VIEWER'}
export type Page = {items: RecordRow[]; limit: number; offset: number; has_more: boolean}
export type Count = {name: string; value: number}
export type Point = [string, number]
export type RouteCount = {source: string; event_type: string; endpoint: string; endpoint_id: string; status: string; value: number}
export type Analytics = {
  start: string; end: string; interval: string; total_events: number; total_deliveries: number;
  pending_deliveries: number; active_endpoints: number; failed_deliveries: number;
  events: Point[]; deliveries: Point[]; delivery_statuses: Count[]; event_types: Count[]; sources: Count[];
  heatmap: [string, number, number][]; routing: RouteCount[]; recent: RecordRow[];
  recent_endpoints?: RecordRow[]; recent_deliveries?: RecordRow[]; previous_events?: number; previous_deliveries?: number;
}
export type Infrastructure = {components: Record<string, string>; capabilities: Record<string, boolean>}
export const stamp = (value: unknown) => typeof value === 'string' ? new Date(value).toLocaleString() : '—'
export const number = (value: number) => Intl.NumberFormat().format(value)
export const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.'
export const apiDocs = () => API.replace(/\/api\/v1$/, '') + '/docs'
export const publisherUrl = () => new URL(API + '/events', window.location.origin).href


