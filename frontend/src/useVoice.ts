import { useEffect, useRef, useState } from 'react'

// Use the small interface we need from either recognition implementation.
interface Recognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  start(): void
  abort(): void
  onresult: (event: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
}
type Recognizer = new () => Recognition
const browser = window as Window & {
  SpeechRecognition?: Recognizer
  webkitSpeechRecognition?: Recognizer
}
const Recognize = browser.SpeechRecognition || browser.webkitSpeechRecognition

const errors: Record<string, string> = {
  'not-allowed': 'Microphone permission denied. You can still type.',
  'service-not-allowed': 'Dictation is unavailable. You can still type.',
  'no-speech': 'No speech detected. Try again or type.',
  'audio-capture': 'No microphone available. You can still type.',
  network: 'The speech service is unavailable. You can still type.',
}

// The hook has no access to chat submission, order approval or authentication.
export function useVoice(setDraft: (value: string) => void) {
  const mic = useRef<Recognition | null>(null)
  const spoken = useRef<SpeechSynthesisUtterance | null>(null)
  const timeout = useRef<number | undefined>(undefined)
  const [listening, setListening] = useState(false)
  const [reading, setReading] = useState(false)
  const [notice, setNotice] = useState('')
  const canRead = Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance)

  function stop() {
    window.clearTimeout(timeout.current)
    const previous = mic.current
    mic.current = null
    if (previous) previous.abort()
    if (spoken.current) {
      spoken.current = null
      window.speechSynthesis.cancel()
    }
    setListening(false)
    setReading(false)
    setNotice('')
  }

  useEffect(() => {
    function hidden() {
      if (document.hidden) stop()
    }
    document.addEventListener('visibilitychange', hidden)
    window.addEventListener('pagehide', stop)
    return () => {
      document.removeEventListener('visibilitychange', hidden)
      window.removeEventListener('pagehide', stop)
      stop()
    }
  }, [])

  function dictate(draft: string) {
    stop()
    if (listening || !Recognize) return
    try {
      const recognition = new Recognize()
      mic.current = recognition
      recognition.lang = 'en-IN'
      recognition.continuous = false
      recognition.interimResults = false
      recognition.onresult = ({ results }) => {
        const result = results[0]
        if (mic.current !== recognition || !result?.isFinal) return
        const words = result[0].transcript.trim()
        stop()
        if (!words) return setNotice(errors['no-speech'])
        const next = [draft.trim(), words].filter(Boolean).join(' ')
        // Never truncate trailing dietary restrictions.
        if (next.length > 500)
          return setNotice('Too long. Try a shorter phrase. Your draft is unchanged.')
        setDraft(next)
        setNotice('Check the words and any restrictions before sending.')
      }
      recognition.onerror = ({ error }) => {
        if (mic.current !== recognition) return
        stop()
        setNotice(errors[error] || 'Dictation stopped. You can still type.')
      }
      recognition.onend = () => {
        if (mic.current === recognition) {
          mic.current = null
          window.clearTimeout(timeout.current)
          setListening(false)
          setNotice(errors['no-speech'])
        }
      }
      setListening(true)
      timeout.current = window.setTimeout(() => {
        if (mic.current === recognition) {
          stop()
          setNotice('Dictation timed out. Try again or type.')
        }
      }, 20000)
      recognition.start()
    } catch {
      stop()
      setNotice('Could not start dictation. You can still type.')
    }
  }

  function read(reply: string) {
    stop()
    if (reading || !canRead) return
    // Only read the public answer. Skip long order IDs and never narrate the trace.
    const text = reply
      .replace(/Order ID [0-9a-f-]{36}\.?/gi, '')
      .replace(/₹([\d,]+)/g, '$1 rupees')
      .replace(/×/g, ' times ')
      .replace(/\bmin\b/g, 'minutes')
    try {
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = 'en-IN'
      spoken.current = utterance
      utterance.onend = () => {
        if (spoken.current !== utterance) return
        spoken.current = null
        setReading(false)
      }
      utterance.onerror = () => {
        if (spoken.current !== utterance) return
        spoken.current = null
        setReading(false)
        setNotice('Read aloud is unavailable on this device.')
      }
      setReading(true)
      window.speechSynthesis.speak(utterance)
    } catch {
      stop()
      setNotice('Read aloud is unavailable on this device.')
    }
  }
  return {
    canDictate: Boolean(Recognize && window.isSecureContext),
    canRead,
    listening,
    reading,
    notice,
    stop,
    dictate,
    read,
  }
}
