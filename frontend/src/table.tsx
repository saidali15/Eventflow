import {flexRender, getCoreRowModel, useReactTable, type ColumnDef} from '@tanstack/react-table'
import {ChevronLeft, ChevronRight} from 'lucide-react'
import type {Page, RecordRow} from './api'
import {Button, Empty, Status} from './ui'
import type {ReactNode} from 'react'

export function columns(...pairs: [string,string,((row: RecordRow) => ReactNode)?][]): ColumnDef<RecordRow>[] {
  return pairs.map(([field,label,render])=>({id:field,accessorKey:field,header:label,cell:({row})=>
    render ? render(row.original) : field==='status' ? <Status value={String(row.original[field] ?? 'Unknown')}/> :
      String(row.original[field] ?? '—')}))
}
export function DataTable({rows,fields,empty='No records yet.'}: {
  rows: RecordRow[]; fields: ColumnDef<RecordRow>[]; empty?: string
}) {
  const table = useReactTable({data:rows,columns:fields,getCoreRowModel:getCoreRowModel(),getRowId:row=>row.id})
  if (!rows.length) return <Empty text={empty}/>
  return <div className="table-wrap"><table><thead>{table.getHeaderGroups().map(group=><tr key={group.id}>
    {group.headers.map(header=><th key={header.id} scope="col">{flexRender(header.column.columnDef.header,header.getContext())}</th>)}
  </tr>)}</thead><tbody>{table.getRowModel().rows.map(row=><tr key={row.id}>{row.getVisibleCells().map(cell=>
    <td key={cell.id}>{flexRender(cell.column.columnDef.cell,cell.getContext())}</td>)}</tr>)}</tbody></table></div>
}
export function Pagination({page,onChange}: {page: Page; onChange: (offset: number)=>void}) {
  return <div className="pagination"><span>{page.items.length ? page.offset+1 : 0}–{page.offset+page.items.length} records</span>
    <Button aria-label="Previous page" disabled={!page.offset} onClick={()=>onChange(Math.max(0,page.offset-page.limit))}><ChevronLeft size={16}/></Button>
    <Button aria-label="Next page" disabled={!page.has_more} onClick={()=>onChange(page.offset+page.limit)}><ChevronRight size={16}/></Button></div>
}
