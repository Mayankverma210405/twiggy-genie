import { useRef, useState, useEffect, type FormEvent } from 'react'
import { X } from 'lucide-react'
import { api, demo, diets, labels, RequestError } from './api'

type Mode = 'login' | 'signup' | 'demo'
export function Account({
  close,
  onAuth,
  initial,
}: {
  close: () => void
  onAuth: (token: string, name: string) => void
  initial: Mode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [mode, setMode] = useState(initial)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    setSaving(true)
    setError('')
    const data = new FormData(event.currentTarget)
    const username = String(data.get('username') || '')
    const credentials = { username, password: data.get('password') }
    const profile = {
      city: data.get('city'),
      diet: data.get('diet'),
      budget: Number(data.get('budget')),
      allergens: data.getAll('allergens'),
    }
    const body =
      mode === 'demo'
        ? profile
        : mode === 'login'
          ? credentials
          : { ...credentials, profile: { ...profile, address: String(data.get('address')).trim() } }
    try {
      const result = await api<{ token: string }>(mode === 'demo' ? 'eval/token' : mode, '', body)
      onAuth(result.token, username)
    } catch (e) {
      setError(
        e instanceof RequestError && e.status === 401
          ? 'Check your username and password.'
          : e instanceof RequestError && e.status === 409
            ? 'That username is taken.'
            : 'Could not start your session. Check the form and API connection.',
      )
    } finally {
      setSaving(false)
    }
  }
  const titles = { login: 'Log in', signup: 'Create account', demo: 'Try a demo' }
  return (
    <dialog
      ref={dialog}
      aria-label={titles[mode]}
      onCancel={(e) => {
        e.preventDefault()
        if (!saving) close()
      }}
    >
      <div className="row">
        <h2>{titles[mode]}</h2>
        <button disabled={saving} onClick={close} aria-label="Close">
          <X />
        </button>
      </div>
      <nav>
        {(['login', 'signup', 'demo'] as Mode[]).map((m) => (
          <button
            disabled={saving}
            key={m}
            aria-pressed={mode === m}
            onClick={() => {
              setMode(m)
              setError('')
            }}
          >
            {titles[m]}
          </button>
        ))}
      </nav>
      <form key={mode} onSubmit={submit}>
        {mode !== 'demo' && (
          <>
            <label>
              Username
              <input
                name="username"
                required
                autoComplete="username"
                pattern="[a-zA-Z0-9_]{3,40}"
                placeholder="3–40 letters, numbers or underscores"
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                required
                minLength={12}
                maxLength={128}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                placeholder="At least 12 characters"
              />
            </label>
          </>
        )}
        {mode !== 'login' && (
          <>
            {mode === 'demo' && (
              <p>Start a fresh simulated order. Your current demo session will be replaced.</p>
            )}
            <div className="pair">
              <label>
                City
                <select name="city" defaultValue={demo.city}>
                  {['Bengaluru', 'Mumbai', 'Hyderabad', 'Pune', 'Delhi', 'Chennai'].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label>
                Budget (₹)
                <input
                  type="number"
                  name="budget"
                  required
                  min={0}
                  max={2147483647}
                  defaultValue={demo.budget}
                />
              </label>
            </div>
            {mode === 'signup' && (
              <label>
                Delivery address
                <input name="address" required maxLength={300} />
              </label>
            )}
            <label>
              Diet
              <select name="diet">
                {Object.entries(diets).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
            <fieldset>
              <legend>Exclude allergens</legend>
              <div className="wrap">
                {Object.entries(labels).map(([v, l]) => (
                  <label key={v}>
                    <input type="checkbox" name="allergens" value={v} />
                    {l}
                  </label>
                ))}
              </div>
            </fieldset>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <button className="primary wide" disabled={saving}>
          {saving ? 'Please wait…' : mode === 'demo' ? 'Start demo' : titles[mode]}
        </button>
      </form>
    </dialog>
  )
}
