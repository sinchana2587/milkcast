import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'

export function Table({
  columns,
  rows = [],
  rowKey = (row, idx) => row?.id ?? `row-${idx}`,
  sortBy,
  sortDir = 'desc',
  onSort,
  onRowClick,
  loading = false,
  emptyMessage = 'No records found.',
  skeletonRows = 5,
}) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50/80">
          <tr>
            {columns.map((col) => {
              const isSortable = Boolean(col.sortKey && onSort)
              const isActive = isSortable && sortBy === col.sortKey
              return (
                <th
                  key={col.key}
                  scope="col"
                  className={`px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500 whitespace-nowrap ${
                    col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left'
                  } ${col.headerClassName || ''}`}
                >
                  {isSortable ? (
                    <button
                      type="button"
                      onClick={() => onSort(col.sortKey)}
                      className={`inline-flex items-center gap-1 hover:text-slate-900 cursor-pointer focus-visible:outline-none focus-visible:underline ${
                        col.align === 'right' ? 'flex-row-reverse' : ''
                      }`}
                    >
                      <span>{col.label}</span>
                      {isActive ? (
                        sortDir === 'asc' ? (
                          <ArrowUp className="h-3.5 w-3.5 text-[#159B91]" />
                        ) : (
                          <ArrowDown className="h-3.5 w-3.5 text-[#159B91]" />
                        )
                      ) : (
                        <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />
                      )}
                    </button>
                  ) : (
                    col.label
                  )}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {loading ? (
            Array.from({ length: skeletonRows }).map((_, idx) => (
              <tr key={`skeleton-${idx}`}>
                {columns.map((col) => (
                  <td key={col.key} className="px-4 py-3.5">
                    <div className="h-4 w-full max-w-[140px] animate-pulse rounded bg-slate-200/80" />
                  </td>
                ))}
              </tr>
            ))
          ) : rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-10 text-center text-sm text-slate-500">
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => (
              <tr
                key={typeof rowKey === 'function' ? rowKey(row, idx) : row[rowKey]}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={
                  onRowClick
                    ? 'cursor-pointer transition-colors hover:bg-slate-50/90'
                    : 'transition-colors hover:bg-slate-50/50'
                }
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`px-3 py-2.5 text-slate-700 ${
                      col.align === 'right' ? 'text-right tabular-nums' : col.align === 'center' ? 'text-center' : ''
                    } ${col.cellClassName || ''}`}
                  >
                    {col.render ? col.render(row) : row[col.key] ?? '—'}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
