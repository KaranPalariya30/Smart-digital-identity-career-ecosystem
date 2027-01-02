import { useEffect, useState } from 'react'
import { api } from './api'
import { useAsync, Notice, Field } from './ui'

const EMPTY = { graduation_year: new Date().getFullYear(), availability: 'internship', skills: '', projects: '', experience: '', education: '' }
const LISTS = ['projects', 'experience', 'education']
const lines = s => s.split('\n').map(x => x.trim()).filter(Boolean)
const toForm = p => ({ ...p, skills: p.skills.join(', '), ...Object.fromEntries(LISTS.map(k => [k, p[k].join('\n')])) })

export function Visibility({ token }) {
  const [state, setState] = useState(null)
  const [f, setF] = useState(EMPTY)
  const [agree, setAgree] = useState(false)
  const [msg, setMsg] = useState('')
  const [s, run] = useAsync()
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))

  const apply = v => { setState(v); setF(v.profile ? toForm(v.profile) : EMPTY); setAgree(v.visible) }
  useEffect(() => { run(() => api.visibility(token)).then(v => v && apply(v)) }, [token])

  const extract = async e => {
    const file = e.target.files[0]; if (!file) return
    setMsg('')
    const r = await run(() => api.extractResume(file, token))
    if (r) {
      setF(p => ({ ...p, skills: r.skills.join(', '), ...Object.fromEntries(LISTS.map(k => [k, r[k].join('\n')])) }))
      setMsg('Check every field below, then save. Nothing is shared until you do.')
    }
  }

  const save = async e => {
    e.preventDefault(); setMsg('')
    const body = {
      consent: agree, graduation_year: Number(f.graduation_year), availability: f.availability,
      skills: f.skills.split(',').map(x => x.trim()).filter(Boolean),
      ...Object.fromEntries(LISTS.map(k => [k, lines(f[k])])),
    }
    const r = await run(() => api.saveVisibility(body, token))
    if (r) { apply(r); setMsg('Saved. Recruiters can now find you.') }
  }

  const withdraw = async () => {
    const r = await run(() => api.withdrawVisibility(token))
    if (r) { apply(r); setMsg('You are hidden and your profile has been deleted.') }
  }

  if (!state) return <div className="box swap"><Notice>{s.error}</Notice>{!s.error && 'Loading…'}</div>
  return (
    <div className="box swap">
      <h3>Recruiter visibility</h3>
      <p className="idsub">Status: <strong>{state.visible ? 'Visible to recruiters' : 'Hidden'}</strong></p>
      <p className="idsub">Recruiters see: {state.shared_with_recruiters.join(', ')}. They do not get your email, phone number or resume file.</p>
      <form onSubmit={save}>
        <label>Fill from a resume PDF (optional)<input type="file" accept="application/pdf" onChange={extract} /></label>
        <Field label="Graduation year" type="number" min="2000" max="2100" required value={f.graduation_year} onChange={set('graduation_year')} />
        <label>Availability
          <select value={f.availability} onChange={set('availability')}>
            <option value="internship">Internship</option><option value="full_time">Full time</option>
            <option value="both">Both</option><option value="not_looking">Not looking</option>
          </select>
        </label>
        <Field label="Skills (comma-separated)" value={f.skills} onChange={set('skills')} />
        {LISTS.map(k => <label key={k}>{k[0].toUpperCase() + k.slice(1)} (one per line)<textarea rows={k === 'education' ? 3 : 7} value={f[k]} onChange={set(k)} /></label>)}
        <label><input type="checkbox" checked={agree} required onChange={e => setAgree(e.target.checked)} /> I agree to show this profile and my credentials to recruiters.</label>
        <Notice>{s.error}</Notice><Notice kind="ok">{msg}</Notice>
        <div className="actions">
          <button className="btn" disabled={s.busy}>{s.busy ? 'Working…' : 'Save'}</button>
          {state.visible && <button type="button" className="btn ghost" onClick={withdraw} disabled={s.busy}>Withdraw consent</button>}
        </div>
      </form>
    </div>
  )
}
