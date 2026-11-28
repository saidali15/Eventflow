import {useCallback, useEffect, useId, useRef, type ComponentProps, type ReactNode} from 'react'
import {Slot} from '@radix-ui/react-slot'
import {clsx} from 'clsx'
import {twMerge} from 'tailwind-merge'
import {AlertCircle, Check, Copy, Inbox, LoaderCircle, X} from 'lucide-react'
import {useState} from 'react'
import {AnimatePresence, motion, useReducedMotion} from 'motion/react'
import {message} from './api'

export function Button({asChild, className, ...props}: ComponentProps<'button'> & {asChild?: boolean}) {
  const Tag = asChild ? Slot : 'button'
  return <Tag className={twMerge(clsx('button', className))} {...props}/>
}
export function Brand() {
  return <span className="brand"><img src="/eventflow.svg" alt="" width="34" height="34"/> <strong>EventFlow</strong></span>
}
export function Title({name, note, action}: {name: string; note: string; action?: ReactNode}) {
  const reduceMotion = useReducedMotion()
  return <motion.header className="page-title" initial={reduceMotion ? false : {opacity: 0.75, y: 3}}
    animate={{opacity: 1, y: 0}} transition={{duration: 0.15}}>
    <div><h1>{name}</h1><p>{note}</p></div><div className="actions">{action}</div>
  </motion.header>
}
export function Panel({title, note, children, action, className = ''}: {
  title?: string; note?: string; children: ReactNode; action?: ReactNode; className?: string
}) {
  return <section className={'panel '+className}>{(title || action) && <header className="panel-head"><div>
    {title && <h2>{title}</h2>}{note && <p>{note}</p>}</div>{action}</header>}{children}</section>
}
export function Status({value}: {value: string}) {
  const tone = ['ACTIVE','DELIVERED','Accepted','Operational','OWNER'].includes(value) ? 'good' :
    ['FAILED','Unavailable','REVOKED'].includes(value) ? 'bad' :
    ['PENDING','RETRY_SCHEDULED','Degraded'].includes(value) ? 'warn' : 'neutral'
  return <span className={'status '+tone}><i/>{value.replaceAll('_',' ')}</span>
}
export function Empty({text, children}: {text: string; children?: ReactNode}) {
  return <div className="empty"><Inbox size={21}/><p>{text}</p>{children}</div>
}
export function ErrorState({error}: {error: unknown}) {
  return <div className="error" role="alert"><AlertCircle size={17}/>{message(error)}</div>
}
const toastDurationMs = 2600
export type SuccessNotice = {id: number; message: string}

export function useSuccessNotice() {
  const [notice,setNotice] = useState<SuccessNotice|null>(null)
  const id = useRef(0)
  const showNotice = useCallback((message: string)=>setNotice({id:++id.current,message}),[])
  const dismissNotice = useCallback(()=>setNotice(null),[])
  return {notice,showNotice,dismissNotice}
}

export function ActionError({error}: {error: unknown}) {
  const [dismissed,setDismissed] = useState<unknown>(null)
  useEffect(()=>{
    const timer = window.setTimeout(()=>setDismissed(()=>error),5000)
    return ()=>window.clearTimeout(timer)
  },[error])
  const reduced = useReducedMotion()
  return <AnimatePresence>
    {error !== dismissed && <motion.div className="error action-error" role="alert"
      initial={{opacity:0,y:reduced?0:4}} animate={{opacity:1,y:0}}
      exit={{opacity:0}} transition={{duration:0.18}}>
      <AlertCircle size={17} aria-hidden="true"/><span>{message(error)}</span>
      <Button type="button" className="icon" aria-label="Dismiss error" onClick={()=>setDismissed(()=>error)}><X size={15}/></Button>
    </motion.div>}
  </AnimatePresence>
}

export function SuccessToast({notice,onDismiss}: {notice:SuccessNotice|null;onDismiss:()=>void}) {
  const reduced = useReducedMotion()
  useEffect(()=>{
    if (!notice) return
    const timer = window.setTimeout(onDismiss,toastDurationMs)
    return ()=>window.clearTimeout(timer)
  },[notice,onDismiss])

  return <AnimatePresence>
    {notice && <motion.div key={notice.id} className="success-toast"
      initial={{opacity:0,y:reduced?0:12,scale:reduced?1:.98}}
      animate={{opacity:1,y:0,scale:1}}
      exit={{opacity:0,y:reduced?0:7}}
      transition={{duration:reduced ? 0.1 : 0.22,ease:'easeOut'}}>
      <span className="toast-check" aria-hidden="true"><Check size={16}/></span>
      <span role="status">{notice.message}</span>
      <Button type="button" className="toast-dismiss" aria-label="Dismiss notification" onClick={onDismiss}><X size={15}/></Button>
      <motion.span aria-hidden="true" className="toast-timer" initial={{scaleX:1}}
        animate={{scaleX:reduced?1:0}} transition={{duration:toastDurationMs/1000,ease:'linear'}}/>
    </motion.div>}
  </AnimatePresence>
}

export function Loading() {
  return <div className="loading" role="status"><LoaderCircle size={18}/> Loading…</div>
}
export function CopyButton({value, label = 'Copy'}: {value: string; label?: string}) {
  const [feedback,setFeedback] = useState<{text:string}|null>(null)
  useEffect(()=>{
    if (!feedback) return
    const timer = window.setTimeout(()=>setFeedback(null),toastDurationMs)
    return ()=>window.clearTimeout(timer)
  },[feedback])
  const state = feedback?.text ?? label
  return <Button type="button" onClick={async () => {
    try {await navigator.clipboard.writeText(value); setFeedback({text:'Copied'})} catch {setFeedback({text:'Copy failed'})}
  }}>{state === 'Copied' ? <Check size={14}/> : <Copy size={14}/>} <span aria-live="polite">{state}</span></Button>
}
export function Modal({title, onClose, children}: {title: string; onClose: () => void; children: ReactNode}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const label = useId()
  useEffect(() => {dialog.current?.showModal()}, [])
  return <dialog ref={dialog} aria-labelledby={label} onCancel={event => {event.preventDefault(); onClose()}}>
    <header className="panel-head"><h2 id={label}>{title}</h2><Button className="icon" onClick={onClose} aria-label="Close"><X size={18}/></Button></header>
    <div className="modal-content">{children}</div>
  </dialog>
}
export function Json({value}: {value: unknown}) {
  const json = JSON.stringify(value, null, 2) ?? 'null'
  const tokens = json.split(/("(?:\\.|[^"\\])*"|\btrue\b|\bfalse\b|\bnull\b|-?\b\d+(?:\.\d+)?\b)/g)
  return <div className="json"><div className="json-actions"><CopyButton value={json}/></div><pre>{tokens.map((token, index) =>
    index % 2 ? <span key={index} className={token.startsWith('"') ? 'json-string' : 'json-value'}>{token}</span> : token
  )}</pre></div>
}
