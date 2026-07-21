import { useState } from 'react'

interface DiffData {
  row_count: number
  column_count: number
  rows: Record<string, unknown>[]
  differing_columns: string[]
}

interface Props {
  diff: DiffData
}

const PAGE_SIZE = 100

export default function DiffTable({ diff }: Props) {
  const [page, setPage] = useState(0)
  const cols = diff.differing_columns
  const totalPages = Math.ceil(diff.rows.length / PAGE_SIZE)
  const rows = diff.rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  return (
    <div>
      <div className="text-sm text-gray-400 mb-2">
        {diff.row_count} rows differ in {diff.column_count} columns
      </div>
      <div className="overflow-x-auto">
        <table className="text-xs w-full border-collapse">
          <thead>
            <tr className="bg-gray-800">
              {cols.map((c) => (
                <th key={c} className="px-2 py-1 text-left border border-gray-700 font-mono">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} className="even:bg-gray-900">
                {cols.map((c) => {
                  const val = row[c]
                  const differs = val !== null && val !== undefined
                  return (
                    <td
                      key={c}
                      className={`px-2 py-1 border border-gray-800 font-mono ${differs ? 'bg-red-900/40' : 'bg-green-900/20'}`}
                    >
                      {val != null ? String(val) : '—'}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="flex gap-2 mt-2 items-center text-sm">
          <button
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
            className="px-2 py-1 bg-gray-700 rounded disabled:opacity-40"
          >
            ‹ Prev
          </button>
          <span className="text-gray-400">
            {page + 1} / {totalPages}
          </span>
          <button
            disabled={page === totalPages - 1}
            onClick={() => setPage(page + 1)}
            className="px-2 py-1 bg-gray-700 rounded disabled:opacity-40"
          >
            Next ›
          </button>
        </div>
      )}
    </div>
  )
}
