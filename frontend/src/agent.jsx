import { useState } from 'react'
import { api } from './api'
import { useAsync, Notice, Field } from './ui'
import { Profile } from './recruiter'

const EXAMPLE = 'Top 10 final-year students for a Python backend internship. Know Python, FastAPI and SQL. Docker is a plus.'
const QUESTIONS = ['Why is the first candidate ranked first?', 'Compare the top three candidates', 'Which candidates have verified credentials?']
const split = s => s.split(',').map(x => x.trim().toLowerCase()).filter(Boolean)
const row = { display: 'flex', flexWrap: 'wrap', gap: 8, margin: '10px 0' }

export function Agent({ token }) {
  const [text, setText] = useState('')
  const [c, setC] = useState(null)          // criteria, editable
  const [result, setResult] = useState(null)
  const [question, setQuestion] = useState('')
  const [reply, setReply] = useState(null)
  const [open, setOpen] = useState(null)
  const [saved, setSaved] = useState([])
  const [s, run] = useAsync()
  const set = k => e => setC(p => ({ ...p, [k]: e.target.value }))

  const read = async e => {
    e.preventDefault(); setC(null); setResult(null); setReply(null)
    const r = await run(() => api.readRequirement(text, token))
    if (r) setC({ ...r, required_skills: r.required_skills.join(', '), preferred_skills: r.preferred_skills.join(', '),
                  graduation_year: r.graduation_year ?? '', availability: r.availability ?? '' })
  }
  const search = async e => {
    e.preventDefault(); setResult(null); setReply(null); setSaved([])
    const body = { ...c, required_skills: split(c.required_skills), preferred_skills: split(c.preferred_skills),
                   graduation_year: c.graduation_year === '' ? null : Number(c.graduation_year),
                   availability: c.availability || null, limit: Number(c.limit) }
    if (!body.required_skills.length) return run(async () => { throw new Error('Add at least one required skill.') })
    const r = await run(() => api.agentSearch(body, token))
    if (r) setResult(r)
  }
  const ask = async (q, candidate_id) => {
    setQuestion(q); setReply(null)
    const r = await run(() => api.askSearch(result.search_id, { question: q, candidate_id }, token))
    if (r) setReply(r)
  }
  const shortlist = async id => {
    const ok = await run(async () => { await api.saveShortlist(id, '', token); return true })
    if (ok) setSaved(p => [...p, id])
  }

  if (open) return <Profile id={open} token={token} back={() => setOpen(null)} />
  return (
    <div className="box swap">
      <h3>Talent agent</h3>
      <p className="idsub">Describe who you need. You can correct what was understood before anyone is ranked.</p>
      <form onSubmit={read}>
        <label>Requirement<textarea rows={4} required minLength={3} maxLength={2000} placeholder={EXAMPLE} value={text} onChange={e => setText(e.target.value)} /></label>
        <button className="btn" disabled={s.busy}>Read requirement</button>
      </form>
      <Notice>{s.error}</Notice>

      {c && <form onSubmit={search}>
        <h4>What I understood</h4>
        {c.notes.map(n => <p className="idsub" key={n}>{n}</p>)}
        <Field label="Required skills" value={c.required_skills} onChange={set('required_skills')} />
        <Field label="Preferred skills" value={c.preferred_skills} onChange={set('preferred_skills')} />
        <Field label="Graduation year (blank for any)" type="number" value={c.graduation_year} onChange={set('graduation_year')} />
        <label>Availability
          <select value={c.availability} onChange={set('availability')}>
            <option value="">Any (looking)</option><option value="internship">Internship</option><option value="full_time">Full time</option>
          </select>
        </label>
        <label><input type="checkbox" checked={c.requires_project} onChange={e => setC(p => ({ ...p, requires_project: e.target.checked }))} /> Must have a project using a required skill</label>
        <Field label="Show at most" type="number" min="1" max="50" required value={c.limit} onChange={set('limit')} />
        <button className="btn" disabled={s.busy}>{s.busy ? 'Working…' : 'Rank candidates'}</button>
      </form>}

      {result && <>
        <h4>{result.results.length} ranked of {result.eligible} eligible</h4>
        {result.warnings.map(w => <Notice key={w}>{w}</Notice>)}
        <p className="idsub">Scores help you review. The hiring decision is yours.</p>
        {result.results.map((r, i) => <div key={r.candidate_id} style={{ marginTop: 22 }}>
          <strong>#{i + 1} {r.name}: {r.score}/100</strong>
          <p className="idsub">{r.summary}</p>
          {r.verified_skills.length > 0 && <div style={row}>{r.verified_skills.map(x => <span className="chip ok" key={x}>{x} verified</span>)}</div>}
          <details>
            <summary>Score breakdown</summary>
            <ul>{r.breakdown.map(b => <li key={b.signal}>{b.signal}: {b.points}/{b.weight}. Matched: {b.matched.join(', ') || 'none'}{b.note ? ` (${b.note})` : ''}</li>)}</ul>
          </details>
          <div style={row}>
            <button className="mini" onClick={() => setOpen(r.candidate_id)}>View profile</button>
            <button className="mini" disabled={r.shortlisted || saved.includes(r.candidate_id)} onClick={() => shortlist(r.candidate_id)}>
              {r.shortlisted || saved.includes(r.candidate_id) ? 'Shortlisted' : 'Add to shortlist'}
            </button>
            <button className="mini" onClick={() => ask('What skills are missing from this candidate?', r.candidate_id)}>What’s missing?</button>
          </div>
        </div>)}

        {result.results.length > 0 && <>
          <h4>Ask about these results</h4>
          <div style={row}>{QUESTIONS.map(q => <button className="mini" key={q} onClick={() => ask(q)} disabled={s.busy}>{q}</button>)}</div>
          <form onSubmit={e => { e.preventDefault(); ask(question) }}>
            <Field label="Your question" required minLength={3} maxLength={500} value={question} onChange={e => setQuestion(e.target.value)} />
            <button className="btn" disabled={s.busy}>Ask</button>
          </form>
          <Notice>{s.error}</Notice>
          {reply && <div aria-live="polite">
            <p style={{ whiteSpace: 'pre-line' }}>{reply.answer}</p>
            {reply.narrative && <p className="idsub">AI wording, check it against the above: {reply.narrative}</p>}
          </div>}
        </>}
      </>}
    </div>
  )
}
