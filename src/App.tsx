import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, useMotionValue, useSpring, useTransform } from 'framer-motion'
import { ArrowDown, ArrowDownLeft, ArrowLeft, ArrowRight, ArrowUpRight, BadgeCheck, Banknote, BookOpen, Check, CheckCheck, ChevronDown, ChevronRight, CircleHelp, ClipboardCheck, Clock3, FileText, Heart, Leaf, LockKeyhole, Menu, MessageCircle, Mic, Moon, Pause, Play, RotateCcw, Search, Send, ShieldCheck, Sparkles, Sprout, Sun, Volume2, X, } from './icons'
import { initialTrace, schemes, type Scheme } from './data/schemes'
import './dark-mode.css'

const ThreeScene = lazy(() => import('./components/ThreeScene'))

type Turn = { role: 'saathi' | 'you'; text: string; time: string; schemeIds?: string[]; quickReplies?: string[]; statuses?: Record<string, string>; sourceStatuses?: Record<string, string>; benefitStatuses?: Record<string, string> }
type AgentStep = { agent: string; message: string; status: string }
type Account = { id: string; username: string }
type SchemeEvidence = { data_status: 'DRAFT' | 'VERIFIED'; benefit_status: 'DRAFT' | 'VERIFIED'; document_status: 'DRAFT' | 'VERIFIED'; citations: Array<{ source_url: string; source_span?: string | null; last_verified_at?: string | null; verified_quote?: boolean }> }
type Route = 'home' | 'chat' | 'schemes' | 'plan' | 'audit'

