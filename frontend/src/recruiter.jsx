import { useEffect, useState } from 'react'
import { api } from './api'
import { useAsync, Notice, Field } from './ui'

const AVAIL = { internship: 'Internship', full_time: 'Full time', both: 'Internship or full time', not_looking: 'Not looking' }
const Chips = ({ items, kind = '' }) => items.length
  // Only verified skills are coloured; everything else stays neutral.
  ? <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '10px 0' }}>{items.map(x => <span className={`chip ${kind}`} key={x}>{x}</span>)}</div>
  : <p className="idsub">None</p>

export function Profile({ id, token, back }) {
  const [c, setC] = useState(null)
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  const [s, run] = useAsync()
  useEffect(() => {
    run(() => api.candidate(id, token)).then(setC)
    api.shortlist(token).then(list => setNote(list.find(x => x.candidate_id === id)?.note || '')).catch(() => {})
  }, [id])

  const save = async () => {
    const ok = await run(async () => { await api.saveShortlist(id, note, token); return true })
    if (ok) { setC({ ...c, shortlisted: true }); setMsg('Saved to your shortlist.') }
  }
  const remove = async () => {
    const ok = await run(async () => { await api.removeShortlist(id, token); return true })
    if (ok) { setC({ ...c, shortlisted: false }); setNote(''); setMsg('Removed from your shortlist.') }
  }

  return (
    <div className="box swap">
      <button className="mini" onClick={back}>← Back</button>
      <Notice>{s.error}</Notice>
      {c && <>
        <h3>{c.name}</h3>
        <p className="idsub">Graduates {c.graduation_year} · {AVAIL[c.availability]}</p>
        {c.credential_check !== 'ok' && <Notice>Credentials could not be checked just now. Nothing is shown as verified.</Notice>}
        <h4>Verified by credential</h4><Chips items={c.verified_skills} kind="ok" />
        <h4>Named in projects or experience</h4><Chips items={c.mentioned_in_work} />
        <h4>Self-reported only</h4><Chips items={c.self_reported_only} />
        <h4>Credentials</h4>
        {c.credentials.length ? <ul>{c.credentials.map(x => <li key={x.credential_id}>{x.certificate_name}: <strong>{x.status}</strong></li>)}</ul> : <p className="idsub">None</p>}
        {['projects', 'experience', 'education'].map(k => <div key={k}>
          <h4>{k[0].toUpperCase() + k.slice(1)}</h4>
          {c[k].length ? <ul>{c[k].map((x, i) => <li key={i}>{x}</li>)}</ul> : <p className="idsub">Not provided</p>}
        </div>)}
        <label>Private note<textarea rows={2} maxLength={500} value={note} onChange={e => setNote(e.target.value)} /></label>
        <Notice kind="ok">{msg}</Notice>
        <div className="actions">
          <button className="btn" onClick={save} disabled={s.busy}>{c.shortlisted ? 'Update note' : 'Add to shortlist'}</button>
          {c.shortlisted && <button className="btn ghost" onClick={remove} disabled={s.busy}>Remove</button>}
        </div>
      </>}
    </div>
  )
}

