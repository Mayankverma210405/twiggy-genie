import { createRoot } from 'react-dom/client'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  ArrowUpRight,
  BadgeIndianRupee,
  Check,
  ChevronDown,
  CircleUserRound,
  Code2,
  Leaf,
  MapPin,
  Minus,
  Plus,
  ReceiptText,
  ShieldCheck,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Truck,
  X,
} from 'lucide-react'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import '@fontsource-variable/fraunces/wght-italic.css'
import {
  api,
  demo,
  diets,
  labels,
  money,
  RequestError,
  type Profile,
  type Cart,
  type Chat,
  type Order,
} from './api'
import { Genie, Dish, Bag } from './Art'
import { Account } from './Account'
import './style.css'

const defaultCart: Cart = { items: [], total: 0 }
const suggestions = [
  ['Crispy dosa', 'Mysore Masala Dosa without gluten'],
  ['Spicy biryani', 'Spicy biryani'],
  ['Chinese food', 'Chinese food'],
]
type Entry = { question?: string; answer?: Chat }
type Session = { token: string; name: string; isGuest: boolean }
const key = 'twiggy-session'
function restore(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(key) || 'null')
  } catch {
    return null
  }
}

function App() {
  const [session, setSession] = useState(restore)
  const [profile, setProfile] = useState<Profile>(demo)
  const [cart, setCart] = useState<Cart>(defaultCart)
  const [entries, setEntries] = useState<Entry[]>([])
  const [turn, setTurn] = useState<Chat | null>(null)
  const [mode, setMode] = useState<'login' | 'demo' | 'signup' | null>(null)
  const [drawer, setDrawer] = useState(false)
  const [busy, setBusy] = useState(Boolean(session))
  const [problem, setProblem] = useState('')
  const [input, setInput] = useState('')
  const [showTrace, setShowTrace] = useState(false)
  const [order, setOrder] = useState<Order | null>(null)
  const [trackingError, setTrackingError] = useState(false)
  const scroll = useRef<HTMLDivElement>(null)
  const locked = useRef(false)
  const token = session?.token || ''
  const isDemo = !session || session.isGuest
  const pending = turn?.awaiting_confirmation
  const qty = cart.items.reduce((sum, item) => sum + item.quantity, 0)
  const oid = turn?.last_order_id
  const disabled = busy || !!problem
  const activeOrder = order?.order_id === oid ? order : null

  function identity(next: Session | null) {
    setSession(next)
    setMode(null)
    setDrawer(false)
    setInput('')
    setOrder(null)
    setTrackingError(false)
    setProfile(demo)
    setTurn(null)
    setEntries([])
    setCart(defaultCart)
    setProblem('')
    if (next) sessionStorage.setItem(key, JSON.stringify(next))
    else sessionStorage.removeItem(key)
  }
  function fail(e: unknown) {
    if (e instanceof RequestError && e.status === 401) {
      identity(null)
      setMode('login')
    } else if (e instanceof RequestError && e.status === 409) {
      setProblem('This chat has changed or is still busy. Sync the latest reply before continuing.')
    } else {
      setProblem('Could not verify the last action. Sync your chat and cart before sending again.')
    }
  }
  async function sync(auth = token) {
    if (!auth) {
      setProblem('')
      setEntries([])
      return
    }
    setBusy(true)
    try {
      const [person, chat, basket] = await Promise.all([
        api<Profile>('me', auth),
        api<Chat>('chat', auth),
        api<Cart>('cart', auth),
      ])
      setProfile(person)
      setTurn(chat)
      setCart(basket)
      setEntries(chat.version ? [{ answer: chat }] : [])
      setProblem('')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    if (token) void sync(token)
  }, [])
  useEffect(() => {
    scroll.current?.scrollTo({ top: scroll.current.scrollHeight })
  }, [entries, busy, problem])
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setDrawer(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  // Stop polling at a terminal status and on sign-out.
  useEffect(() => {
    if (!oid || !token) return
    let stopped = false
    let timer: number
    async function poll() {
      let delay = 5000
      try {
        const next = await api<Order>('orders/' + oid, token)
        if (stopped) return
        setOrder(next)
        setTrackingError(false)
        if (['DELIVERED', 'CANCELLED'].includes(next.status)) return
      } catch {
        if (!stopped) setTrackingError(true)
        delay = 12000
      }
      if (!stopped) timer = window.setTimeout(poll, delay)
    }
    void poll()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [oid, token, order?.status === 'CANCELLED'])
  async function cancel() {
    if (!activeOrder || busy || !window.confirm('Cancel this order?')) return
    setBusy(true)
    try {
      setOrder(await api<Order>('orders/cancel', token, { order_id: activeOrder.order_id }))
    } catch {
      setTrackingError(true)
    } finally {
      setBusy(false)
    }
  }

  async function send(raw: string) {
    const text = raw.trim()
    if (!text || disabled || locked.current || text.length > 500) return
    locked.current = true
    setBusy(true)
    setDrawer(false)
    setInput('')
    setEntries((prev) => [...prev, { question: text }])
    try {
      let auth = token
      if (!auth) {
        // Lazy demo creation avoids writes on page views.
        const created = await api<{ token: string }>('eval/token', '', demo)
        const guest = { name: 'Demo', token: created.token, isGuest: true }
        auth = guest.token
        setSession(guest)
        sessionStorage.setItem(key, JSON.stringify(guest))
      }
      const next = await api<Chat>('chat', auth, { message: text, version: turn?.version ?? 0 })
      setTurn(next)
      setEntries((prev) => [...prev.slice(0, -1), { question: text, answer: next }])
      setCart(await api<Cart>('cart', auth))
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
      locked.current = false
    }
  }

  const openProfile = () => setMode('demo')
  const second = pending && turn?.tools.includes('place_order')
  return (
    <>
      <header>
        <div className="bar">
          <div className="brand">
            <img src="/genie.svg" alt="" />
            Twiggy<span>Genie</span>
          </div>
          {isDemo ? (
            <button className="place" disabled={busy} onClick={openProfile}>
              <MapPin />
              {profile.city} · Demo
              <ChevronDown />
            </button>
          ) : (
            <span className="place">
              <MapPin />
              {profile.city}
            </span>
          )}
          <div className="spacer" />
          <button
            className="mobile cartToggle"
            onClick={() => setDrawer(true)}
            aria-label="View cart"
          >
            <ShoppingBag />
            {qty}
          </button>
          <button
            className="login"
            disabled={busy}
            onClick={() => (session && !isDemo ? identity(null) : setMode('login'))}
          >
            <CircleUserRound />
            {session && !isDemo ? 'Sign out' : 'Log in'}
          </button>
        </div>
      </header>
      <main>
        <section className="chat card">
          <div className="chatHead row">
            <h2>
              <Sparkles />
              Ask Genie
            </h2>
            <button
              className="trace"
              aria-pressed={showTrace}
              onClick={() => setShowTrace(!showTrace)}
            >
              <Code2 /> Tool trace <i />
            </button>
          </div>
          <div className="conversation" ref={scroll} role="log" aria-live="polite">
            {!entries.length && !busy && (
              <div className="welcome">
                <Genie />
                <h1>
                  What are you <em>craving?</em>
                </h1>
                <p>Tell me a dish, a budget, or just a mood.</p>
                <div className="suggestions">
                  {suggestions.map(([name, prompt], i) => (
                    <button key={name} disabled={disabled} onClick={() => send(prompt)}>
                      <ArrowUpRight />
                      <Dish id={i} />
                      <strong>{name}</strong>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {entries.map(({ question, answer }, i) => {
              const latest = i === entries.length - 1
              return (
                <div className="entry" key={i}>
                  {question && <div className="question">{question}</div>}
                  {answer && (
                    <div className="answer">
                      <img src="/genie.svg" alt="Genie" />
                      <div>
                        {answer.reply.split('\n').map((line, k) => {
                          const number = latest && !pending && line.match(/^([1-3])\.\s/)
                          return number ? (
                            <button
                              key={k}
                              className="result"
                              disabled={disabled}
                              onClick={() => send('option ' + number[1])}
                            >
                              {line}
                              <ArrowUpRight />
                            </button>
                          ) : (
                            <div key={k}>{line}</div>
                          )
                        })}
                        {showTrace && (
                          <code>
                            {answer.tools.length ? answer.tools.join(' → ') : 'No MCP tools called'}
                          </code>
                        )}
                        {latest && pending && (
                          <div className="wrap approval">
                            <button
                              className="primary"
                              disabled={disabled}
                              onClick={() => send('yes')}
                            >
                              <Check />
                              {second ? 'Confirm again' : 'Yes, place order'}
                            </button>
                            <button
                              className="outline"
                              disabled={disabled}
                              onClick={() => send('no')}
                            >
                              No, keep cart
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
            {busy && (
              <div className="working">
                <span />
                Genie is working…
              </div>
            )}
            {problem && (
              <div role="alert">
                {problem}{' '}
                <button disabled={busy} onClick={() => sync()}>
                  Sync now
                </button>
              </div>
            )}
          </div>
          <div className="bottom">
            <form
              className="composer"
              onSubmit={(e) => {
                e.preventDefault()
                void send(input)
              }}
            >
              <input
                aria-label="Message Genie"
                maxLength={500}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask for food in English or Hinglish…"
              />
              <button disabled={disabled || !input.trim()} aria-label="Send message">
                <ArrowUp />
              </button>
            </form>
            <div className="caption">
              <ShieldCheck />
              You review every order before it's placed.
            </div>
          </div>
        </section>
        {drawer && (
          <button
            className="scrim mobile"
            onClick={() => setDrawer(false)}
            aria-label="Dismiss cart"
          />
        )}
        <aside className={drawer ? 'visible' : ''}>
          <div className="card side">
            <div className="row">
              <h2>
                <ShoppingBag />
                Your cart <small>{qty}</small>
              </h2>
              <button className="mobile" aria-label="Close cart" onClick={() => setDrawer(false)}>
                <X />
              </button>
            </div>
            {!qty ? (
              <div className="empty">
                <Bag />
                <strong>Your cart is empty</strong>
                <p>Pick a dish in chat to add it here.</p>
              </div>
            ) : (
              <div className="items">
                {cart.items.map((item) => (
                  <div key={item.dish_id}>
                    <div className="row">
                      <b>
                        {item.quantity} × {item.name}
                      </b>
                      <strong>{money(item.price * item.quantity)}</strong>
                    </div>
                    {pending && cart.items.length === 1 && (
                      <div className="stepper">
                        <button
                          aria-label="Decrease quantity"
                          disabled={disabled || item.quantity < 2}
                          onClick={() => send('make it ' + (item.quantity - 1))}
                        >
                          <Minus />
                        </button>
                        {item.quantity}
                        <button
                          aria-label="Increase quantity"
                          disabled={disabled}
                          onClick={() => send('make it ' + (item.quantity + 1))}
                        >
                          <Plus />
                        </button>
                        <button
                          aria-label="Remove item"
                          disabled={disabled}
                          onClick={() => send('remove it')}
                        >
                          <Trash2 />
                        </button>
                      </div>
                    )}
                  </div>
                ))}
                <div className="row total">
                  <strong>Total</strong>
                  <strong>{money(cart.total)}</strong>
                </div>
                <button
                  className="primary wide"
                  disabled={disabled}
                  onClick={() => {
                    if (!pending) void send('checkout')
                    else {
                      setDrawer(false)
                      scroll.current?.scrollTo({ top: scroll.current.scrollHeight })
                    }
                  }}
                >
                  {pending ? 'See confirmation' : 'Review order'}
                </button>
              </div>
            )}
            <div className="budget">
              <div className="row">
                <span>
                  <BadgeIndianRupee />
                  Budget
                </span>
                <b>
                  {money(cart.total)} <span>/ {money(profile.budget)}</span>
                </b>
              </div>
              <progress
                value={cart.total}
                max={Math.max(profile.budget, 1)}
                aria-label="Budget used"
              />
            </div>
          </div>
          {(activeOrder || trackingError) && (
            <div className="card side tracking">
              <h2>
                <Truck />
                Latest order
              </h2>
              {activeOrder && (
                <>
                  <p>
                    {activeOrder.restaurant} · {money(activeOrder.total)}
                  </p>
                  <strong>{activeOrder.status.replaceAll('_', ' ')}</strong>
                  {activeOrder.can_cancel && (
                    <button className="outline" disabled={busy} onClick={cancel}>
                      Cancel order
                    </button>
                  )}
                </>
              )}
              {trackingError && <p role="alert">Check the latest order status before retrying.</p>}
            </div>
          )}
          <div className="card side preferences">
            <div className="row">
              <h2>
                <SlidersHorizontal />
                Preferences
              </h2>
              {isDemo && (
                <button disabled={busy} onClick={openProfile}>
                  {session ? 'New demo' : 'Edit'}
                </button>
              )}
            </div>
            <p className="smallCity">
              <MapPin />
              {profile.city}
              {isDemo ? ' · Demo' : ''}
            </p>
            <p>
              <Leaf />
              {diets[profile.diet]}
            </p>
            <p>
              <ShieldCheck />
              {profile.allergens.length
                ? 'Avoid ' + profile.allergens.map((x) => labels[x]).join(', ')
                : 'No allergens selected'}
            </p>
            {profile.address && (
              <p>
                <MapPin />
                {profile.address}
              </p>
            )}
            {isDemo ? (
              <button className="outline wide" disabled={busy} onClick={() => setMode('signup')}>
                Create account <ArrowUpRight />
              </button>
            ) : (
              <p>
                <CircleUserRound />
                {session?.name}
              </p>
            )}
          </div>
          <div className="caption">
            <ReceiptText />
            Simulated delivery · No real charges
          </div>
        </aside>
      </main>
      {mode && (
        <Account
          initial={mode}
          close={() => setMode(null)}
          onAuth={(auth, name) => {
            identity({ token: auth, name, isGuest: !name })
            void sync(auth)
          }}
        />
      )}
    </>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