const timeNow = () => new Intl.DateTimeFormat('en-IN', { hour: '2-digit', minute: '2-digit', hour12: true }).format(new Date())
const messageTime = (value: string) => new Intl.DateTimeFormat('en-IN', { hour: '2-digit', minute: '2-digit', hour12: true }).format(new Date(value))
const renderMessage = (text: string) => text.split(/(https?:\/\/[^\s)]+)/g).map((part, index) => /^https?:\/\//.test(part) ? <a key={index} href={part} target="_blank" rel="noreferrer">{part}</a> : part)
const starterMessages: Turn[] = [
  { role: 'saathi', text: 'Namaste. I’m Saathi — here to help you explore government schemes with clarity and care. What would you like a little help with today?', time: '09:41 AM', quickReplies: ['Help with education', 'Health and my family', 'I’m a farmer', 'Help for myself'] },
]
const initialSteps: AgentStep[] = initialTrace.map(item => ({ ...item }))
function App() {
  const [route, setRoute] = useState<Route>('home')
  const [language, setLanguage] = useState<'EN' | 'HI'>('EN')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [activeFilter, setActiveFilter] = useState('All schemes')
  const [query, setQuery] = useState('')
  const [input, setInput] = useState('')
  const [turns, setTurns] = useState<Turn[]>(starterMessages)
  const [steps, setSteps] = useState<AgentStep[]>(initialSteps)
  const [listening, setListening] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [selectedScheme, setSelectedScheme] = useState<Scheme | null>(null)
  const [expandedPlan, setExpandedPlan] = useState('')
  const [scrolled, setScrolled] = useState(false)
  const [consent, setConsent] = useState(false)
  const [notice, setNotice] = useState('')
  const [details, setDetails] = useState({ name: '', state: '', focus: '' })
  const [profileSaveConsent, setProfileSaveConsent] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const [authOpen, setAuthOpen] = useState(false)
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')
  const [authUsername, setAuthUsername] = useState('')
  const [authPassword, setAuthPassword] = useState('')
  const [authError, setAuthError] = useState('')
  const [authBusy, setAuthBusy] = useState(false)
  const [sessionId, setSessionId] = useState('')
  const [backendReady, setBackendReady] = useState(false)
  const [aiAvailable, setAiAvailable] = useState(false)
  const [schemeEvidence, setSchemeEvidence] = useState<Record<string, SchemeEvidence>>({})
  const [aiConsent, setAiConsent] = useState(false)
  const [aiNoticeDismissed, setAiNoticeDismissed] = useState(false)
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem('saathi-theme') === 'dark' || (!localStorage.getItem('saathi-theme') && window.matchMedia('(prefers-color-scheme: dark)').matches))
  const [working, setWorking] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [reminderConsentOpen, setReminderConsentOpen] = useState(false)
  const [reminderResult, setReminderResult] = useState('')
  const [auditResult, setAuditResult] = useState('')
  const scrollY = useMotionValue(0)
  const smoothY = useSpring(scrollY, { stiffness: 70, damping: 20, mass: 0.2 })
  const orbY = useTransform(smoothY, [0, 1000], [0, 140])
  const orbRotate = useTransform(smoothY, [0, 1200], [0, 18])
  const messageEnd = useRef<HTMLDivElement>(null)
  const recognitionRef = useRef<{ start: () => void; stop: () => void; onresult: ((event: unknown) => void) | null; onend: (() => void) | null; lang: string } | null>(null)

  useEffect(() => {
    const onScroll = () => { scrollY.set(window.scrollY); setScrolled(window.scrollY > 26) }
    window.addEventListener('scroll', onScroll, { passive: true }); onScroll()
    return () => window.removeEventListener('scroll', onScroll)
  }, [scrollY])

  useEffect(() => { document.documentElement.dataset.theme = darkMode ? 'dark' : 'light'; localStorage.setItem('saathi-theme', darkMode ? 'dark' : 'light') }, [darkMode])

  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [turns])

  useEffect(() => {
    return () => { recognitionRef.current?.stop() }
  }, [])

  useEffect(() => {
    let cancelled = false
    async function connect() {
      try {
        const health = await fetch('/api/health')
        if (health.ok) { const service = await health.json() as { ai_available?: boolean }; if (!cancelled) setAiAvailable(Boolean(service.ai_available)) }
        const catalog = await fetch('/api/schemes?language=en')
        if (catalog.ok) {
          const records = await catalog.json() as { schemes?: Array<{ id: string; data_status?: string; benefit_status?: string; document_status?: string; citations?: SchemeEvidence['citations'] }> }
          if (!cancelled) setSchemeEvidence(Object.fromEntries((records.schemes ?? []).map(item => [item.id, { data_status: item.data_status === 'VERIFIED' ? 'VERIFIED' : 'DRAFT', benefit_status: item.benefit_status === 'VERIFIED' ? 'VERIFIED' : 'DRAFT', document_status: item.document_status === 'VERIFIED' ? 'VERIFIED' : 'DRAFT', citations: item.citations ?? [] }])))
        }
        const identity = await fetch('/api/auth/me')
        if (!identity.ok) { sessionStorage.removeItem('saathi-session'); return }
        const identityData = await identity.json() as { user: Account }
        if (!cancelled) setAccount(identityData.user)
        const saved = sessionStorage.getItem('saathi-session')
        if (saved) {
          const state = await fetch(`/api/session/${saved}/state`)
          if (state.ok) {
            const data = await state.json() as { language?: string; consents?: { save_profile?: boolean; ai_assistance?: boolean }; messages?: Array<{ role: string; text: string; created_at: string }> }
            if (!cancelled) {
              setSessionId(saved); setBackendReady(true)
              setLanguage(data.language === 'hi' ? 'HI' : 'EN')
              setProfileSaveConsent(Boolean(data.consents?.save_profile))
              setAiConsent(Boolean(data.consents?.ai_assistance))
              if (data.messages?.length) setTurns([...starterMessages, ...data.messages.map(message => ({ role: message.role === 'user' ? 'you' as const : 'saathi' as const, text: message.text, time: messageTime(message.created_at) }))])
            }
            return
          }
        }
        const response = await fetch('/api/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ language: language.toLowerCase() }) })
        if (!response.ok) throw new Error('Session unavailable')
        const data = await response.json() as { session_id: string; language?: string }
        if (!cancelled) { setSessionId(data.session_id); setBackendReady(true); sessionStorage.setItem('saathi-session', data.session_id); setLanguage(data.language === 'hi' ? 'HI' : 'EN') }
      } catch { if (!cancelled) setBackendReady(false) }
    }
    void connect()
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    const timeout = notice ? window.setTimeout(() => setNotice(''), 3600) : undefined
    return () => window.clearTimeout(timeout)
  }, [notice])

  function navigate(target: Route) {
    if (target === 'chat' && !account) { setAuthMode('login'); setAuthOpen(true); setNotice('Create an account or sign in to save and continue your conversation.'); return }
    setRoute(target); setMobileOpen(false); window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function activateAccount(user: Account) {
    let id = sessionStorage.getItem('saathi-session') || ''
    let stateData: { language?: string; consents?: { save_profile?: boolean; ai_assistance?: boolean }; messages?: Array<{ role: string; text: string; created_at: string }> } | null = null
    if (id) {
      const restored = await fetch(`/api/session/${id}/state`)
      if (restored.ok) stateData = await restored.json()
      else id = ''
    }
    if (!id) {
      const created = await fetch('/api/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ language: language.toLowerCase() }) })
      if (!created.ok) throw new Error('Signed in, but Saathi could not open your conversation.')
      const data = await created.json() as { session_id: string; language?: string }
      id = data.session_id
      if (data.language) setLanguage(data.language === 'hi' ? 'HI' : 'EN')
      const restored = await fetch(`/api/session/${id}/state`)
      if (!restored.ok) throw new Error('Signed in, but Saathi could not restore your conversation.')
      stateData = await restored.json()
    }
    sessionStorage.setItem('saathi-session', id)
    setAccount(user)
    setSessionId(id); setBackendReady(true)
    setProfileSaveConsent(Boolean(stateData?.consents?.save_profile))
    setAiConsent(Boolean(stateData?.consents?.ai_assistance))
    if (stateData?.language) setLanguage(stateData.language === 'hi' ? 'HI' : 'EN')
    setTurns([...starterMessages, ...(stateData?.messages ?? []).map(message => ({ role: message.role === 'user' ? 'you' as const : 'saathi' as const, text: message.text, time: messageTime(message.created_at) }))])
  }

  async function submitAuth() {
    setAuthBusy(true); setAuthError('')
    try {
      const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login'
      const response = await fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: authUsername.trim(), password: authPassword }) })
      const result = await response.json() as { user?: Account; detail?: string | { message?: string } }
      if (!response.ok || !result.user) throw new Error(typeof result.detail === 'string' ? result.detail : result.detail?.message ?? 'Could not sign in. Please try again.')
      await activateAccount(result.user)
      setAuthPassword(''); setAuthOpen(false); setRoute('chat'); setNotice(`Signed in as ${result.user.username}.`)
    } catch (error) { setAuthError(error instanceof Error ? error.message : 'Could not sign in. Please try again.') }
    finally { setAuthBusy(false) }
  }

  async function signOut() {
    try {
      const response = await fetch('/api/auth/logout', { method: 'POST' })
      if (!response.ok) { setNotice('Could not safely sign out. Please try again.'); return }
    } catch { setNotice('Could not reach Saathi to sign out. Please try again.'); return }
    sessionStorage.removeItem('saathi-session')
    setAccount(null); setSessionId(''); setBackendReady(false); setTurns(starterMessages); setRoute('home'); setAuthOpen(false)
  }

  async function setAiPreference(granted: boolean) {
    if (!sessionId || !backendReady) return
    try {
      const response = await fetch(`/api/session/${sessionId}/consent`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'ai_assistance', granted }) })
      if (!response.ok) throw new Error('Could not save AI preference.')
      setAiConsent(granted)
      setAiNoticeDismissed(!granted)
      setNotice(granted ? 'AI replies enabled. Your recent chat messages may be sent to the configured AI provider.' : 'Rules-based replies will continue.')
    } catch { setNotice('Could not save your AI preference. Please try again.') }
  }

  async function askSaathi(text: string) {
    const clean = text.trim()
    if (!clean || working) return
    if (!account) { setAuthOpen(true); setNotice('Create an account or sign in to start a saved conversation.'); return }
    if (!backendReady || !sessionId) { setNotice('Saathi is still connecting. Please try again in a moment.'); return }
    setWorking(true)
    setTurns(prev => [...prev, { role: 'you', text: clean, time: timeNow() }])
    setInput('')
    try {
      const response = await fetch(`/api/session/${sessionId}/message`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: clean }) })
      if (!response.ok) throw new Error('The conversation could not be saved.')
      const data = await response.json() as { reply: string; language: string; mode: 'ai' | 'rules'; schemes: Array<{ id: string; source_status?: string; benefit_status?: string }>; results: Array<{ scheme_id: string; status: string; missing_fields: string[]; explanation: string }>; trace: AgentStep[]; next_question: string | null }
      setLanguage(data.language === 'hi' ? 'HI' : 'EN')
      setSteps(data.trace)
      if (data.mode === 'rules' && aiConsent && aiAvailable) setNotice('AI is unavailable or this session reached its daily AI limit; Saathi used its rules-based reply.')
      setTurns(prev => [...prev, { role: 'saathi', text: data.reply, time: timeNow(), schemeIds: data.schemes.map(s => s.id), sourceStatuses: Object.fromEntries(data.schemes.map(s => [s.id, s.source_status ?? 'needs_review'])), benefitStatuses: Object.fromEntries(data.schemes.map(s => [s.id, s.benefit_status ?? 'DRAFT'])), statuses: Object.fromEntries(data.results.map(result => [result.scheme_id, result.status])), quickReplies: data.next_question ? undefined : ['Show me a plan', 'What documents are needed?', 'Ask me a question'] }])
    } catch { setTurns(prev => [...prev, { role: 'saathi', text: 'I could not reach Saathi just now. Please try again in a moment.', time: timeNow() }]); setNotice('Could not connect to the Saathi demo service. Please try again.') }
    finally { setWorking(false) }
  }

  function toggleMic() {
    if (listening) { recognitionRef.current?.stop(); setListening(false); return }
    const Speech = (window as unknown as { SpeechRecognition?: new () => typeof recognitionRef.current; webkitSpeechRecognition?: new () => typeof recognitionRef.current }).SpeechRecognition
      ?? (window as unknown as { webkitSpeechRecognition?: new () => typeof recognitionRef.current }).webkitSpeechRecognition
    if (!Speech) { setNotice('Voice input isn’t available in this browser. You can still type your message.'); return }
    const recognition = new Speech()!
    recognition.lang = language === 'HI' ? 'hi-IN' : 'en-IN'
    recognition.onresult = (event: unknown) => {
      const e = event as { results: ArrayLike<ArrayLike<{ transcript: string }>> }
      const text = e.results?.[0]?.[0]?.transcript
      if (text) setInput(prev => prev ? `${prev} ${text}` : text)
    }
    recognition.onend = () => { setListening(false); recognitionRef.current = null }
    recognitionRef.current = recognition; setListening(true)
    try { recognition.start() } catch { setListening(false); setNotice('Microphone access needs to be allowed in your browser settings.') }
  }

  async function speakReply(text: string) {
    if (!('speechSynthesis' in window)) { setNotice('Voice playback isn’t available in this browser.'); return }
    if (playing) { window.speechSynthesis.cancel(); setPlaying(false); return }
    window.speechSynthesis.cancel(); const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = language === 'HI' ? 'hi-IN' : 'en-IN'; utterance.onend = () => setPlaying(false)
    utterance.onerror = () => setPlaying(false); setPlaying(true); window.speechSynthesis.speak(utterance)
  }

  const visibleSchemes = schemes.filter(scheme => {
    const matchesQuery = `${scheme.name} ${scheme.category} ${scheme.short}`.toLowerCase().includes(query.toLowerCase())
    const matchesFilter = activeFilter === 'All schemes' || scheme.category.toLowerCase().includes(activeFilter.toLowerCase()) || scheme.level.toLowerCase().includes(activeFilter.toLowerCase())
    return matchesQuery && matchesFilter
  })

  async function sendProfile() {
    const parts = [details.name && `My name is ${details.name}`, details.state && `I live in ${details.state}`, details.focus && `I am looking for help with ${details.focus}`].filter(Boolean).join('. ')
    if (!account) { setProfileOpen(false); setAuthOpen(true); setNotice('Sign in to save and continue your conversation.'); return }
    if (!sessionId || !backendReady) { setNotice('Saathi is still connecting. Please try again in a moment.'); return }
    try {
      const response = await fetch(`/api/session/${sessionId}/consent`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'save_profile', granted: profileSaveConsent }) })
      if (!response.ok) throw new Error('Consent could not be saved')
    } catch { setNotice('Could not save your profile preference. Please try again.'); return }
    setProfileOpen(false); navigate('chat'); if (parts) window.setTimeout(() => askSaathi(parts), 180)
  }

  async function createDemoReminder() {
    if (!account) { setAuthOpen(true); setNotice('Sign in to save a reminder to your account.'); return }
    if (!sessionId) { setNotice('Start a conversation before saving a reminder.'); return }
    try {
      const consent = await fetch(`/api/session/${sessionId}/consent`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'create_reminder', granted: true }) })
      if (!consent.ok) throw new Error('Reminder consent could not be saved.')
      const response = await fetch(`/api/session/${sessionId}/reminders`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: 'Check scheme documents with a local e-Mitra or CSC', when: 'in 7 days' }) })
      if (!response.ok) throw new Error('Reminder not saved')
      const data = await response.json() as { verified: string; status: string }
      setReminderResult(data.verified === 'true' ? 'Your demo reminder was saved and checked. No notification is sent.' : 'The reminder needs a check.')
      setReminderConsentOpen(false)
    } catch { setNotice('The Saathi demo service could not save this reminder. Please try again.') }
  }

  async function verifyAuditLog() {
    if (!account) { setAuthOpen(true); setNotice('Sign in to verify your conversation audit chain.'); return }
    if (!sessionId) { setAuditResult('Start a conversation to create an audit log.'); return }
    try {
      const response = await fetch(`/api/audit/verify/${sessionId}`)
      const data = await response.json() as { valid: boolean; checked: number; message?: string; reason?: string }
      setAuditResult(data.valid ? `${data.message} ${data.checked} entries checked.` : `Audit check failed: ${data.reason ?? 'chain mismatch'}`)
    } catch { setAuditResult('Could not reach the audit service.') }
  }

  const heroSection = <motion.section className="hero" initial="hidden" animate="visible" variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.11 } } }}>
    <div className="hero-text">
      <motion.div className="eyebrow" variants={rise}><span className="eyebrow-spark"><Sparkles size={13} /></span> SUPPORT THAT MEETS YOU WHERE YOU ARE</motion.div>
      <motion.h1 variants={rise}>You deserve<br />to know <em>what’s</em><br /><em>out there.</em></motion.h1>
      <motion.p className="hero-description" variants={rise}>Government support can feel hard to find. Start a conversation, tell us a little about yourself, and we’ll help you understand what might be available.</motion.p>
      <motion.div className="hero-actions" variants={rise}>
        <button className="button button-primary hero-cta" onClick={() => navigate('chat')}>Let’s find your benefits <ArrowRight size={15} /></button>
        <button className="text-link" onClick={() => { navigate('schemes'); setActiveFilter('All schemes') }}>Explore the sample directory <ArrowDownLeft size={14} /></button>
      </motion.div>
      <motion.div className="hero-trust" variants={rise}><div className="trust-icons"><span><LockKeyhole size={13} /></span><span><ShieldCheck size={13} /></span><span><Heart size={13} /></span></div><span>Share only what feels comfortable</span><span className="trust-divider" /><span>Free to explore</span></motion.div>
    </div>
    <motion.div className="hero-art-wrap" style={{ y: orbY, rotate: orbRotate }}>
      <div className="hero-orbit orbit-one" /><div className="hero-orbit orbit-two" />
      <div className="hero-art"><Suspense fallback={<div className="hero-art-fallback" aria-hidden="true" />}><ThreeScene /></Suspense></div>
      <motion.div className="art-note art-note-a" animate={{ y: [0, -7, 0], rotate: [-2, -1, -2] }} transition={{ duration: 5.4, repeat: Infinity, ease: 'easeInOut' }}><span className="note-icon note-green"><Check size={14} /></span><span><b>Good to know</b><small>Clear answers, in your language</small></span></motion.div>
      <motion.div className="art-note art-note-b" animate={{ y: [0, 7, 0], rotate: [1.5, 2.5, 1.5] }} transition={{ duration: 6.2, repeat: Infinity, ease: 'easeInOut' }}><span className="note-icon note-gold"><FileText size={14} /></span><span><b>One small step</b><small>Start with a simple conversation</small></span></motion.div>
      <div className="art-stamp"><span>SAATHI</span><span>साथी</span></div>
    </motion.div>
    <motion.div className="hero-index" variants={rise}><span>01 / 04</span><span>HERE FOR YOUR NEXT STEP</span></motion.div>
  </motion.section>

  return <div className="app-shell">
    <header className={`site-header ${scrolled ? 'is-scrolled' : ''}`}>
      <a className="brand" href="#home" onClick={e => { e.preventDefault(); navigate('home') }} aria-label="Saathi home"><span className="brand-mark"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M23.7 39.1s-15.4-8.5-15.4-20.3a8.4 8.4 0 0 1 15.4-4.6 8.4 8.4 0 0 1 15.9 4.1c0 12.2-15.9 20.8-15.9 20.8Z" fill="currentColor" opacity=".13"/><path d="M24 36.8S10.6 29.4 10.6 19a7.1 7.1 0 0 1 13.4-3.5A7.1 7.1 0 0 1 37.4 19C37.4 29.4 24 36.8 24 36.8Z" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><path d="M15 25.8h5l2.3-4 4 8.2 2.5-4.2H33" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></span><span className="brand-name">saathi<span className="brand-period">.</span><small>YOUR BENEFITS, MADE CLEAR</small></span></a>
      <nav className="desktop-nav" aria-label="Main navigation"><button className={route === 'home' ? 'nav-active' : ''} onClick={() => navigate('home')}>Home</button><button className={route === 'schemes' ? 'nav-active' : ''} onClick={() => navigate('schemes')}>Explore schemes</button><button className={route === 'plan' ? 'nav-active' : ''} onClick={() => navigate('plan')}>Your next steps</button><button className={route === 'audit' ? 'nav-active' : ''} onClick={() => navigate('audit')}>How it works</button></nav>
      <div className="header-actions"><button className="language-switch" onClick={() => setLanguage(language === 'EN' ? 'HI' : 'EN')} aria-label="Change voice language">{language === 'EN' ? 'अ' : 'EN'}<span>{language === 'EN' ? 'हिंदी' : 'English'}</span><ChevronDown size={12} /></button><button className="theme-toggle" onClick={() => setDarkMode(value => !value)} aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'} title={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}>{darkMode ? <Sun size={16} /> : <Moon size={16} />}</button><button className="button button-outline account-cta" onClick={() => { setAuthError(''); setAuthOpen(true) }}>{account?.username ?? 'Sign in'}</button><button className="button button-dark header-cta" onClick={() => navigate('chat')}>Talk to Saathi <ArrowUpRight size={14} /></button><button className="menu-toggle" onClick={() => setMobileOpen(v => !v)} aria-label="Toggle navigation">{mobileOpen ? <X /> : <Menu />}</button></div>
    </header>

    <AnimatePresence>{mobileOpen && <motion.div className="mobile-nav" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{[['Home', 'home'], ['Explore schemes', 'schemes'], ['Your next steps', 'plan'], ['How it works', 'audit']].map(([title, page]) => <button key={page} onClick={() => navigate(page as Route)}>{title}<ArrowRight size={14} /></button>)}</motion.div>}</AnimatePresence>

    <AnimatePresence mode="wait">
      {route === 'home' && <motion.main key="home" className="page-content home-page" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
        {heroSection}
        <section className="trust-strip"><div className="trust-strip-label">MADE FOR REAL LIFE</div><div className="trust-item"><span className="trust-item-icon"><MessageCircle size={16} /></span><span><b>A conversation, not a form</b><small>Start wherever feels comfortable</small></span></div><span className="strip-divider" /><div className="trust-item"><span className="trust-item-icon"><BookOpen size={16} /></span><span><b>Answers you can understand</b><small>Built around your everyday needs</small></span></div><span className="strip-divider" /><div className="trust-item"><span className="trust-item-icon"><ShieldCheck size={16} /></span><span><b>Sources always in view</b><small>See where every detail comes from</small></span></div></section>
        <section className="intro-section reveal-section"><div className="section-index"><span>01</span><span className="index-line" />A MORE HUMAN START</div><div className="intro-layout"><div><p className="section-kicker">IT STARTS WITH YOU</p><h2>Not another form.<br /><em>A helping hand.</em></h2></div><div className="intro-right"><p className="intro-body">The right support can make a real difference. Yet finding out what exists — and where to begin — can feel like a lot. Saathi helps you take that first step, at your pace, with a real person’s needs in mind.</p><button className="text-link dark-link" onClick={() => navigate('audit')}>Get to know Saathi <ArrowRight size={14} /></button></div></div><div className="values-grid">{[{ n: '01', icon: <MessageCircle size={18} />, title: 'Talk, don’t tick boxes.', body: 'Tell us what’s on your mind, in Hindi or English. There’s no long application form at the start.', tint: 'mint' }, { n: '02', icon: <BadgeCheck size={18} />, title: 'See the reason behind it.', body: 'Learn what scheme information says, what we still need to check, and where each detail came from.', tint: 'lav' }, { n: '03', icon: <Sprout size={18} />, title: 'Take one step at a time.', body: 'Get an understandable idea of the paperwork and next steps to explore in person.', tint: 'peach' }].map((v, i) => <motion.article className="value-card" key={v.n} initial="hidden" whileInView="visible" viewport={{ once: true, amount: .2 }} variants={rise} transition={{ delay: i * .1 }}><span className="value-number">{v.n} <span className={`value-icon ${v.tint}`}>{v.icon}</span></span><h3>{v.title}</h3><p>{v.body}</p><span className="value-arrow"><ArrowUpRight size={16} /></span></motion.article>)}</div></section>
        <section className="featured-section reveal-section"><div className="section-index"><span>02</span><span className="index-line" />A PLACE TO START</div><div className="featured-heading"><div><p className="section-kicker">THERE’S MORE SUPPORT OUT THERE THAN YOU MIGHT THINK</p><h2>Little doors.<br /><em>Big possibilities.</em></h2></div><button className="text-link dark-link" onClick={() => navigate('schemes')}>Explore the scheme directory <ArrowRight size={14} /></button></div><div className="featured-cards">{schemes.slice(0, 3).map((s, i) => <SchemeCard key={s.id} scheme={s} index={i} onClick={setSelectedScheme} compact dataStatus={schemeEvidence[s.id]?.data_status ?? 'DRAFT'} benefitStatus={schemeEvidence[s.id]?.benefit_status ?? 'DRAFT'} />)}</div><div className="featured-foot"><span><span className="foot-dot" />An invitation to explore, not an eligibility decision.</span><button onClick={() => navigate('schemes')}>See all sample schemes <ArrowRight size={13} /></button></div></section>
        <section className="conversation-cta"><div className="cta-orb cta-orb-one" /><div className="cta-orb cta-orb-two" /><div className="cta-content"><div className="cta-eyebrow"><span /><span>WE’RE HERE WHEN YOU’RE READY</span></div><h2>One question can<br /><em>change a lot.</em></h2><p>Tell us what you’re looking for. We’ll help you work out where to begin.</p><button className="button button-dark" onClick={() => navigate('chat')}>Start a conversation <ArrowRight size={15} /></button></div><div className="cta-note"><Heart size={16} /><span>Take it at your own pace.<br />There’s no wrong place to start.</span></div><div className="cta-bottom">SAATHI <span>·</span> साथी <span>·</span> WITH YOU, ONE STEP AT A TIME</div></section>
        <Footer setRoute={navigate} setProfileOpen={setProfileOpen} />
      </motion.main>}

      {route === 'chat' && <motion.main key="chat" className="app-main page-content chat-page" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}>
        <div className="workspace-heading"><div><button className="back-link" onClick={() => navigate('home')}><ArrowLeft size={14} /> Back home</button><div className="workspace-overline"><span className="online-dot" /> YOUR DEMO CONVERSATION</div><h1>Let’s find <em>a starting point.</em></h1><p>A gentle conversation about what matters to you. Share only what you feel comfortable sharing.</p></div><div className="chat-private-note"><LockKeyhole size={16} /> {backendReady ? 'Messages are stored in the hosted demo database.' : 'Connecting to Saathi’s demo service…'}</div></div>
        <div className="conversation-layout"><div className="chat-panel"><div className="chat-panel-top"><div className="saathi-avatar"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M24 36S11 29 11 19a7 7 0 0 1 13-3 7 7 0 0 1 13 3c0 10-13 17-13 17Z" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"/><path d="M16 26h5l2-4 4 8 2-4h4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg></div><span><b>Saathi</b><small>Here to help you explore · <span className="online-dot" /> {backendReady ? (aiConsent && aiAvailable ? 'AI assistant enabled · rules checked' : 'Rules-based assistant · private by default') : 'Connecting…'}</small></span><button className="lang-pill" aria-label="Change voice language" onClick={() => setLanguage(v => v === 'EN' ? 'HI' : 'EN')}>{language === 'EN' ? 'EN · हिंदी' : 'हिंदी · EN'}<ChevronDown size={12} /></button></div><div className="chat-safety"><ShieldCheck size={14} /><span>We won’t promise approval. Messages are stored with this demo session. No application is submitted to a government service.</span></div>{aiConsent && aiAvailable && <div className="ai-consent ai-enabled"><div><b>AI replies are enabled.</b><p>Recent chat messages may be sent to the configured AI provider. Eligibility still comes from Saathi’s rules.</p></div><button className="ai-dismiss" onClick={() => void setAiPreference(false)}>Turn off AI</button></div>}{aiAvailable && !aiConsent && !aiNoticeDismissed && <div className="ai-consent"><div><b>Try AI assisted replies?</b><p>Your recent chat messages will be sent to the configured AI provider to draft replies. Eligibility still comes from Saathi’s rules. You can keep rules only.</p></div><button className="button button-primary" onClick={() => void setAiPreference(true)}>Enable AI</button><button className="ai-dismiss" onClick={() => void setAiPreference(false)}>Not now</button></div>}<div className="chat-messages">{turns.map((turn, i) => <div className={`message-row ${turn.role === 'you' ? 'mine' : ''}`} key={`${turn.time}-${i}`}><div className={`message-avatar ${turn.role === 'you' ? 'you-avatar' : ''}`}>{turn.role === 'you' ? 'Y' : <Heart size={12} />}</div><div className="message-content"><div className="message-speaker">{turn.role === 'you' ? 'YOU' : 'SAATHI'} <span>· {turn.time}</span></div><div className={`message-bubble ${turn.role === 'you' ? 'user-bubble' : ''}`}>{renderMessage(turn.text)}</div>{turn.schemeIds && <div className="message-schemes">{turn.schemeIds.map(id => { const scheme = schemes.find(s => s.id === id); if (!scheme) return null; return <button className="message-scheme-card" key={id} onClick={() => setSelectedScheme(scheme)}><span className={`scheme-mini-icon ${scheme.colour}`}>{iconForScheme(scheme.category)}</span><span className="message-scheme-info"><small>{scheme.category} · SAMPLE DIRECTORY</small><b>{scheme.name}</b><span>{turn.sourceStatuses?.[id] === 'reviewed' ? `${scheme.amount} · ${scheme.cadence}` : 'Details need source review'}</span><span className="status-chip">{turn.statuses?.[id] ?? "UNKNOWN"} · preliminary</span><small className="status-chip">{turn.sourceStatuses?.[id] === 'reviewed' ? 'RULE QUOTES REVIEWED' : 'SOURCE REVIEW NEEDED'}</small></span><ArrowUpRight size={14} /></button> })}<p className="result-disclaimer"><CircleHelp size={12} /> These are starting points only. Eligibility depends on verified rules and details not yet discussed.</p></div>}{turn.quickReplies && <div className="quick-replies">{turn.quickReplies.map(reply => <button key={reply} onClick={() => void askSaathi(reply)}>{reply}<ArrowUpRight size={12} /></button>)}</div>}{turn.role === 'saathi' && <button className="listen-link" onClick={() => speakReply(turn.text)}>{playing ? <Pause size={12} /> : <Volume2 size={12} />}{playing ? 'Stop audio' : 'Listen to this reply'}</button>}</div></div>)}{working && <div className="message-row"><div className="message-avatar"><Heart size={12} /></div><div className="message-content"><div className="message-speaker">SAATHI · WORKING</div><div className="message-bubble">Checking scheme rules and sources…</div></div></div>}<div ref={messageEnd} /></div><div className="composer"><div className="composer-hint">Say as much or as little as you like.</div><form onSubmit={e => { e.preventDefault(); void askSaathi(input) }}><button type="button" className={`mic-button ${listening ? 'mic-live' : ''}`} onClick={toggleMic} title={listening ? 'Stop listening' : 'Speak your message'}><Mic size={17} /></button><input value={input} onChange={e => setInput(e.target.value)} placeholder={language === 'HI' ? 'यहाँ लिखें या बोलें…' : 'Write a message…'} aria-label="Write a message" /><button className="send-button" type="submit" disabled={!input.trim() || working} aria-label="Send message"><Send size={16} /></button></form><div className="composer-foot"><span><ShieldCheck size={12} /> Hindi and English · stored with this demo session</span><span>{listening ? 'Listening…' : `${input.length}/500`}</span></div></div></div>
          <aside className="agent-panel"><div className="agent-panel-heading"><div><span className="eyebrow-small">BEHIND THE CONVERSATION</span><h2>Saathi, step by step</h2></div><span className="trace-live" title="Shows deterministic checks and optional, consented read-only AI tools.">{aiConsent && aiAvailable ? 'AI + RULES' : 'RULES'}</span></div><p className="agent-panel-copy">See how the conversation becomes a clear next step.</p><div className="agent-timeline">{steps.map((step, i) => <div className={`agent-event ${step.status}`} key={`${step.agent}-${i}`}><div className="agent-marker">{step.status === 'done' ? <Check size={12} /> : step.status === 'review' ? <CircleHelp size={12} /> : <span />}</div><div className="agent-event-content"><div className="agent-event-title">{step.agent}<span>{step.status === 'done' ? 'COMPLETE' : step.status === 'review' ? 'CHECK NEEDED' : 'WAITING'}</span></div><p>{step.message}</p></div></div>)}</div><div className="agent-panel-rule"><ShieldCheck size={15} /><span><b>A small but important promise</b>Eligibility is based on clear rules, never a guess made in conversation.</span></div><button className="audit-link" onClick={() => navigate('audit')}>How this process works <ArrowRight size={13} /></button></aside></div>
        <div className="chat-afterword"><span><Sparkles size={15} /> A STEADY FIRST STEP</span><span>Messages are stored in the hosted demo database. No government application is submitted.</span></div><Footer setRoute={navigate} setProfileOpen={setProfileOpen} /></motion.main>}

      {route === 'schemes' && <motion.main key="schemes" className="page-content directory-page" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}><div className="directory-heading"><button className="back-link" onClick={() => navigate('home')}><ArrowLeft size={14} /> Back home</button><div className="section-index"><span>01</span><span className="index-line" />A WINDOW INTO WHAT’S OUT THERE</div><div className="directory-heading-row"><div><p className="section-kicker">A GENTLE PLACE TO START LOOKING</p><h1>A world of support,<br /><em>one step at a time.</em></h1><p className="directory-description">Browse a few examples. These are signposts, not a complete list or a check of your eligibility. We’ll take it from here together.</p></div><div className="directory-counter"><span>08</span><small>SAMPLE SCHEMES<br />ACROSS INDIA</small></div></div></div><div className="directory-tools"><div className="filter-list">{['All schemes', 'Healthcare', 'Education', 'Social security', 'Rajasthan'].map(filter => <button key={filter} className={activeFilter === filter ? 'filter-active' : ''} onClick={() => setActiveFilter(filter)}>{filter}</button>)}</div><label className="search-box"><Search size={16} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="A word, a need, a scheme…" aria-label="Search schemes" />{query && <button onClick={() => setQuery('')} aria-label="Clear search"><X size={13} /></button>}</label></div><div className="directory-grid">{visibleSchemes.length ? visibleSchemes.map((scheme, i) => <SchemeCard key={scheme.id} scheme={scheme} index={i} onClick={setSelectedScheme} dataStatus={schemeEvidence[scheme.id]?.data_status ?? 'DRAFT'} benefitStatus={schemeEvidence[scheme.id]?.benefit_status ?? 'DRAFT'} />) : <div className="directory-empty"><Search size={22} /><p>No matches just yet.</p><button onClick={() => { setQuery(''); setActiveFilter('All schemes') }}>Browse all sample schemes</button></div>}</div><div className="directory-footnote"><ShieldCheck size={15} />We’ve linked to scheme and government information to help you explore. We haven’t checked whether these details are current or apply to you. Please confirm on the official source.</div><section className="directory-bottom-cta"><span>NOT SURE WHERE TO START?</span><h2>You don’t have to figure it out alone.</h2><button className="button button-dark" onClick={() => navigate('chat')}>Talk it through with Saathi <ArrowRight size={14} /></button></section><Footer setRoute={navigate} setProfileOpen={setProfileOpen} /></motion.main>}

      {route === 'plan' && <motion.main key="plan" className="page-content plan-page" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}><div className="plan-heading"><button className="back-link" onClick={() => navigate('home')}><ArrowLeft size={14} /> Back home</button><div className="section-index"><span>03</span><span className="index-line" />YOUR VERY OWN PLACE TO BEGIN</div><div className="plan-title-row"><div><p className="section-kicker">NOT A FORM. JUST A FIRST LOOK.</p><h1>Your next steps,<br /><em>at your own pace.</em></h1><p>We can get to know your situation a little better whenever you’re ready. Here’s what a thoughtful plan might look like.</p></div><div className="plan-illustration"><div className="plan-illustration-disc"><ClipboardCheck size={36} strokeWidth={1.2} /></div><div className="plan-orbit-mark"><Check size={11} /></div></div></div></div><div className="plan-disclaimer"><CircleHelp size={16} /><span><b>A sample plan, not a personal checklist</b>This generic guide doesn’t reflect details about you or confirm eligibility. Official requirements depend on your situation and the specific scheme.</span><button onClick={() => navigate('chat')}>Make it yours <ArrowRight size={13} /></button></div><div className="plan-route">{[{ n: '01', title: 'Tell us a little about what you need.', text: 'Share your situation in your own words. You choose what feels right to share.', icon: <MessageCircle size={19} />, detail: 'A helpful place to start might be your state, your household, or what you’re looking for support with. Sensitive details are completely up to you.' }, { n: '02', title: 'We’ll look into the possibilities together.', text: 'Relevant scheme information and its official source, clearly in view.', icon: <Search size={19} />, detail: 'We can show source links, note where information needs checking, and explain what remains unknown. A conversation by itself does not verify current scheme rules.' }, { n: '03', title: 'Get a sense of documents and the path ahead.', text: 'An early look at what is commonly needed and where to get support.', icon: <FileText size={19} />, detail: 'Document requirements can differ. This view is for orientation; your official scheme page or a government service centre is the place to confirm specific requirements.' }, { n: '04', title: 'Choose your next step, and take it when you’re ready.', text: 'Keep exploring, speak with your e-Mitra / CSC, or come back to Saathi.', icon: <Sprout size={19} />, detail: 'Saathi doesn’t submit applications. A local service centre or the scheme department can give you help with applying and check your documents.' }].map((step, i) => <motion.div className={`plan-step ${expandedPlan === step.n ? 'expanded' : ''}`} key={step.n} initial="hidden" whileInView="visible" viewport={{ once: true, amount: .24 }} variants={rise} transition={{ delay: i * .07 }}><div className="plan-step-num">{step.n}</div><div className="plan-step-card"><button className="plan-step-toggle" onClick={() => setExpandedPlan(expandedPlan === step.n ? '' : step.n)} aria-expanded={expandedPlan === step.n}><span className={`plan-step-icon plan-icon-${i}`}>{step.icon}</span><span className="plan-step-copy"><b>{step.title}</b><span>{step.text}</span></span><ChevronDown size={17} className="plan-chevron" /></button><AnimatePresence>{expandedPlan === step.n && <motion.div className="plan-step-detail" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{step.detail}</motion.div>}</AnimatePresence></div><div className="plan-connector"><span /></div></motion.div>)}</div><div className="reminder-prompt"><span>Want a gentle follow-up?</span><button className="text-link dark-link" onClick={() => setReminderConsentOpen(true)}>Save a demo reminder <ArrowRight size={13} /></button>{reminderResult && <small>{reminderResult}</small>}</div><div className="plan-bottom"><p>For advice or help applying, speak to a local e-Mitra, Common Service Centre, or the relevant department.</p><button className="button button-primary" onClick={() => navigate('chat')}>Start with a conversation <ArrowRight size={14} /></button></div><Footer setRoute={navigate} setProfileOpen={setProfileOpen} /></motion.main>}

      {route === 'audit' && <motion.main key="audit" className="page-content about-page" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}><div className="about-heading"><button className="back-link" onClick={() => navigate('home')}><ArrowLeft size={14} /> Back home</button><div className="section-index"><span>04</span><span className="index-line" />GOOD HELP SHOULD BE EASY TO TRUST</div><div className="about-title-row"><div><p className="section-kicker">PLAIN ANSWERS. CLEAR SOURCES. YOUR CHOICE.</p><h1>Here’s what Saathi<br /><em>believes in.</em></h1><p className="about-lead">Understanding government support shouldn’t take an expert. It should start with a conversation that respects your time, your language and your choices.</p></div><div className="about-heart-mark"><span><Heart size={42} strokeWidth={1.1} /></span><small>साथी<br />BY YOUR SIDE</small></div></div></div><div className="principles-layout"><aside className="principles-aside"><span className="eyebrow-small">THE PROMISE BEHIND THE PRODUCT</span><p>A calmer, clearer way to understand where to begin.</p><span className="principles-aside-num">01—05</span></aside><div className="principles-list">{[{ icon: <BadgeCheck />, title: 'Clarity before confidence.', text: 'Scheme rules decide eligibility, not a conversation. If something hasn’t been established, we say it’s unknown.' }, { icon: <BookOpen />, title: 'Every claim deserves a source.', text: 'Government portals and official scheme information are where to confirm current eligibility, requirements and benefits.' }, { icon: <Heart />, title: 'Your answers belong to you.', text: 'Share what you’re comfortable sharing. Sensitive details are never a test of whether you deserve help.' }, { icon: <ClipboardCheck />, title: 'Small steps are real progress.', text: 'A list of possible documents is a useful beginning — and a reason to ask before making a trip.' }, { icon: <LockKeyhole />, title: 'Nothing happens without you.', text: 'A scheme application is a decision for you, with help from the relevant authority or assisted service centre.' }].map((item, i) => <motion.article className="principle" key={item.title} initial="hidden" whileInView="visible" viewport={{ once: true, amount: .25 }} variants={rise}><span className="principle-num">0{i + 1}</span><span className={`principle-icon principle-${i}`}>{item.icon}</span><div><h3>{item.title}</h3><p>{item.text}</p></div><span className="principle-end"><Check size={13} /></span></motion.article>)}</div></div><section className="honesty-box"><span className="honesty-icon"><CircleHelp size={17} /></span><div><b>An honest note about this demo</b><p>You’re using a frontend demonstration. This hosted demo supports username accounts and stores messages and, with your consent, structured facts in its database. Messages are stored per account; avoid sensitive details. Account recovery is not available yet. It evaluates seed rules and records a tamper-evident audit chain. Source freshness is not checked live, and official eligibility decisions and submissions remain with the relevant department.</p></div></section><div className="audit-action"><button className="button button-primary" onClick={() => void verifyAuditLog()}><ShieldCheck size={14} />Verify session audit chain</button>{auditResult && <span role="status">{auditResult}</span>}</div><section className="about-cta"><p className="section-kicker">KINDNESS CAN BE PRACTICAL, TOO.</p><h2>A little less worry.<br /><em>A much clearer way.</em></h2><button className="button button-primary" onClick={() => navigate('chat')}>Take the first step <ArrowRight size={14} /></button></section><Footer setRoute={navigate} setProfileOpen={setProfileOpen} /></motion.main>}
    </AnimatePresence>

    <AnimatePresence>{selectedScheme && <SchemeModal scheme={selectedScheme} dataStatus={schemeEvidence[selectedScheme.id]?.data_status ?? 'DRAFT'} citations={schemeEvidence[selectedScheme.id]?.citations ?? []} benefitStatus={schemeEvidence[selectedScheme.id]?.benefit_status ?? 'DRAFT'} documentStatus={schemeEvidence[selectedScheme.id]?.document_status ?? 'DRAFT'} onClose={() => setSelectedScheme(null)} onExplore={() => { setSelectedScheme(null); navigate('chat'); setTimeout(() => askSaathi(`Tell me about ${selectedScheme.name}`), 150) }} />}</AnimatePresence>
    <AnimatePresence>{authOpen && <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setAuthOpen(false)}><motion.div className="profile-modal auth-modal" initial={{ y: 22, scale: .98 }} animate={{ y: 0, scale: 1 }} exit={{ y: 18 }} onClick={e => e.stopPropagation()}><button className="modal-close" onClick={() => setAuthOpen(false)} aria-label="Close"><X size={17} /></button><div className="workspace-overline"><span className="online-dot" /> YOUR SAATHI ACCOUNT</div>{account ? <><h2>Welcome, {account.username}.</h2><p>Your conversation is saved to this account, so you can return on another device.</p><button className="button button-primary profile-submit" onClick={() => void signOut()}>Sign out</button></> : <><h2>{authMode === 'register' ? 'Create your account.' : 'Welcome back.'}</h2><p>Use a username and password to keep your conversation with you across devices. No email is needed.</p><form onSubmit={e => { e.preventDefault(); void submitAuth() }}><label>Username<input value={authUsername} onChange={e => setAuthUsername(e.target.value)} autoComplete="username" minLength={3} maxLength={30} pattern="[A-Za-z0-9_.-]+" required placeholder="Choose a username" /></label><label>Password<input type="password" value={authPassword} onChange={e => setAuthPassword(e.target.value)} autoComplete={authMode === 'register' ? 'new-password' : 'current-password'} minLength={authMode === 'register' ? 12 : 1} maxLength={128} required placeholder={authMode === 'register' ? 'At least 12 characters' : 'Your password'} /></label>{authError && <small className="auth-error" role="alert">{authError}</small>}<button className="button button-primary profile-submit" type="submit" disabled={authBusy}>{authBusy ? 'Please wait…' : authMode === 'register' ? 'Create account' : 'Sign in'} <ArrowRight size={14} /></button></form><button className="text-link dark-link auth-toggle" onClick={() => { setAuthError(''); setAuthMode(authMode === 'login' ? 'register' : 'login') }}>{authMode === 'login' ? 'New to Saathi? Create an account' : 'Already have an account? Sign in'}</button><small className="profile-note"><LockKeyhole size={12} /> Passwords are stored as salted hashes. Choose a password you can remember; password reset is not available yet.</small></>}</motion.div></motion.div>}</AnimatePresence>    <AnimatePresence>{profileOpen && <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setProfileOpen(false)}><motion.div className="profile-modal" initial={{ y: 22, scale: .98 }} animate={{ y: 0, scale: 1 }} exit={{ y: 18 }} onClick={e => e.stopPropagation()}><button className="modal-close" onClick={() => setProfileOpen(false)} aria-label="Close"><X size={17} /></button><div className="workspace-overline"><span className="online-dot" /> JUST A LITTLE CONTEXT</div><h2>Start wherever you are.</h2><p>Share only what feels right. Details entered here are sent to the hosted demo service and stored with this conversation. Please avoid sensitive personal information.</p><label>What should we call you?<input value={details.name} onChange={e => setDetails({ ...details, name: e.target.value })} placeholder="Your name, if you like" /></label><label>Which state are you in?<input value={details.state} onChange={e => setDetails({ ...details, state: e.target.value })} placeholder="e.g. Rajasthan" /></label><label>What brings you here today?<select value={details.focus} onChange={e => setDetails({ ...details, focus: e.target.value })}><option value="">Pick what feels closest…</option><option value="education support">Education support</option><option value="healthcare">Health and healthcare</option><option value="farmer support">Farmer support</option><option value="support for my family">Support for my family</option><option value="something else">Something else</option></select></label><div className="profile-consent"><label><input type="checkbox" checked={profileSaveConsent} onChange={e => setProfileSaveConsent(e.target.checked)} />Save facts I share as structured profile details for this demo session. The chat still works if this is unchecked.</label></div><button className="button button-primary profile-submit" onClick={sendProfile}>Continue to conversation <ArrowRight size={14} /></button><small className="profile-note"><LockKeyhole size={12} /> Messages are stored for this demo session. No government application is submitted.</small></motion.div></motion.div>}</AnimatePresence>
    <AnimatePresence>{reminderConsentOpen && <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setReminderConsentOpen(false)}><motion.div className="profile-modal" initial={{ y: 16 }} animate={{ y: 0 }} exit={{ y: 12 }} onClick={e => e.stopPropagation()}><button className="modal-close" onClick={() => setReminderConsentOpen(false)} aria-label="Close"><X size={16} /></button><div className="workspace-overline">CONSENT REQUEST</div><h2>Save a demo reminder?</h2><p>This stores a reminder in the hosted demo database, scheduled for 7 days from now. No notification is sent and nothing is submitted to a government service.</p><button className="button button-primary profile-submit" onClick={() => void createDemoReminder()}>Yes, save this reminder <ArrowRight size={14} /></button><button className="text-link dark-link" onClick={() => setReminderConsentOpen(false)}>Not now</button></motion.div></motion.div>}</AnimatePresence><AnimatePresence>{notice && <motion.div className="toast" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }}><CircleHelp size={15} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss notification"><X size={13} /></button></motion.div>}</AnimatePresence>
    <span className="sr-only" aria-live="polite">{listening ? 'Saathi is listening.' : ''}</span>
    <div className="demo-consent"><ShieldCheck size={12} />Demo service · No application is submitted.{consent && <span> Got it.</span>}<button onClick={() => setConsent(v => !v)}>{consent ? 'Dismiss' : 'Learn more'}</button></div>
  </div>
}

