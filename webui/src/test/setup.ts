import '@testing-library/jest-dom'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { beforeAll, afterAll, afterEach } from 'vitest'

// Catch-all for stage summary requests so tests that don't mock it don't warn.
const defaultHandlers = [
  http.get('/api/cities/:slug/stages/:stage/summary', () => HttpResponse.json({})),
]

export const server = setupServer(...defaultHandlers)

beforeAll(() => server.listen({ onUnhandledRequest: 'warn' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())
