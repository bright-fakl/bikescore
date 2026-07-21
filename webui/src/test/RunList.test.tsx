import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { server } from './setup'
import RunList from '../components/RunList'
import type { RunSummary } from '../api/types'

const runs: RunSummary[] = [
  {
    run_id: 'run-aaa',
    city_slug: 'test-city',
    run_name: 'Baseline run',
    started_at: '2025-01-01T10:00:00Z',
    updated_at: '2025-01-01T11:00:00Z',
    status: 'completed',
    progress: 1.0,
    intent: null,
    has_log: true,
    dataset_id: 'ds-aaa',
    pipeline_version: '1.0.0',
    protected: false,
  },
  {
    run_id: 'run-bbb',
    city_slug: 'test-city',
    run_name: null,
    started_at: '2025-01-02T09:00:00Z',
    updated_at: '2025-01-02T09:30:00Z',
    status: 'failed',
    progress: 0.3,
    intent: null,
    has_log: true,
    dataset_id: '',
    pipeline_version: '',
    protected: false,
  },
]

server.use(
  http.delete('/api/runs/:run_id', () => HttpResponse.json({ runs_deleted: 1, stages_deleted: 0, bytes_reclaimed: 0 })),
  http.post('/api/runs/:run_id/protect', () => new HttpResponse(null, { status: 204 })),
)

describe('RunList', () => {
  const noop = () => {}

  it('renders run names and statuses', () => {
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    expect(screen.getByText('Baseline run')).toBeTruthy()
    expect(screen.getAllByText('completed').length).toBeGreaterThan(0)
    expect(screen.getAllByText('failed').length).toBeGreaterThan(0)
  })

  it('filters by status — only matching runs shown', () => {
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    // Filter checkboxes: [0]=pending, [1]=running, [2]=complete, [3]=failed, [4]=resumed
    const checkboxes = screen.getAllByRole('checkbox')
    // Click "failed" filter (index 3) → should hide 'completed' runs
    fireEvent.click(checkboxes[3])
    expect(screen.queryByText('Baseline run')).toBeNull()
    // run-bbb (no name) should still be visible — its run_id appears multiple times
    expect(screen.getAllByText(/run-bbb/).length).toBeGreaterThan(0)
  })

  it('calls onRunClick when view button clicked', () => {
    const onRunClick = vi.fn()
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={onRunClick} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    const viewBtns = screen.getAllByText('View')
    fireEvent.click(viewBtns[0])
    expect(onRunClick).toHaveBeenCalledWith('run-aaa')
  })

  it('shows compare button when exactly 2 rows selected', () => {
    const onCompare = vi.fn()
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={onCompare} onRefresh={noop} />
      </MemoryRouter>
    )
    // Get the row checkboxes by looking for ones in table rows (not the filter sidebar or select-all header)
    // The table has: select-all header checkbox + one checkbox per row
    // Filter sidebar: 5 status + 1 protected = 6 checkboxes
    // Table header: 1 select-all checkbox (index 6)
    // Row checkboxes start at index 7
    const checkboxes = screen.getAllByRole('checkbox')
    const rowCheckboxes = checkboxes.slice(7)
    fireEvent.click(rowCheckboxes[0])
    fireEvent.click(rowCheckboxes[1])
    expect(screen.getByText('Compare Selected')).toBeTruthy()
  })

  it('shows no compare button when fewer than 2 selected', () => {
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    expect(screen.queryByText('Compare Selected')).toBeNull()
  })

  it('shows select-all checkbox in table header', () => {
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    // Clicking select-all should select all visible runs, revealing the bulk delete bar
    const checkboxes = screen.getAllByRole('checkbox')
    const selectAll = checkboxes[6] // after 5 status + 1 protected filters
    fireEvent.click(selectAll)
    expect(screen.getByText(/2 selected/)).toBeTruthy()
    expect(screen.getByText('Delete selected')).toBeTruthy()
  })

  it('bulk delete bar shows and clears', () => {
    render(
      <MemoryRouter>
        <RunList slug="test-city" runs={runs} onRunClick={noop} onCompare={noop} onRefresh={noop} />
      </MemoryRouter>
    )
    const checkboxes = screen.getAllByRole('checkbox')
    const rowCheckboxes = checkboxes.slice(7)
    fireEvent.click(rowCheckboxes[0])
    expect(screen.getByText('1 selected')).toBeTruthy()
    fireEvent.click(screen.getByText('Clear'))
    expect(screen.queryByText('1 selected')).toBeNull()
  })
})