const rise = { hidden: { opacity: 0, y: 22 }, visible: { opacity: 1, y: 0, transition: { duration: .65, ease: [0.22, 1, 0.36, 1] as const } } }

function iconForScheme(category: string) {
  if (category.includes('AGRICULTURE')) return <Leaf size={17} />
  if (category.includes('HOUSING')) return <Sprout size={17} />
  if (category.includes('HEALTH')) return <Heart size={17} />
  if (category.includes('EDUCATION')) return <BookOpen size={17} />
  return <Banknote size={17} />
}

function SchemeCard({ scheme, index, onClick, compact = false, dataStatus = 'DRAFT', benefitStatus = 'DRAFT' }: { scheme: Scheme; index: number; onClick: (scheme: Scheme) => void; compact?: boolean; dataStatus?: 'DRAFT' | 'VERIFIED'; benefitStatus?: 'DRAFT' | 'VERIFIED' }) {
  const isVerified = dataStatus === 'VERIFIED'
  const hasBenefitEvidence = benefitStatus === 'VERIFIED'
  const ref = useRef<HTMLButtonElement>(null)
  const [tilt, setTilt] = useState({ x: 0, y: 0 })
  const [spot, setSpot] = useState({ x: 55, y: 30 })
  function onMove(event: React.MouseEvent<HTMLButtonElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const x = (event.clientX - box.left) / box.width, y = (event.clientY - box.top) / box.height
    setTilt({ x: (y - .5) * -4.5, y: (x - .5) * 5 })
    setSpot({ x: x * 100, y: y * 100 })
  }
  return <motion.button ref={ref} className={`scheme-card ${compact ? 'compact-card' : ''}`} onClick={() => onClick(scheme)} onMouseMove={onMove} onMouseLeave={() => setTilt({ x: 0, y: 0 })} initial="hidden" whileInView="visible" viewport={{ once: true, amount: .1 }} variants={rise} transition={{ delay: index * .07 }} style={{ transform: `perspective(760px) rotateX(${tilt.x}deg) rotateY(${tilt.y}deg)`, '--spot-x': `${spot.x}%`, '--spot-y': `${spot.y}%` } as React.CSSProperties}><span className="scheme-card-sheen" /><span className="scheme-top"><span className={`scheme-icon ${scheme.colour}`}>{iconForScheme(scheme.category)}</span><span className="scheme-arrow"><ArrowUpRight size={15} /></span></span><span className="scheme-category">{scheme.category} · {isVerified ? 'RULE SOURCES REVIEWED' : 'DRAFT · REVIEW NEEDED'}</span><span className="scheme-title">{scheme.name}</span><span className="scheme-desc">{hasBenefitEvidence ? scheme.short : 'Benefit summary needs a claim-specific source review.'}</span><span className="scheme-divider" /><span className="scheme-benefit"><b>{hasBenefitEvidence ? scheme.amount : 'Benefit details pending'}</b><small>{hasBenefitEvidence ? scheme.cadence : 'Check official source'}</small></span><span className="scheme-level">{scheme.level}<BadgeCheck size={12} /></span></motion.button>
}

