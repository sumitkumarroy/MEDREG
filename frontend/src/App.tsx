import { FormEvent, useEffect, useRef, useState } from 'react'
import { Activity, ArrowUp, BookOpen, Check, FileText, Plus, Sparkles, Stethoscope, UploadCloud } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api'
type Doc = { id: number; filename: string; pages: number; chunks: number }
type Session = { id: number; title: string }
type Message = { id: number; role: string; content: string; sources: { filename: string; page?: number }[] }

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, options)
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail || 'Something went wrong. Please try again.') }
  return response.json()
}

export default function App() {
  const [documents, setDocuments] = useState<Doc[]>([])
  const [sessions, setSessions] = useState<Session[]>([])
  const [active, setActive] = useState<number | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [notice, setNotice] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)
  const bottom = useRef<HTMLDivElement>(null)

  async function refresh() {
    const [docs, chats] = await Promise.all([request<Doc[]>('/documents'), request<Session[]>('/sessions')])
    setDocuments(docs); setSessions(chats)
    if (!active && chats.length) setActive(chats[0].id)
  }
  useEffect(() => { refresh().catch(e => setNotice(e.message)) }, [])
  useEffect(() => { if (active) request<Message[]>(`/sessions/${active}/messages`).then(setMessages).catch(e => setNotice(e.message)); else setMessages([]) }, [active])
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])

  async function newChat() {
    try { const chat = await request<Session>('/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: 'New conversation' }) }); setSessions(prev => [chat, ...prev]); setActive(chat.id); setNotice('') }
    catch (e) { setNotice((e as Error).message) }
  }
  async function upload(file?: File) {
    if (!file) return
    setUploading(true); setNotice('')
    const body = new FormData(); body.append('file', file)
    try { const result = await request<Doc>('/documents', { method: 'POST', body }); setDocuments(prev => [result, ...prev]); setNotice(`${result.filename} is ready to search.`) }
    catch (e) { setNotice((e as Error).message) }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = '' }
  }
  async function sendQuestion() {
    if (!question.trim() || busy) return
    if (!documents.length) { setNotice('Add a PDF to your library before asking a question.'); return }
    setBusy(true); setNotice('')
    try {
      let sessionId = active
      if (!sessionId) { const chat = await request<Session>('/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: question.trim().slice(0, 72) }) }); sessionId = chat.id; setActive(chat.id); setSessions(prev => [chat, ...prev]) }
      const result = await request<Message[]>(`/sessions/${sessionId}/messages`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: question.trim() }) })
      setMessages(prev => [...prev, ...result]); setQuestion(''); refresh().catch(() => {})
    } catch (e) { setNotice((e as Error).message) } finally { setBusy(false) }
  }
  function ask(e: FormEvent) { e.preventDefault(); void sendQuestion() }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Activity size={21}/></span><div><b>medrag</b><small>RESEARCH WORKSPACE</small></div></div>
      <button className="new-chat" onClick={newChat}><Plus size={17}/> New conversation</button>
      <div className="side-label">WORKSPACE</div>
      <button className="nav-item selected"><BookOpen size={17}/> Medical library <span className="count">{documents.length}</span></button>
      <div className="side-label history-label">RECENT CONVERSATIONS</div>
      <div className="history">{sessions.map(s => <button className={`history-item ${s.id === active ? 'current' : ''}`} key={s.id} onClick={() => setActive(s.id)} title={s.title}>{s.title}</button>)}{!sessions.length && <p className="muted small">Your chats will appear here.</p>}</div>
      <div className="side-footer"><span className="avatar">MR</span><div><b>Research workspace</b><small>Private session</small></div><span className="online-dot"/></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb">Workspace <span>/</span> <b>Ask your library</b></div><div className="top-status"><span className="status-dot"/> Library connected</div></header>
      <div className="content">
        <section className="library-card"><div className="library-copy"><div className="eyebrow"><span className="eyebrow-icon"><BookOpen size={14}/></span> YOUR KNOWLEDGE BASE</div><h1>Medical library</h1><p>Ground your research in the documents you trust.</p><div className="library-stats"><span><b>{documents.length.toString().padStart(2, '0')}</b> documents</span><i/><span><b>{documents.reduce((sum, d) => sum + d.pages, 0).toLocaleString()}</b> pages indexed</span></div></div><div className="upload-box"><div className="upload-icon"><UploadCloud size={21}/></div><b>Add research documents</b><span>Upload PDFs to make them searchable</span><button className="upload-button" onClick={() => fileInput.current?.click()} disabled={uploading}>{uploading ? <><span className="spinner"/> Processing…</> : <><Plus size={15}/> Upload PDF</>}</button><small>PDF up to 25 MB</small><input ref={fileInput} type="file" accept="application/pdf,.pdf" hidden onChange={e => upload(e.target.files?.[0])}/></div>
          {documents.length > 0 && <div className="document-list">{documents.map(doc => <div className="document-row" key={doc.id}><span className="pdf-icon"><FileText size={16}/></span><div className="doc-name"><b>{doc.filename}</b><small>{doc.pages} pages · {doc.chunks} passages</small></div><span className="indexed"><Check size={12}/> Indexed</span></div>)}</div>}
        </section>
        <section className="chat-section"><div className="chat-heading"><div><div className="eyebrow">AI RESEARCH ASSISTANT</div><h2>Ask your documents</h2></div><span className="model-pill"><span className="model-dot"/> Gemini · grounded answers</span></div>
          {!messages.length && <div className="welcome"><span className="welcome-icon"><Stethoscope size={23}/></span><h3>What would you like to explore?</h3><p>Ask a question and MedRAG will find relevant passages in your library.</p><div className="suggestions"><button onClick={() => setQuestion('What are the key findings in my research papers?')}>Summarize key findings <span>↗</span></button><button onClick={() => setQuestion('Compare the evidence across my documents.')}>Compare evidence <span>↗</span></button><button onClick={() => setQuestion('What do my documents say about diagnosis and treatment?')}>Explore a topic <span>↗</span></button></div></div>}
          {messages.length > 0 && <div className="messages">{messages.map(m => <div className={`message ${m.role}`} key={m.id}><div className="message-label">{m.role === 'user' ? 'YOU' : <><Sparkles size={13}/> MEDRAG</>}</div><div className="message-body">{m.content}</div>{m.role === 'assistant' && m.sources?.length > 0 && <div className="source-list"><span>REFERENCES</span>{m.sources.map((s, i) => <span className="source-chip" key={i}><FileText size={12}/>{s.filename}{s.page ? ` · p. ${s.page}` : ''}</span>)}</div>}</div>)}{busy && <div className="message assistant"><div className="message-label"><Sparkles size={13}/> MEDRAG</div><div className="typing"><i/><i/><i/> Finding relevant passages and preparing an answer…</div></div>}<div ref={bottom}/></div>}
          {notice && <div className="notice" role="status">{notice}</div>}
          <form className="composer" onSubmit={ask}><textarea value={question} onChange={e => setQuestion(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void sendQuestion() } }} placeholder="Ask a question about your medical documents…" rows={2}/><div className="composer-bottom"><span><span className="composer-sparkle"><Sparkles size={13}/></span> Answers are generated from your library</span><button type="submit" aria-label="Send question" disabled={busy || !question.trim()}><ArrowUp size={17}/></button></div></form>
          <div className="disclaimer">MedRAG is for research and educational use. It does not provide medical advice.</div>
        </section>
        <footer><span>MEDRAG <i/> RESEARCH WORKSPACE</span><span>Private by design · Your documents stay in your workspace</span></footer>
      </div>
    </main>
  </div>
}
