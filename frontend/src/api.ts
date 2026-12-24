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
  last_order_id: string | null
  tools: string[]
}
export type Order = {
  order_id: string
  status: string
  can_cancel: boolean
  restaurant: string
  total: number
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
export async function api<T>(path: string, token = '', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = 'Bearer ' + token
  if (body) headers['Content-Type'] = 'application/json'
  const r = await fetch('/api/' + path, {
    method: body ? 'POST' : 'GET',
    headers,
    cache: 'no-store',
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(55000),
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
