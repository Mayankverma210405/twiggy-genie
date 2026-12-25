import { useEffect, useState } from 'react'
import { History, RefreshCw, Truck } from 'lucide-react'
import { api, feed, money, RequestError, type AccountOrder, type OrderBook } from './api'

const stages: Record<string, string> = {
  PLACED: 'Waiting for the restaurant',
  ACCEPTED: 'The restaurant accepted your order',
  PREPARING: 'The kitchen is preparing your food',
  OUT_FOR_DELIVERY: 'Your food is on the way',
  DELIVERED: 'Your food has arrived',
  CANCELLED: 'Your order was cancelled',
}
const steps = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const stamp = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZone: 'Asia/Kolkata',
})
const items = (order: AccountOrder) =>
  order.items.map((i) => i.quantity + ' × ' + i.name).join(', ')

// A snapshot is always scoped to a token. Aborted streams and delayed HTTP
// fallbacks cannot restore another account's view or undo a cancellation.
export function useOrders(token: string, latest?: string | null) {
  const [snapshot, setSnapshot] = useState<{ owner: string; book: OrderBook }>()
  const [failure, setFailure] = useState(false)
  const [revision, reload] = useState(0)
  const refresh = () => reload((x) => x + 1)
  useEffect(() => {
    setFailure(false)
    if (!token) {
      setSnapshot(undefined)
      return
    }
    const controller = new AbortController()
    const { signal } = controller
    let timer: number
    function accept(book: OrderBook) {
      if (signal.aborted) return
      setSnapshot({ owner: token, book })
      setFailure(false)
    }
    async function watch() {
      let active: boolean | undefined
      let delay = 750
      try {
        await feed(
          'orders/events',
          token,
          AbortSignal.any([signal, AbortSignal.timeout(35000)]),
          (item) => {
            if (item.type === 'orders') {
              active = item.orders.active.length > 0
              accept(item.orders)
            }
          },
        )
        if (active === undefined) throw new Error('Missing snapshot')
      } catch {
        if (signal.aborted) return
        try {
          const book = await api<OrderBook>('orders', token)
          accept(book)
          active = book.active.length > 0
          delay = 5000
        } catch (e) {
          if (signal.aborted) return
          if (e instanceof RequestError && e.status === 401) {
            setSnapshot(undefined)
            active = false
          }
          setFailure(true)
          delay = 12000
        }
      }
      if (!signal.aborted && active !== false) timer = window.setTimeout(watch, delay)
    }
    void watch()
    function resume() {
      if (!document.hidden) reload((x) => x + 1)
    }
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('online', resume)
    return () => {
      controller.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener('online', resume)
    }
  }, [token, latest, revision])
  return { book: token && snapshot?.owner === token ? snapshot.book : undefined, failure, refresh }
}

export function DeliveryNotes({ book, open }: { book: OrderBook; open: () => void }) {
  const rows = book.active.length ? book.active.slice(0, 2) : book.history.slice(0, 1)
  return (
    <div className="dispatch" role="status">
      {rows.map((row) => (
        <button
          type="button"
          className={'delivery-note ' + row.status.toLowerCase()}
          key={row.order_id}
          onClick={open}
        >
          <Truck size={18} />
          <span>
            <strong>{stages[row.status]}</strong>
            <small>
              #{row.number} · {row.restaurant} · {money(row.total)} · Simulated delivery
            </small>
          </span>
        </button>
      ))}
      {book.count > 1 && (
        <button className="orders-link" onClick={open}>
          View all orders ({book.count}) · {book.active.length} active
        </button>
      )}
    </div>
  )
}

