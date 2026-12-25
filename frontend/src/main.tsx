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
  X,
} from 'lucide-react'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import '@fontsource-variable/fraunces/wght-italic.css'
import {
  api,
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
} from './api'
import { Genie, Dish, Bag } from './Art'
import { Account } from './Account'
import { useVoice } from './useVoice'
import { Orders, DeliveryNotes, useOrders } from './Orders'
import './style.css'

const defaultCart: Cart = { items: [], total: 0 }
const suggestions = [
  ['Crispy dosa', 'Mysore Masala Dosa without gluten'],
  ['Something spicy', 'List something spicy'],
  ['Chinese food', 'Chinese food'],
]
type Entry = { question?: string; answer?: Chat; steps?: ToolStep[] }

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
function remember(next: Session | null) {
  try {
    if (next) sessionStorage.setItem(key, JSON.stringify(next))
    else sessionStorage.removeItem(key)
    return true
  } catch {
    // A browser can disable storage even when network requests work.
    try { sessionStorage.removeItem(key) } catch { /* unavailable */ }
    return false
  }
}

function restore(): Session | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) || 'null')
    if (!saved) return null
    if (typeof saved.token === 'string' && /^[A-Za-z0-9_-]{20,200}$/.test(saved.token)
        && typeof saved.name === 'string' && typeof saved.isGuest === 'boolean') {
      return { token: saved.token, name: saved.name, isGuest: saved.isGuest }
    }
  } catch { /* Invalid JSON or unavailable storage. */ }
  remember(null)
  return null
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
  const [sessionNote, setSessionNote] = useState('')
  const [input, setInput] = useState('')
  const voice = useVoice(setInput)
  const [showTrace, setShowTrace] = useState(false)
  const [partial, setPartial] = useState('')
  const [steps, setSteps] = useState<ToolStep[]>([])
  const running = steps.find((step) => step.phase === 'start')
  const scroll = useRef<HTMLDivElement>(null)
  const locked = useRef(false)
  const token = session?.token || ''
  const isDemo = !session || session.isGuest
  const pending = turn?.awaiting_confirmation
  const qty = cart.items.reduce((sum, item) => sum + item.quantity, 0)
  const oid = turn?.last_order_id
  const disabled = busy || !!problem
  const {book, failure, refresh} = useOrders(token,oid)
  function openOrders() {
    if (window.matchMedia('(max-width: 850px)').matches) setDrawer(true)
    requestAnimationFrame(() => document.getElementById('orders')?.scrollIntoView({block:'nearest'}))
  }

  function storeSession(next: Session | null) {
    setSession(next)
    setSessionNote(remember(next) ? '' : 'Storage is unavailable. This session only lasts until you reload.')
  }
  function identity(next: Session | null) {
    voice.stop()
    storeSession(next)
    setMode(null)
    setDrawer(false)
    setInput('')
    setProfile(demo)
    setTurn(null)
    setEntries([])
    setCart(defaultCart)
    setProblem('')
  }
  function fail(e: unknown, guest = isDemo) {
    if (e instanceof RequestError && e.status === 401) {
      identity(null)
      setSessionNote(guest ? 'Your demo expired. Send a new message to start a fresh demo.' : 'Your session expired. Log in to see your orders.')
      if (!guest) setMode('login')
    } else if (e instanceof RequestError && e.status === 409) {
      setProblem('This chat has changed or is still busy. Sync the latest reply before continuing.')
    } else {
      setProblem('Could not verify the last action. Sync your chat and cart before sending again.')
    }
  }
  async function sync(auth = token, guest = isDemo) {
    voice.stop()
    if (!auth) {
      setProblem('')
      setEntries([])
      return
    }
    setBusy(true)
    try {
      const [person, chat, basket] = await Promise.all([
        api<Profile>('me', auth, undefined, 15000),
        api<Chat>('chat', auth, undefined, 15000),
        api<Cart>('cart', auth, undefined, 15000),
      ])
      setProfile(person)
      setTurn(chat)
      if (problem) refresh()
      setCart(basket)
      setEntries(chat.version ? [{ answer: chat }] : [])
      setProblem('')
    } catch (e) {
      fail(e, guest)
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    if (token) void sync(token)
  }, [])
  useEffect(() => {
    scroll.current?.scrollTo({ top: scroll.current.scrollHeight })
  }, [entries, busy, problem, partial, steps, book?.count, book?.active.length])
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setDrawer(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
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
        storeSession(guest)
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
      if (/\b(?:orders?|deliveries|tracking)\b/i.test(text) && next.last_order_id === oid) refresh()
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
  const second = pending && turn?.awaiting_second_approval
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
            {sessionNote && <div role="status" className="session-note">{sessionNote}</div>}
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
            {!!book?.count && <DeliveryNotes book={book} open={openOrders} />}
            {problem && (
              <div role="alert">
                {problem}{' '}
                <button disabled={busy} onClick={() => sync()}>
                  Sync now
                </button>
                {session && <button className="clear-tab" disabled={busy} onClick={() => {
                  const warning = isDemo
                    ? 'Leave this demo? You will lose access to its cart and history. Placed orders will continue.'
                    : 'Sign out of this tab? You can log in again to recover your orders.'
                  if (window.confirm(warning)) identity(null)
                }}>Reset this tab</button>}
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
          <Orders key={token} token={token} book={book} refresh={refresh} failure={failure} busy={busy}/>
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
            void sync(auth, !name)
          }}
        />
      )}
    </>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
