import { render } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import ProgressBar from '../components/ProgressBar'

describe('ProgressBar', () => {
  it('renders with correct width style', () => {
    const { container } = render(<ProgressBar value={0.75} />)
    const bar = container.querySelector('.bg-blue-500') as HTMLElement
    expect(bar.style.width).toBe('75%')
  })

  it('clamps to 100%', () => {
    const { container } = render(<ProgressBar value={1.5} />)
    const bar = container.querySelector('.bg-blue-500') as HTMLElement
    expect(bar.style.width).toBe('100%')
  })

  it('clamps to 0%', () => {
    const { container } = render(<ProgressBar value={-0.1} />)
    const bar = container.querySelector('.bg-blue-500') as HTMLElement
    expect(bar.style.width).toBe('0%')
  })
})
