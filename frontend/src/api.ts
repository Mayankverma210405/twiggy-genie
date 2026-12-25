export type Profile = {
  city: string
  diet: string
  allergens: string[]
  address?: string
  budget: number
}
export type Cart = {
  items: { dish_id: string; name: string; price: number; quantity: number }[]
  total: number
}
export type Chat = {
  version: number
  reply: string
  awaiting_confirmation: boolean
  awaiting_second_approval?: boolean
  review?: {
    restaurant: string
    city: string
    address: string | null
    items: { name: string; price: number; quantity: number }[]
    total: number
    eta_minutes?: number | null
    requires_second_confirmation: boolean
  } | null
  last_order_id: string | null
  tools: string[]
  suggestions?: string[]
}
export type Order = {
  order_id: string
  status: string
  can_cancel: boolean
  restaurant: string
  total: number
}

export type AccountOrder = Order & {
  number: number
  placed_at: string
  items: Cart['items']
}
export type OrderBook = {
  count: number
  active: AccountOrder[]
  active_total: number
  history: AccountOrder[]
  next_before: number | null
}

export const demo: Profile = { city: 'Bengaluru', diet: 'veg', allergens: [], budget: 1000 }
export const diets: Record<string, string> = {
  veg: 'Vegetarian',
  nonveg: 'Non-vegetarian',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
}
export const labels: Record<string, string> = {
  peanut: 'Peanut',
  tree_nut: 'Tree nut',
  egg: 'Egg',
  soy: 'Soy',
  dairy: 'Dairy',
  gluten: 'Gluten',
  shellfish: 'Shellfish',
}
export const money = (value: number) => '₹' + value.toLocaleString('en-IN')

export class RequestError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

// Do not automatically resend a write. A lost response may follow a successful commit.
export async function api<T>(path: string, token = '', body?: unknown, timeout = 55000): Promise<T> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = 'Bearer ' + token
  if (body) headers['Content-Type'] = 'application/json'
  const r = await fetch('/api/' + path, {
    method: body ? 'POST' : 'GET',
    headers,
    cache: 'no-store',
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(timeout),
  })
  if (!r.ok) {
    const error = await r.json().catch(() => null)
    throw new RequestError(
      r.status,
      typeof error?.detail === 'string' ? error.detail : 'Request failed (' + r.status + ')',
    )
  }
  return r.json()
}

export type ToolStep = {
  type: 'tool'
  name: string
  phase: 'start' | 'end'
  ms?: number
  ok?: boolean
}
type FeedEvent =
  | ToolStep
  | { type: 'delta'; text: string }
  | { type: 'done'; chat: Chat }
  | { type: 'orders'; orders: OrderBook }
  | { type: 'error' | 'reset' }

// fetch supports a bearer header and POST. Native EventSource has neither.
// The server writes a single JSON data line per event and optional comments.
export async function feed(
  path: string,
  token: string,
  signal: AbortSignal,
  receive: (value: FeedEvent) => void,
  body?: { version: number; message: string },
) {
  const response = await fetch('/api/' + path, {
    method: body ? 'POST' : 'GET',
    signal,
    cache: 'no-store',
    headers: {
      Authorization: 'Bearer ' + token,
      Accept: 'text/event-stream',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (
    !response.ok ||
    !response.body ||
    !response.headers.get('content-type')?.includes('text/event-stream')
  ) {
    throw new RequestError(response.status, 'Stream unavailable')
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) return
      buffer += value
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop()!
      for (const frame of frames) {
        if (!frame.startsWith('data:')) continue
        const item = JSON.parse(frame.slice(5)) as FeedEvent
        if (item.type === 'error') throw new Error('Stream interrupted')
        receive(item)
        if (item.type === 'done') return
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}

export async function chatTurn(
  token: string,
  message: string,
  version: number,
  update: (partial: string, steps: ToolStep[]) => void,
): Promise<{ chat: Chat; steps: ToolStep[] }> {
  let text = ''
  const steps: ToolStep[] = []
  let chat: Chat | undefined
  await feed(
    'chat/stream',
    token,
    AbortSignal.timeout(55000),
    (item) => {
      if (item.type === 'done') {
        chat = item.chat
        return
      }
      if (item.type === 'delta') text += item.text
      if (item.type === 'reset') text = ''
      if (item.type === 'tool') {
        if (item.phase === 'start') steps.push(item)
        else {
          const i = steps.findIndex((s) => s.name === item.name && s.phase === 'start')
          if (i !== -1) steps[i] = item
        }
      }
      update(text, [...steps])
    },
    { message, version },
  )
  // Never retry an uncertain write. The Sync button reads the saved turn.
  if (!chat) throw new Error('Missing completed turn')
  return { chat, steps }
}
