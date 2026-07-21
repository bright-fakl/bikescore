import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import DiffTable from '../components/DiffTable'

const mockDiff = {
  row_count: 3,
  column_count: 2,
  differing_columns: ['score', 'pop20'],
  rows: [
    { score: 45.1, pop20: 1200 },
    { score: 67.3, pop20: 980 },
    { score: 22.0, pop20: 550 },
  ],
}

describe('DiffTable', () => {
  it('renders summary header with row and column counts', () => {
    render(<DiffTable diff={mockDiff} />)
    expect(screen.getByText(/3 rows differ in 2 columns/)).toBeInTheDocument()
  })

  it('renders the correct number of data rows', () => {
    render(<DiffTable diff={mockDiff} />)
    const rows = screen.getAllByRole('row')
    // 1 header + 3 data rows
    expect(rows).toHaveLength(4)
  })

  it('renders column headers', () => {
    render(<DiffTable diff={mockDiff} />)
    expect(screen.getByText('score')).toBeInTheDocument()
    expect(screen.getByText('pop20')).toBeInTheDocument()
  })
})
