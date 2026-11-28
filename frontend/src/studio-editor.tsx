import {Editor, loader} from '@monaco-editor/react'
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api'
import 'monaco-editor/esm/vs/editor/contrib/find/browser/findController'
import 'monaco-editor/esm/vs/language/json/monaco.contribution'
import JsonWorker from 'monaco-editor/esm/vs/language/json/json.worker?worker'
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker'

self.MonacoEnvironment = {getWorker:(_id,label)=>label==='json'?new JsonWorker():new EditorWorker()}
loader.config({monaco})

export default function StudioEditor({value,onChange}: {value:string;onChange:(value:string)=>void}) {
  return <Editor height="270px" language="json" theme="vs-dark" value={value} onChange={text=>onChange(text ?? '')}
    options={{ariaLabel:'JSON payload',minimap:{enabled:false},automaticLayout:true,scrollBeyondLastLine:false,tabSize:2,fontSize:13}}/>
}