function HistoryList({ book, token }: { book: OrderBook; token: string }) {
  const [older, append] = useState<AccountOrder[]>([])
  const [before, next] = useState(book.next_before)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  async function more() {
    if (!before || loading) return
    setLoading(true)
    setFailed(false)
    try {
      const page = await api<OrderBook>('orders?before=' + before, token)
      append((prev) => [...prev, ...page.history])
      next(page.next_before)
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }
  return (
    <details className="order-history" open={!book.active.length}>
      <summary>
        <History size={16} /> Past orders ({book.count - book.active.length})
      </summary>
      {[...book.history, ...older].map((row) => (
        <article key={row.order_id} className="order-record">
          <div className="row">
            <b>
              #{row.number} · {row.restaurant}
            </b>
            <b>{money(row.total)}</b>
          </div>
          <div>{items(row)}</div>
          <div className="row order-time">
            <time>{stamp.format(new Date(row.placed_at))} IST</time>
            <strong className={row.status.toLowerCase()}>{row.status}</strong>
          </div>
          <details>
            <summary>Order ID</summary>
            <code>{row.order_id}</code>
          </details>
        </article>
      ))}
      {failed && <p role="alert">Couldn’t load older orders. Try again.</p>}
      {before && (
        <button disabled={loading} className="outline wide" onClick={more}>
          {loading ? 'Loading…' : 'Show older orders'}
        </button>
      )}
    </details>
  )
}

export function Orders({
  token,
  book,
  refresh,
  failure,
  busy,
}: {
  token: string
  book?: OrderBook
  refresh: () => void
  failure: boolean
  busy: boolean
}) {
  const [cancelling, setCancelling] = useState('')
  const [notice, setNotice] = useState('')
  async function cancel(row: AccountOrder) {
    if (
      busy ||
      cancelling ||
      !window.confirm(
        'Cancel order #' +
          row.number +
          ' from ' +
          row.restaurant +
          ' for ' +
          money(row.total) +
          '?',
      )
    )
      return
    setCancelling(row.order_id)
    setNotice('')
    try {
      await api('orders/cancel', token, { order_id: row.order_id })
      setNotice('Order #' + row.number + ' was cancelled.')
    } catch (e) {
      setNotice(
        e instanceof RequestError && e.status === 409
          ? 'Order #' + row.number + ' can no longer be cancelled.'
          : 'Cancellation unverified. Check the status before trying again.',
      )
    } finally {
      // Always read back from the server. Never replay a cancellation.
      setCancelling('')
      refresh()
    }
  }
  if (!book?.count && !failure) return null
  return (
    <section className="card side tracking" id="orders" aria-label="Your orders">
      <div className="row">
        <h2>
          <Truck />
          Your orders <small>{book?.count}</small>
        </h2>
        <button
          aria-label="Refresh orders"
          disabled={!!cancelling}
          onClick={() => {
            setNotice('')
            refresh()
          }}
        >
          <RefreshCw />
        </button>
      </div>
      {failure && <p role="alert">Updates paused. Refresh to check delivery status.</p>}
      {notice && (
        <div role="status" className="order-notice">
          {notice}
        </div>
      )}
      {!!book?.active.length && (
        <>
          <div className="row active-total">
            <b>{book.active.length} in progress</b>
            <b>{money(book.active_total)}</b>
          </div>
          {book.active.map((row) => (
            <article key={row.order_id} className="order-record" aria-label={'Order ' + row.number}>
              <div className="row">
                <b>
                  #{row.number} · {row.restaurant}
                </b>
                <strong>{money(row.total)}</strong>
              </div>
              <div>{items(row)}</div>
              <div className="order-time">{stamp.format(new Date(row.placed_at))} IST</div>
              <div className="order-stages" aria-hidden="true">
                {steps.map((s, i) => (
                  <i key={s} className={i <= steps.indexOf(row.status) ? 'reached' : ''} />
                ))}
              </div>
              <div className="row">
                <strong className="stage">{row.status.replaceAll('_', ' ')}</strong>
                {row.can_cancel && (
                  <button
                    className="cancel-one"
                    disabled={busy || failure || !!cancelling}
                    onClick={() => void cancel(row)}
                  >
                    {cancelling === row.order_id ? 'Checking…' : 'Cancel order'}
                  </button>
                )}
              </div>
              <details>
                <summary>Order ID</summary>
                <code>{row.order_id}</code>
              </details>
            </article>
          ))}
        </>
      )}
      {!!book?.history.length && (
        <HistoryList key={book.history.map((x) => x.order_id).join()} book={book} token={token} />
      )}
    </section>
  )
}