function SchemeModal({ scheme, onClose, onExplore, dataStatus = 'DRAFT', citations = [], benefitStatus = 'DRAFT', documentStatus = 'DRAFT' }: { scheme: Scheme; onClose: () => void; onExplore: () => void; dataStatus?: 'DRAFT' | 'VERIFIED'; citations?: SchemeEvidence['citations']; benefitStatus?: 'DRAFT' | 'VERIFIED'; documentStatus?: 'DRAFT' | 'VERIFIED' }) {
  const isVerified = dataStatus === 'VERIFIED'
  const hasBenefitEvidence = benefitStatus === 'VERIFIED'
  const docs = documentStatus === 'VERIFIED' ? scheme.documents : []
  const evidence = citations.filter(citation => citation.source_url)
  return <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}><motion.div role="dialog" aria-modal="true" aria-label={`${scheme.name} overview`} className="scheme-modal" initial={{ opacity: 0, scale: .97, y: 16 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: .97, y: 12 }} onClick={e => e.stopPropagation()}><button className="modal-close" onClick={onClose} aria-label="Close scheme details"><X size={17} /></button><span className={`scheme-icon modal-scheme-icon ${scheme.colour}`}>{iconForScheme(scheme.category)}</span><span className="scheme-category">{scheme.category} · {isVerified ? 'VERIFIED RULE EVIDENCE' : 'DRAFT · SOURCE REVIEW NEEDED'}</span><h2>{scheme.name}</h2><p className="modal-intro">{hasBenefitEvidence ? scheme.short : 'Benefit summary needs a claim-specific source review. Check the official page for current details.'}</p><div className="modal-benefit"><span className="modal-benefit-symbol"><Banknote size={17} /></span><span><b>{hasBenefitEvidence ? scheme.amount : 'Benefit details pending review'}</b><small>{hasBenefitEvidence ? scheme.cadence : 'Confirm current information on the official page'}</small></span><BadgeCheck size={16} /></div><div className="modal-section"><h3>What the scheme information says</h3><p>{isVerified ? scheme.eligibility : 'The stored rules are not supported by reviewed citations yet. Saathi will keep eligibility unknown for this record.'}</p><div className="eligibility-unknown"><CircleHelp size={15} /> Your eligibility hasn’t been checked. The relevant government department makes the final decision.</div></div><div className="modal-section"><h3>Document checklist</h3>{documentStatus === 'VERIFIED' ? <ul>{docs.map(doc => <li key={doc}><FileText size={13} />{doc}</li>)}</ul> : <p>The checklist is hidden until its source is reviewed.</p>}<small className="modal-docs-note">This is a guide only. Confirm current requirements with the relevant department.</small></div><a className="citation-link" href={scheme.source} target="_blank" rel="noreferrer"><span><BookOpen size={14} /><span><small>OFFICIAL SCHEME PAGE</small><b>{scheme.citation} <ArrowUpRight size={12} /></b></span></span><ArrowRight size={14} /></a>{evidence.length > 0 && <div className="evidence-list"><small>RULE SOURCES AND REVIEW DATES</small>{evidence.map((citation, index) => <a key={`${citation.source_span}-${index}`} href={citation.source_url} target="_blank" rel="noreferrer"><span>{citation.source_span ?? 'Source span unavailable'} · reviewed {citation.last_verified_at ?? 'date unavailable'}</span><ArrowUpRight size={12} /></a>)}</div>}<div className="modal-notice"><ShieldCheck size={15} />Decision support only. Source pages can change; confirm details on the official page.</div><button className="button button-primary modal-start" onClick={onExplore}>Ask about this together <MessageCircle size={14} /></button></motion.div></motion.div>
}

