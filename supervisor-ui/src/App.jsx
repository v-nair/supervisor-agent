import { useEffect, useRef, useState } from 'react'

const API = 'http://localhost:8009'

function generateSessionId() {
  return `sess_${Math.random().toString(36).slice(2, 11)}`
}

const AGENT_LABELS = {
  researcher: { label: 'Researcher', color: '#6366f1', icon: '🔍' },
  writer: { label: 'Writer', color: '#10b981', icon: '✍️' },
  FINISH: { label: 'Done', color: '#f59e0b', icon: '✅' },
  deciding: { label: 'Routing…', color: '#94a3b8', icon: '🧭' },
}

export default function App() {
  const [sessionId] = useState(generateSessionId)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [agentSteps, setAgentSteps] = useState([])
  const [reflection, setReflection] = useState(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, agentSteps])

  async function sendMessage(e) {
    e.preventDefault()
    if (!input.trim() || loading) return

    const userMsg = input.trim()
    setInput('')
    setLoading(true)
    setAgentSteps([])
    setReflection(null)
    setMessages(prev => [...prev, { role: 'user', content: userMsg }])

    let assistantContent = ''
    setMessages(prev => [...prev, { role: 'assistant', content: '', streaming: true }])

    try {
      const res = await fetch(`${API}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, message: userMsg }),
      })
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop()

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const raw = line.slice(6).trim()
          if (!raw) continue
          try {
            const evt = JSON.parse(raw)
            if (evt.type === 'routing') {
              setAgentSteps(prev => [
                ...prev,
                { type: 'routing', decision: evt.decision || evt.status, ts: Date.now() },
              ])
            } else if (evt.type === 'tool_start') {
              setAgentSteps(prev => [
                ...prev,
                { type: 'tool', name: evt.tool, input: evt.input, ts: Date.now() },
              ])
            } else if (evt.type === 'token') {
              assistantContent += evt.content
              setMessages(prev => {
                const msgs = [...prev]
                msgs[msgs.length - 1] = { role: 'assistant', content: assistantContent, streaming: true }
                return msgs
              })
            } else if (evt.type === 'reflection') {
              setReflection({ draft: evt.draft, critique: evt.critique })
            } else if (evt.type === 'done') {
              setMessages(prev => {
                const msgs = [...prev]
                msgs[msgs.length - 1] = { role: 'assistant', content: assistantContent, streaming: false }
                return msgs
              })
            }
          } catch {
            /* skip malformed */
          }
        }
      }
    } catch (err) {
      setMessages(prev => {
        const msgs = [...prev]
        msgs[msgs.length - 1] = { role: 'assistant', content: `Error: ${err.message}`, streaming: false }
        return msgs
      })
    } finally {
      setLoading(false)
    }
  }

  async function clearSession() {
    await fetch(`${API}/session/${sessionId}`, { method: 'DELETE' })
    setMessages([])
    setAgentSteps([])
    setReflection(null)
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-left">
          <span className="logo">🤖</span>
          <div>
            <h1>Supervisor Agent</h1>
            <p>LangGraph multi-agent · Checkpointing · Reflection loop</p>
          </div>
        </div>
        <button className="btn-clear" onClick={clearSession}>New session</button>
      </header>

      <div className="main">
        <div className="chat-panel">
          <div className="messages">
            {messages.length === 0 && (
              <div className="empty">
                <span>🧠</span>
                <p>Ask me anything. The supervisor will route your question to the right specialist agents.</p>
              </div>
            )}
            {messages.map((msg, i) => (
              <div key={i} className={`message ${msg.role}`}>
                <div className="bubble">
                  {msg.content || (msg.streaming ? <span className="cursor" /> : '')}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          <form className="input-row" onSubmit={sendMessage}>
            <input
              value={input}
              onChange={e => setInput(e.target.value)}
              placeholder="Ask anything…"
              disabled={loading}
            />
            <button type="submit" disabled={loading || !input.trim()}>
              {loading ? '…' : 'Send'}
            </button>
          </form>
        </div>

        <aside className="sidebar">
          <h3>Agent Activity</h3>
          {agentSteps.length === 0 && !loading && (
            <p className="sidebar-empty">Activity will appear here as agents work.</p>
          )}
          <div className="steps">
            {agentSteps.map((step, i) => {
              if (step.type === 'routing') {
                const info = AGENT_LABELS[step.decision] || AGENT_LABELS.deciding
                return (
                  <div key={i} className="step routing" style={{ borderColor: info.color }}>
                    <span className="step-icon">{info.icon}</span>
                    <span className="step-label" style={{ color: info.color }}>
                      {info.label}
                    </span>
                  </div>
                )
              }
              return (
                <div key={i} className="step tool">
                  <span className="step-icon">🔧</span>
                  <div>
                    <span className="step-label">{step.name}</span>
                    {step.input && <p className="step-input">{String(step.input).slice(0, 80)}</p>}
                  </div>
                </div>
              )
            })}
          </div>

          {reflection && (
            <div className="reflection-panel">
              <h4>✍️ Reflection</h4>
              <details>
                <summary>Draft</summary>
                <p className="reflection-text">{reflection.draft.slice(0, 300)}…</p>
              </details>
              <details>
                <summary>Critique</summary>
                <p className="reflection-text">{reflection.critique.slice(0, 300)}…</p>
              </details>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
