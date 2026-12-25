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
  Mic,
  Square,
  Volume2,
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
  feed,
  chatTurn,
  type ToolStep,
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
import { useVoice } from './useVoice'
import './style.css'

const defaultCart: Cart = { items: [], total: 0 }
const suggestions = [
  ['Crispy dosa', 'Mysore Masala Dosa without gluten'],
  ['Something spicy', 'List something spicy'],
  ['Chinese food', 'Chinese food'],
]
type Entry = { question?: string; answer?: Chat; steps?: ToolStep[] }

const stageText: Record<string, string> = {
  PLACED: 'Waiting for the restaurant',
  ACCEPTED: 'The restaurant accepted your order',
  PREPARING: 'The kitchen is preparing your food',
  OUT_FOR_DELIVERY: 'Your food is on the way',
  DELIVERED: 'Your food has arrived',
  CANCELLED: 'Your order was cancelled',
}
const toolLabels: Record<string, string> = {
  search_restaurants: 'Checking menus',
  get_menu: 'Reading the menu',
  view_cart: 'Checking your cart',
  add_to_cart: 'Updating your cart',
  preview_order: 'Checking the total',
  place_order: 'Checking approval',
  track_order: 'Checking delivery',
  cancel_order: 'Checking cancellation',
}
function Trace({ steps }: { steps: ToolStep[] }) {
  return (
    <div className="call-list">
      {steps.map((step, i) => (
        <code key={i}>
          {step.name}{' '}
          <span>
            {step.phase === 'start'
              ? 'Running'
              : (step.ok ? 'Done' : 'Failed') + ' · ' + step.ms + ' ms'}
          </span>
        </code>
      ))}
    </div>
  )
}

type Session = { token: string; name: string; isGuest: boolean }
const key = 'twiggy-session'
function restore(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(key) || 'null')
  } catch {
    return null
  }
}