export function Candidates({ token }) {
  const [f, setF] = useState({ skills: '', keyword: '', graduation_year: '', availability: '' })
  const [result, setResult] = useState(null)
  const [open, setOpen] = useState(null)
  const [s, run] = useAsync()
  const search = async (offset = 0) => {
    const params = Object.fromEntries(Object.entries({ ...f, offset }).filter(([, v]) => v !== ''))
    const r = await run(() => api.candidates(params, token))
    if (r) setResult({ ...r, offset, wanted: f.skills })
  }
  useEffect(() => { search() }, [])
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  // Ten skills per card, the searched ones first, with a count of the rest.
  const preview = skills => {
    const wanted = (result?.wanted || '').toLowerCase().split(',').map(x => x.trim())
    const ordered = [...skills].sort((a, b) => wanted.includes(b) - wanted.includes(a))
    return ordered.length > 10 ? [...ordered.slice(0, 10), `+${ordered.length - 10} more`] : ordered
  }

  if (open) return <Profile id={open} token={token} back={() => { setOpen(null); search(result?.offset) }} />
  return (
    <div className="box swap">
      <h3>Find candidates</h3>
      <form onSubmit={e => { e.preventDefault(); search() }}>
        <Field label="Skills (all required, comma-separated)" value={f.skills} onChange={set('skills')} />
        <Field label="Keyword in projects or experience" value={f.keyword} onChange={set('keyword')} />
        <Field label="Graduation year" type="number" value={f.graduation_year} onChange={set('graduation_year')} />
        <label>Availability
          <select value={f.availability} onChange={set('availability')}>
            <option value="">Any (looking)</option>
            {Object.entries(AVAIL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <button className="btn" disabled={s.busy}>Search</button>
      </form>
      <Notice>{s.error}</Notice>
      {result && <>
        <p className="idsub">{result.total} found. Skills here are self-reported; open a profile to check credentials.</p>
        {result.candidates.map(c => <div key={c.candidate_id} style={{ marginTop: 18 }}>
          <strong>{c.name}</strong> <span className="idsub">{c.graduation_year} · {AVAIL[c.availability]}{c.shortlisted ? ' · Shortlisted' : ''}</span>
          <Chips items={preview(c.self_reported_skills)} />
          <button className="mini" onClick={() => setOpen(c.candidate_id)}>View profile</button>
        </div>)}
        <div className="actions">
          {result.offset > 0 && <button className="mini" onClick={() => search(result.offset - 20)}>Previous</button>}
          {result.offset + result.candidates.length < result.total && <button className="mini" onClick={() => search(result.offset + 20)}>Next</button>}
        </div>
      </>}
    </div>
  )
}

export function Shortlist({ token }) {
  const [items, setItems] = useState(null)
  const [open, setOpen] = useState(null)
  const [s, run] = useAsync()
  const load = () => run(() => api.shortlist(token)).then(r => r && setItems(r))
  useEffect(() => { load() }, [])
  if (open) return <Profile id={open} token={token} back={() => { setOpen(null); load() }} />
  return (
    <div className="box swap">
      <h3>Shortlist</h3><Notice>{s.error}</Notice>
      {items?.length === 0 && <p className="idsub">No one yet.</p>}
      {items?.map(i => <p key={i.candidate_id}><strong>{i.name}</strong> {i.note && <span className="idsub">{i.note}</span>} <button className="mini" onClick={() => setOpen(i.candidate_id)}>View</button></p>)}
    </div>
  )
}

export function Organization({ token }) {
  const [f, setF] = useState({ organization: '', title: '', website: '' })
  const [msg, setMsg] = useState('')
  const [s, run] = useAsync()
  useEffect(() => { run(() => api.organization(token)).then(o => o && setF({ organization: o.organization, title: o.title || '', website: o.website || '' })) }, [])
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  const save = async e => {
    e.preventDefault(); setMsg('')
    const r = await run(() => api.saveOrganization({ organization: f.organization, title: f.title || null, website: f.website || null }, token))
    if (r) setMsg('Saved.')
  }
  return (
    <div className="box swap">
      <h3>Your organization</h3>
      <form onSubmit={save}>
        <Field label="Organization" required minLength={2} value={f.organization} onChange={set('organization')} />
        <Field label="Your title" value={f.title} onChange={set('title')} />
        <Field label="Website (https://…)" type="url" value={f.website} onChange={set('website')} />
        <Notice>{s.error}</Notice><Notice kind="ok">{msg}</Notice>
        <button className="btn" disabled={s.busy}>Save</button>
      </form>
    </div>
  )
}

export function Activity({ token }) {
  const [items, setItems] = useState(null)
  const [s, run] = useAsync()
  useEffect(() => { run(() => api.activity(token)).then(r => r && setItems(r)) }, [])
  return (
    <div className="box swap">
      <h3>Your recent activity</h3><Notice>{s.error}</Notice>
      <ul>{items?.map((a, i) => <li key={i}>
        {/* The service stores UTC without a zone marker. */}
        {new Date(/Z|\+/.test(a.at) ? a.at : a.at + 'Z').toLocaleString()}: {a.action}{a.candidate_id ? ` (candidate ${a.candidate_id})` : ''}{a.outcome === 'denied' ? ', denied' : ''}
      </li>)}</ul>
    </div>
  )
}
