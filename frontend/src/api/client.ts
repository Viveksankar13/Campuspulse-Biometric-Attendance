export class ApiError extends Error {
  status: number
  code: string
  details?: Record<string, unknown>

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

let inMemoryCsrfToken: string | null = null

export function setCsrfToken(token: string | null) {
  inMemoryCsrfToken = token
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
  const prefix = `${name}=`
  const parts = document.cookie.split(';')
  for (const part of parts) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return null
}

async function ensureCsrfToken(): Promise<string | null> {
  const fromCookie = readCookie('csrf_token')
  if (fromCookie) {
    inMemoryCsrfToken = fromCookie
    return fromCookie
  }
  if (inMemoryCsrfToken) return inMemoryCsrfToken

  try {
    const res = await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    if (res.ok) {
      const data = (await res.json()) as { csrf_token: string }
      inMemoryCsrfToken = data.csrf_token
      return data.csrf_token
    }
  } catch {
    // Ignore bootstrap CSRF fetch failure
  }
  return null
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipJson?: boolean } = {}
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase()
  const headers = new Headers(options.headers || {})

  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && method !== 'GET') {
    headers.set('Content-Type', 'application/json')
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = await ensureCsrfToken()
    if (csrf) {
      headers.set('X-CSRF-Token', csrf)
    }
  }

  const response = await fetch(`/api/v1${path}`, {
    ...options,
    method,
    headers,
    credentials: 'include',
  })

  if (!response.ok) {
    let code = `HTTP_${response.status}`
    let message = `Request failed (${response.status})`
    let details: Record<string, unknown> | undefined
    try {
      const body = await response.json()
      if (body?.error) {
        code = body.error.code || code
        message = body.error.message || message
        details = body.error.details
      } else if (body?.detail) {
        message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      // Non-JSON error
    }
    throw new ApiError(response.status, code, message, details)
  }

  if (options.skipJson) {
    return response as unknown as T
  }
  return (await response.json()) as T
}