function Footer({ setRoute, setProfileOpen }: { setRoute: (route: Route) => void; setProfileOpen: (open: boolean) => void }) {
  return <footer className="site-footer"><div className="footer-main"><a className="brand footer-brand" href="#home" onClick={e => { e.preventDefault(); setRoute('home') }}><span className="brand-mark"><Heart size={18} /></span><span className="brand-name">saathi<span className="brand-period">.</span><small>YOUR BENEFITS, MADE CLEAR</small></span></a><p className="footer-heartline">Support should feel<br /><em>a little more human.</em></p><div className="footer-columns"><div><span>EXPLORE</span><button onClick={() => setRoute('schemes')}>Sample schemes</button><button onClick={() => setRoute('plan')}>Your next steps</button></div><div><span>GET TO KNOW US</span><button onClick={() => setRoute('audit')}>Our approach</button><button onClick={() => setProfileOpen(true)}>A little about you</button></div></div><div className="footer-seal"><Heart size={18} /><span>साथी</span><small>WITH YOU</small></div></div><div className="footer-bottom"><span>© 2026 SAATHI · MADE WITH CARE, IN INDIA</span><span>AN INDEPENDENT PROTOTYPE · NOT A GOVERNMENT SERVICE</span><button onClick={() => setRoute('audit')}>A note on privacy & trust <ArrowUpRight size={12} /></button></div></footer>
}

export default App