function OrderReview({ quote, second }: { quote: NonNullable<Chat['review']>; second: boolean }) {
  return (
    <section className="order-review" aria-label="Review your order">
      <small>
        <ReceiptText size={16} /> {second ? 'Final confirmation' : 'Review your order'}
      </small>
      <strong>{quote.restaurant}</strong>
      {quote.items.map((item, i) => (
        <div className="review-line" key={i}>
          <span>
            {item.quantity} × {item.name}
          </span>
          <span>{money(item.price)} each</span>
        </div>
      ))}
      <div className="review-destination">
        <MapPin size={15} /> {quote.address || 'Demo delivery'} · {quote.city}
      </div>
      {quote.eta_minutes != null && (
        <span>Estimated delivery in {quote.eta_minutes} min · City estimate</span>
      )}
      <strong>Total {money(quote.total)}</strong>
      <div>Simulated order · No real charge</div>
      {quote.requires_second_confirmation && (
        <b>
          {second
            ? 'Confirm once more to place this order.'
            : 'Orders over ₹2,000 need two confirmations.'}
        </b>
      )}
    </section>
  )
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
  const voice = useVoice(setInput)
  const [showTrace, setShowTrace] = useState(false)
  const [partial, setPartial] = useState('')
  const [steps, setSteps] = useState<ToolStep[]>([])
  const running = steps.find((step) => step.phase === 'start')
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
    voice.stop()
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
    voice.stop()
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
  }, [entries, busy, problem, partial, steps, activeOrder?.status])
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setDrawer(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  const finished = !!activeOrder && ['DELIVERED', 'CANCELLED'].includes(activeOrder.status)
  useEffect(() => {
    if (!oid || !token || finished) return
    const controller = new AbortController()
    const { signal } = controller
    let timer: number
    const path = 'orders/' + oid
    let ended = false
    function accept(next: Order) {
      if (signal.aborted || next.order_id !== oid) return
      ended = ['DELIVERED', 'CANCELLED'].includes(next.status)
      setOrder((old) => (old?.order_id === oid && old.status === 'CANCELLED' ? old : next))
      setTrackingError(false)
    }
    async function watch() {
      let delay = 500
      let received = false
      try {
        await feed(
          path + '/events',
          token,
          AbortSignal.any([signal, AbortSignal.timeout(35000)]),
          (item) => {
            if (item.type === 'order') {
              received = true
              accept(item.order)
            }
          },
        )
        if (!received) throw new Error('Missing order snapshot')
      } catch {
        if (signal.aborted) return
        delay = 5000
        try {
          accept(await api<Order>(path, token))
        } catch {
          if (!signal.aborted) setTrackingError(true)
          delay = 12000
        }
      }
      if (!signal.aborted && !ended) timer = window.setTimeout(watch, delay)
    }
    void watch()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [oid, token, finished])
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
    voice.stop()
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
      const { chat: next, steps: trace } = await chatTurn(
        auth,
        text,
        turn?.version ?? 0,
        (text, calls) => {
          setPartial(text)
          setSteps(calls)
        },
      )
      setPartial('')
      setSteps([])
      setTurn(next)
      setEntries((prev) => [...prev.slice(0, -1), { question: text, answer: next, steps: trace }])
      setCart(await api<Cart>('cart', auth))
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
      setPartial('')
      setSteps([])
      locked.current = false
    }
  }

  useEffect(() => {
    if (mode || drawer) voice.stop()
  }, [mode, drawer])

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
            {entries.map(({ question, answer, steps: trace }, i) => {
              const latest = i === entries.length - 1
              return (
                <div className="entry" key={i}>
                  {question && <div className="question">{question}</div>}
                  {answer && (
                    <div className="answer">
                      <img src="/genie.svg" alt="Genie" />
                      <div>
                        {latest && pending && answer.review ? (
                          <OrderReview quote={answer.review} second={!!second} />
                        ) : (
                          answer.reply.split('\n').map((line, k) => {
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
                          })
                        )}
                        {latest && voice.canRead && (
                          <button
                            type="button"
                            className="speak-reply"
                            disabled={busy}
                            onClick={() => voice.read(answer.reply)}
                          >
                            {voice.reading ? <Square size={15} /> : <Volume2 size={15} />}
                            {voice.reading ? 'Stop reading' : 'Read aloud'}
                          </button>
                        )}
                        {showTrace &&
                          (trace?.length ? (
                            <Trace steps={trace} />
                          ) : (
                            <code>
                              {answer.tools.length
                                ? answer.tools.join(' → ')
                                : 'No MCP tools called'}
                            </code>
                          ))}
                        {latest && !pending && !!answer.suggestions?.length && (
                          <div className="wrap follow-ups" aria-label="Suggested replies">
                            {answer.suggestions.map((suggestion) => (
                              <button
                                key={suggestion}
                                className="outline"
                                disabled={disabled}
                                onClick={() => send(suggestion)}
                              >
                                {suggestion}
                              </button>
                            ))}
                          </div>
                        )}
                        {latest && pending && (
                          <div className="wrap approval">
                            <button
                              className="primary"
                              disabled={disabled}
                              onClick={() => send('yes')}
                            >
                              <Check />
                              {second
                                ? 'Confirm again'
                                : answer.review?.requires_second_confirmation
                                  ? 'Confirm first step'
                                  : 'Yes, place order'}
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
              <div className="in-flight">
                {partial && <div className="progress-copy">{partial}</div>}
                <div className="working">
                  <span />
                  {running ? toolLabels[running.name] || 'Running a tool' : 'Genie is working…'}
                </div>
                {showTrace && steps.length > 0 && <Trace steps={steps} />}
              </div>
            )}
            {activeOrder && (
              <div className="delivery-note" role="status">
                <Truck size={18} />
                <div>
                  <strong>{stageText[activeOrder.status]}</strong>
                  <small>
                    {activeOrder.restaurant} · {money(activeOrder.total)} · Simulated delivery
                  </small>
                </div>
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
                if (!voice.listening) void send(input)
              }}
            >
              <input
                aria-label="Message Genie"
                maxLength={500}
                value={input}
                readOnly={voice.listening}
                onChange={(e) => {
                  if (voice.notice) voice.stop()
                  setInput(e.target.value)
                }}
                placeholder={voice.listening ? 'Listening…' : 'Ask in English or Hinglish…'}
              />
              {voice.canDictate && (
                <button
                  type="button"
                  className="dictate"
                  aria-label={voice.listening ? 'Cancel dictation' : 'Dictate message'}
                  aria-pressed={voice.listening}
                  title={
                    voice.listening
                      ? 'Cancel dictation'
                      : 'Dictate a draft. Your browser may process audio online.'
                  }
                  disabled={disabled}
                  onClick={() => voice.dictate(input)}
                >
                  {voice.listening ? <Square /> : <Mic />}
                </button>
              )}
              <button
                disabled={disabled || voice.listening || !input.trim()}
                aria-label="Send message"
              >
                <ArrowUp />
              </button>
            </form>
            <div className="caption" role="status">
              <ShieldCheck />
              {voice.listening
                ? 'Listening… Tap stop to discard.'
                : voice.notice || "You review every order before it's placed."}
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
