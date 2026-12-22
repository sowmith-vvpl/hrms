import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  X, Plus, Pencil, Trash2, Upload, ArrowLeft, Loader2, Users, RefreshCw, ImageOff, UserRound,
} from 'lucide-react';
import { confirmDialog, toast } from './ui';
import { orgAPI } from '../services/api';
import { isApiPhotoUrl, resolveApiUrl } from '../services/config';
import { usePermission } from '../context/PermissionContext';
import { useDepartments } from '../hooks/useDepartments';

const MODULE = 'organizationTree';

const CHILD_LEVEL = {
  CEO: 'EXECUTIVE',
  EXECUTIVE: 'MANAGER',
  MANAGER: 'TEAM_LEAD',
  TEAM_LEAD: 'MEMBER',
};

const ADD_LABEL = {
  CEO: 'Add executive',
  EXECUTIVE: 'Add manager',
  MANAGER: 'Add team',
  TEAM_LEAD: 'Add member',
};

function describeError(err) {
  const msg = err?.message || String(err || '');
  return msg.length > 180 ? `${msg.slice(0, 180)}…` : msg || 'Something went wrong';
}

/** Cache by person id so revisiting a node does not re-decode the same face. */
const photoSrcCache = new Map(); // personId -> data URL | https | blob URL

function resolvePhotoSrc(person) {
  const url = person?.photo_url || null;
  const cacheKey = person?.id || null;
  if (!url || !cacheKey) return null;
  const cached = photoSrcCache.get(cacheKey);
  if (cached) return cached;
  // data: and https ship ready — paint on first frame, no useEffect wait
  if (url.startsWith('data:') || /^https?:\/\//i.test(url)) {
    photoSrcCache.set(cacheKey, url);
    return url;
  }
  // Same-origin API paths can be painted directly when the browser will send the cookie.
  // Bearer-token photos still need the authenticated fetch below.
  return null;
}

/**
 * Tree faces prefer inline data URLs from the API (instant with the JSON).
 * https → direct S3. /api/ → one authenticated fetch, then blob URL.
 */
function PersonPhoto({ person, size = 'md' }) {
  const url = person?.photo_url || null;
  const cacheKey = person?.id || null;
  const [src, setSrc] = useState(() => resolvePhotoSrc(person));
  const [failed, setFailed] = useState(false);
  const dims = size === 'lg' ? 'h-20 w-20 text-2xl' : size === 'sm' ? 'h-10 w-10 text-sm' : 'h-14 w-14 text-lg';

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    const ready = resolvePhotoSrc(person);
    if (ready) { setSrc(ready); return undefined; }
    if (!url || !cacheKey) { setSrc(null); return undefined; }

    if (!isApiPhotoUrl(url) && !url.startsWith('/api/')) {
      setSrc(resolveApiUrl(url) || url);
      return undefined;
    }

    const token = localStorage.getItem('authToken');
    const photoUrl = resolveApiUrl(url);
    fetch(photoUrl, { headers: token ? { Authorization: `Bearer ${token}` } : undefined })
      .then((r) => (r.ok ? r.blob() : Promise.reject()))
      .then((blob) => {
        if (cancelled) return;
        const objectUrl = URL.createObjectURL(blob);
        photoSrcCache.set(cacheKey, objectUrl);
        setSrc(objectUrl);
      })
      .catch(() => { if (!cancelled) setSrc(null); });

    return () => { cancelled = true; };
  }, [url, cacheKey]);

  const initial = (person?.name || '?').trim().charAt(0).toUpperCase();
  return (
    <div className={`${dims} shrink-0 overflow-hidden rounded-full bg-gradient-to-br from-navy-900 to-navy-700 font-bold text-white ring-2 ring-white shadow-md flex items-center justify-center`}>
      {src && !failed ? (
        <img
          src={src}
          alt=""
          decoding="async"
          fetchPriority="high"
          className="h-full w-full object-cover"
          onError={() => setFailed(true)}
        />
      ) : initial}
    </div>
  );
}

function PersonCard({
  person,
  subtitle,
  onOpen,
  canEdit,
  canDelete,
  onEdit,
  onDelete,
  highlight = false,
}) {
  if (!person) return null;
  return (
    <div
      className={`relative w-[11.5rem] rounded-2xl border bg-white p-3.5 text-center shadow-sm transition ${
        highlight ? 'border-gold-500/50 ring-1 ring-gold-500/30' : 'border-line'
      } ${onOpen ? 'cursor-pointer hover:-translate-y-0.5 hover:shadow-md' : ''}`}
      onClick={onOpen}
      onKeyDown={onOpen ? (e) => { if (e.key === 'Enter') onOpen(); } : undefined}
      role={onOpen ? 'button' : undefined}
      tabIndex={onOpen ? 0 : undefined}
    >
      {(canEdit || (canDelete && person?.level === 'EXECUTIVE')) && (
        <div className="absolute right-1.5 top-1.5 flex gap-1" onClick={(e) => e.stopPropagation()}>
          {canEdit && (
            <button type="button" aria-label="Edit" className="rounded-md bg-slate-100 p-1 text-slate-600 hover:bg-slate-200" onClick={() => onEdit?.(person)}>
              <Pencil className="h-3 w-3" />
            </button>
          )}
          {canDelete && person?.level === 'EXECUTIVE' && (
            <button type="button" aria-label="Delete" className="rounded-md bg-rose-50 p-1 text-rose-600 hover:bg-rose-100" onClick={() => onDelete?.(person)}>
              <Trash2 className="h-3 w-3" />
            </button>
          )}
        </div>
      )}
      <div className="flex justify-center"><PersonPhoto person={person} /></div>
      <p className="mt-2 truncate text-sm font-bold text-navy-900">{person.name}</p>
      <p className="truncate text-[11px] text-slate-500">{subtitle || person.title}</p>
      {person.team_name && person.level === 'TEAM_LEAD' && (
        <p className="mt-1 truncate text-[10px] font-semibold uppercase tracking-wider text-gold-700">{person.team_name}</p>
      )}
      {person.department && (
        <p className="mt-1 truncate text-[10px] font-semibold text-navy-800">{person.department}</p>
      )}
      {person.left && (
        <p className="mt-1 text-[9px] font-bold uppercase tracking-wider text-rose-600" title="Left the company: move the people under them">Left the company</p>
      )}
      {person.linked === false && (
        <p className="mt-1 text-[9px] font-bold uppercase tracking-wider text-amber-600" title="Add this person in the Employee Directory">Not in directory</p>
      )}
      {onOpen && <p className="mt-2 text-[10px] font-semibold text-blue-600">Open →</p>}
    </div>
  );
}

function TeamCard({ lead, onOpen, canEdit, canDelete, onEdit, onDelete }) {
  return (
    <div
      className="relative w-[13rem] cursor-pointer rounded-2xl border border-line bg-white p-3.5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
      onClick={onOpen}
      onKeyDown={(e) => { if (e.key === 'Enter') onOpen?.(); }}
      role="button"
      tabIndex={0}
    >
      {canEdit && (
        <div className="absolute right-1.5 top-1.5 flex gap-1" onClick={(e) => e.stopPropagation()}>
          {canEdit && (
            <button type="button" aria-label="Edit team lead" className="rounded-md bg-slate-100 p-1 text-slate-600 hover:bg-slate-200" onClick={() => onEdit?.(lead)}>
              <Pencil className="h-3 w-3" />
            </button>
          )}
        </div>
      )}
      <p className="truncate text-[10px] font-bold uppercase tracking-[0.14em] text-gold-700">{lead.team_name || 'Team'}</p>
      <div className="mt-2 flex items-center gap-2.5">
        <PersonPhoto person={lead} size="sm" />
        <div className="min-w-0 text-left">
          <p className="truncate text-xs font-bold text-navy-900">{lead.name}</p>
          <p className="truncate text-[10px] text-slate-500">Team Lead · {lead.title}</p>
          {lead.department && (
            <p className="truncate text-[10px] font-semibold text-navy-800">{lead.department}</p>
          )}
        </div>
      </div>
      {lead.left && (
        <p className="mt-1 text-[9px] font-bold uppercase tracking-wider text-rose-600">Left the company · move their team</p>
      )}
      {lead.linked === false && (
        <p className="mt-1 text-[9px] font-bold uppercase tracking-wider text-amber-600">Not in directory</p>
      )}
      <p className="mt-2 text-[10px] font-semibold text-blue-600">
        {(lead.children || []).length} member{(lead.children || []).length === 1 ? '' : 's'} · Open →
      </p>
    </div>
  );
}

function emptyForm(level, parentId) {
  return {
    name: '',
    email: '',
    phone: '',
    title: '',
    department: '',
    team_name: '',
    profile_id: null,
    level,
    parent_id: parentId || null,
  };
}

function PersonFormModal({ mode, person, level, parentId, busy, departments, parentOptions = [], onClose, onSave, onRemovePhoto }) {
  const isEdit = mode === 'edit';
  const [form, setForm] = useState(() => (
    isEdit
      ? {
          name: person.name || '',
          email: person.email || '',
          phone: person.phone || '',
          title: person.title || '',
          department: person.department || '',
          team_name: person.team_name || '',
          parent_id: person.parent_id || '',
        }
      : emptyForm(level, parentId)
  ));
  const [preview, setPreview] = useState(null);
  const [pendingFile, setPendingFile] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [candState, setCandState] = useState(isEdit ? 'ready' : 'loading');
  const [candSearch, setCandSearch] = useState('');
  const [teams, setTeams] = useState([]);
  const fileRef = useRef(null);
  const personLevel = isEdit ? person.level : level;
  const showTeamName = personLevel === 'TEAM_LEAD';
  // People tied to a directory record take name, phone and department from it
  const fromDirectory = isEdit ? person.linked !== false : true;
  const picked = candidates.find((c) => c.profile_id === form.profile_id) || null;
  const shownCandidates = useMemo(() => {
    const q = candSearch.trim().toLowerCase();
    if (!q) return candidates;
    return candidates.filter((c) => `${c.full_name} ${c.employee_id} ${c.department || ''}`.toLowerCase().includes(q));
  }, [candidates, candSearch]);

  useEffect(() => {
    if (isEdit || level !== 'TEAM_LEAD') return undefined;
    let live = true;
    orgAPI.getTeams().then((data) => { if (live) setTeams(data.teams || []); }).catch(() => {});
    return () => { live = false; };
  }, [isEdit, level]);

  // A team lead runs a Team Management team in their own department
  const teamChoices = useMemo(() => {
    const dept = (picked?.department || '').trim().toLowerCase();
    return dept ? teams.filter((t) => (t.department || '').trim().toLowerCase() === dept) : [];
  }, [teams, picked]);

  useEffect(() => {
    if (isEdit) return undefined;
    let live = true;
    orgAPI.getCandidates('', { forLead: showTeamName })
      .then((data) => { if (live) { setCandidates(data.candidates || []); setCandState('ready'); } })
      .catch(() => { if (live) setCandState('error'); });
    return () => { live = false; };
  }, [isEdit, showTeamName]);

  const pickCandidate = (profileId) => {
    const c = candidates.find((x) => String(x.profile_id) === String(profileId));
    setForm((prev) => ({
      ...prev,
      profile_id: c ? c.profile_id : null,
      title: c ? (c.designation || '') : '',
      team_id: '',
      team_name: ''  /* the team comes from Team Management */,
    }));
  };
  const departmentNames = useMemo(() => {
    const names = (departments || [])
      .filter((d) => d.is_active !== false)
      .map((d) => d.department_name)
      .filter(Boolean);
    if (form.department && !names.includes(form.department)) names.unshift(form.department);
    return names;
  }, [departments, form.department]);
  const title = isEdit
    ? `Edit ${person.level === 'TEAM_LEAD' ? 'team lead' : 'person'}`
    : level === 'TEAM_LEAD'
      ? 'Add team & team lead'
      : level === 'CEO'
        ? 'Add CEO'
        : `Add ${String(level || '').replace('_', ' ').toLowerCase()}`;

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const set = (key) => (e) => setForm((prev) => ({ ...prev, [key]: e.target.value }));

  const pickFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) {
      toast('Use a JPEG, PNG or WebP image', 'error');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      toast('The image must be at most 2 MB', 'error');
      return;
    }
    if (preview) URL.revokeObjectURL(preview);
    setPendingFile(file);
    setPreview(URL.createObjectURL(file));
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!isEdit && !form.profile_id) {
      toast('Choose a person from the Employee Directory', 'error');
      return;
    }
    if (!form.title.trim() || (!fromDirectory && !form.name.trim())) {
      toast('Name and title are required', 'error');
      return;
    }
    if (showTeamName && !isEdit && !form.team_id) {
      toast('Choose the team from Team Management', 'error');
      return;
    }
    if (showTeamName && isEdit && !person.team_id && !form.team_name.trim()) {
      toast('Every team needs a team name', 'error');
      return;
    }
    await onSave({ ...form, pendingFile });
  };

  return (
    <div className="modal-scrim z-[70]">
      <form onSubmit={submit} className="relative flex max-h-[min(92dvh,920px)] w-full max-w-md flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
        <div className="flex items-center justify-between bg-navy-900 px-5 py-4">
          <h3 className="font-display text-base font-semibold text-white">{title}</h3>
          <button type="button" onClick={onClose} disabled={busy} className="rounded-lg p-1.5 text-white/80 hover:bg-white/10" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-5">
          <div className="flex flex-col items-center gap-2">
            {preview ? (
              <div className="h-20 w-20 overflow-hidden rounded-full ring-2 ring-white shadow-md">
                <img src={preview} alt="" className="h-full w-full object-cover" />
              </div>
            ) : isEdit ? (
              <PersonPhoto person={person} size="lg" />
            ) : (
              <div className="flex h-20 w-20 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                <UserRound className="h-8 w-8" />
              </div>
            )}
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={pickFile} />
            <div className="flex flex-wrap justify-center gap-2">
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => fileRef.current?.click()} disabled={busy}>
                <Upload className="h-3.5 w-3.5" /> {isEdit || pendingFile ? 'Change photo' : 'Add photo'}
              </button>
              {isEdit && person.has_photo && onRemovePhoto && (
                <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs text-rose-600" onClick={() => onRemovePhoto(person)} disabled={busy}>
                  <ImageOff className="h-3.5 w-3.5" /> Remove
                </button>
              )}
            </div>
            <p className="text-[10px] text-slate-400">JPEG, PNG or WebP · max 2 MB</p>
          </div>

          {!isEdit && (
            <div className="space-y-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Person (from Employee Directory)</span>
              {candState === 'loading' && <p className="text-xs text-slate-500">Loading directory…</p>}
              {candState === 'error' && <p className="text-xs text-rose-600">Could not load the Employee Directory.</p>}
              {candState === 'ready' && candidates.length === 0 && (
                <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  No one is available. Add the person in the Employee Directory first (with a department from Manage Departments); people already on the tree are not listed.
                </p>
              )}
              {candState === 'ready' && candidates.length > 0 && (
                <>
                  <input className="input-base" placeholder="Search name, ID or department…" value={candSearch} onChange={(e) => setCandSearch(e.target.value)} />
                  <select className="input-base" value={form.profile_id ?? ''} onChange={(e) => pickCandidate(e.target.value)} required>
                    <option value="">Select a person…</option>
                    {shownCandidates.map((c) => (
                      <option key={c.profile_id} value={c.profile_id}>
                        {c.full_name} · {c.employee_id} · {c.department}{c.already_on_tree ? ' · already on the tree' : ''}
                      </option>
                    ))}
                  </select>
                </>
              )}
              {picked && (
                <p className="text-[11px] text-slate-500">
                  Department <strong className="text-navy-800">{picked.department}</strong> ·{' '}
                  {picked.business_unit === 'tech' ? 'Tech' : 'Operations'} (set by where they sit under the COO)
                </p>
              )}
            </div>
          )}
          {isEdit && fromDirectory && (
            <>
              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Full name</span>
                <input className="input-base mt-1" value={form.name} onChange={set('name')} required />
              </label>
              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Phone</span>
                <input className="input-base mt-1" value={form.phone} onChange={set('phone')} />
                <span className="mt-1 block text-[10px] text-slate-400">Saved in the Employee Directory too.</span>
              </label>
              <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Department</p>
                <p className="font-semibold text-navy-900">{person.department || 'No department'}</p>
                <p className="mt-1 text-[10px] text-slate-400">Where a person sits follows their department. Their department is set in the Employee Directory.</p>
              </div>
            </>
          )}
          {isEdit && person.level !== 'CEO' && parentOptions.length > 0 && (
            <label className="block">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Reports to</span>
              <select className="input-base mt-1" value={form.parent_id} onChange={set('parent_id')}>
                {parentOptions.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}{o.title ? ` · ${o.title}` : ''}{o.left ? ' (left the company)' : ''}</option>
                ))}
              </select>
              <span className="mt-1 block text-[10px] text-slate-400">Also becomes their &quot;Reports to&quot; in the Employee Directory.</span>
            </label>
          )}
          {isEdit && !fromDirectory && (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Not in the Employee Directory. Add this person there, then remove them here and add them again from the directory.
            </p>
          )}
          {showTeamName && !isEdit && (
            <label className="block">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Team (from Team Management)</span>
              <select className="input-base mt-1" value={form.team_id || ''} onChange={set('team_id')} disabled={!picked} required>
                <option value="">{picked ? 'Select the team…' : 'Choose the person first'}</option>
                {teamChoices.map((t) => (
                  <option key={t.team_id} value={t.team_id}>{t.team_name}</option>
                ))}
              </select>
              {picked && teamChoices.length === 0 && (
                <span className="mt-1 block text-[10px] text-amber-700">
                  No free team in {picked.department}. Create it in Team Management (department {picked.department}) first.
                </span>
              )}
            </label>
          )}
          {showTeamName && isEdit && person.team_id && (
            <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Team</p>
              <p className="font-semibold text-navy-900">{person.team_name}</p>
              <p className="mt-1 text-[10px] text-slate-400">Managed in Team Management. Rename it there.</p>
            </div>
          )}
          {showTeamName && isEdit && !person.team_id && (
            <label className="block">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Team name (not linked to Team Management)</span>
              <input className="input-base mt-1" value={form.team_name} onChange={set('team_name')} required />
            </label>
          )}
          <label className="block">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Title</span>
            <input className="input-base mt-1" value={form.title} onChange={set('title')} placeholder={showTeamName ? 'Team Lead' : ''} required />
            {isEdit && person.directory_designation && person.directory_designation.trim().toLowerCase() !== form.title.trim().toLowerCase() && (
              <span className="mt-1 block text-[10px] text-amber-700">Employee Directory designation: {person.directory_designation}</span>
            )}
          </label>
          {isEdit && !fromDirectory && (
            <>
              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Full name</span>
                <input className="input-base mt-1" value={form.name} onChange={set('name')} required />
              </label>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <label className="block">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Phone (optional)</span>
                  <input className="input-base mt-1" value={form.phone} onChange={set('phone')} />
                </label>
                <label className="block">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Department</span>
                  <select className="input-base mt-1" value={form.department} onChange={set('department')}>
                    <option value="">Select department…</option>
                    {departmentNames.map((name) => (
                      <option key={name} value={name}>{name}</option>
                    ))}
                  </select>
                </label>
              </div>
            </>
          )}
        </div>

        <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-line bg-canvas/60 px-5 py-3.5 sm:flex-row sm:justify-end">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="btn-gold inline-flex items-center justify-center gap-1.5" disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            {isEdit ? 'Save changes' : 'Add to tree'}
          </button>
        </div>
      </form>
    </div>
  );
}

/**
 * One horizontal row of people/teams. Never wraps to a second line — scroll sideways
 * when there are many (so the 6th person stays to the right of the 5th).
 */
function ConnectorRow({ children }) {
  const items = Array.isArray(children) ? children.filter(Boolean) : [children];
  if (items.length === 0) return null;
  return (
    <div className="-mx-1 overflow-x-auto px-1 pb-2 sm:-mx-2 sm:px-2">
      <ul className="mx-auto flex w-max list-none flex-nowrap justify-center px-1">
        {items.map((child, i) => (
          <li
            key={child.key || i}
            className="relative flex shrink-0 flex-col items-center px-2 pt-6 before:absolute before:left-0 before:right-1/2 before:top-0 before:h-0.5 before:bg-slate-300 before:content-[''] after:absolute after:left-1/2 after:right-0 after:top-0 after:h-0.5 after:bg-slate-300 after:content-[''] first:before:hidden last:after:hidden only:before:hidden only:after:hidden"
          >
            <div className="mb-2 h-6 w-0.5 shrink-0 bg-slate-300" />
            {child}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Organization Tree modal on the Dashboard.
 * Edit / Delete / Add only appear when the role has those organizationTree permissions.
 * Every person (CEO through last member) can have a photo when the role may edit.
 */
const PARENT_LEVEL = Object.fromEntries(Object.entries(CHILD_LEVEL).map(([parent, child]) => [child, parent]));

/** People this person could report to: everyone on the tree one level above them. */
function parentChoices(root, person) {
  if (!root || !person) return [];
  const wanted = PARENT_LEVEL[person.level];
  const found = [];
  const walk = (node) => {
    if (node.level === wanted) found.push(node);
    (node.children || []).forEach(walk);
  };
  walk(root);
  return found;
}

export function OrgTreeCard({ isOpen, onClose }) {
  const { canView, canCreate, canEdit, canDelete } = usePermission();
  const { departments, fetchDepartments } = useDepartments();
  const [state, setState] = useState('loading'); // loading | ready | error
  const [tree, setTree] = useState(null);
  const [access, setAccess] = useState({ view: false, create: false, edit: false, delete: false });
  const [path, setPath] = useState([]); // drilled-into nodes
  const [busy, setBusy] = useState(false);
  const [modal, setModal] = useState(null); // { mode, person?, level?, parentId? }
  const [error, setError] = useState('');

  const allowCreate = access.create && canCreate(MODULE);
  const allowEdit = access.edit && canEdit(MODULE);
  const allowDelete = access.delete && canDelete(MODULE);

  const load = useCallback(() => {
    setState('loading');
    setError('');
    orgAPI.getTree()
      .then((data) => {
        setTree(data);
        setAccess(data.access || { view: true, create: false, edit: false, delete: false });
        setState('ready');
      })
      .catch((err) => {
        setError(describeError(err));
        setState('error');
      });
  }, []);

  useEffect(() => {
    if (!isOpen) return undefined;
    if (!canView(MODULE)) {
      setState('error');
      setError('You do not have permission to view the organization tree');
      return undefined;
    }
    setPath([]);
    load();
    fetchDepartments(false);
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, [isOpen, canView, load, fetchDepartments]);

  const current = path.length ? path[path.length - 1] : tree?.ceo || null;
  const children = useMemo(() => {
    if (!tree?.ceo) return [];
    if (path.length === 0) return tree.ceo.children || [];
    return current?.children || [];
  }, [tree, path, current]);

  const titleText = useMemo(() => {
    if (!tree?.ceo) return 'Organization Tree';
    if (path.length === 0) return 'CEO & executives';
    const last = path[path.length - 1];
    if (last.level === 'EXECUTIVE') return `${last.name}'s managers`;
    if (last.level === 'MANAGER') return `${last.name}'s teams`;
    if (last.level === 'TEAM_LEAD') return `${last.team_name || last.name} · team`;
    return last.name;
  }, [tree, path]);

  const refreshKeepingPath = async () => {
    const data = await orgAPI.getTree();
    setTree(data);
    setAccess(data.access || access);
    if (!data.ceo) {
      setPath([]);
      return data;
    }
    const rebuilt = [];
    let cursor = data.ceo;
    for (const step of path) {
      if (step.id === data.ceo.id) continue;
      const found = (cursor.children || []).find((c) => c.id === step.id);
      if (!found) break;
      rebuilt.push(found);
      cursor = found;
    }
    setPath(rebuilt);
    return data;
  };

  const run = async (work, successMsg) => {
    if (busy) return;
    setBusy(true);
    try {
      await work();
      await refreshKeepingPath();
      if (successMsg) toast(successMsg);
      setModal(null);
    } catch (err) {
      toast(describeError(err), 'error');
    } finally {
      setBusy(false);
    }
  };

  const savePerson = async (form) => {
    const { pendingFile, ...fields } = form;
    await run(async () => {
      let saved;
      const email = fields.email.trim() || null;
      const phone = fields.phone.trim() || null;
      const department = fields.department.trim() || null;
      if (modal.mode === 'edit') {
        const linked = modal.person.linked !== false;
        saved = await orgAPI.updateEmployee(modal.person.id, linked
          ? {
              name: fields.name.trim(),
              phone,
              title: fields.title.trim(),
            }
          : {
              name: fields.name.trim(),
              email,
              phone,
              title: fields.title.trim(),
              department,
              team_name: fields.team_name?.trim() || undefined,
            });
        if (pendingFile) await orgAPI.uploadPhoto(saved.id, pendingFile);
      } else {
        saved = await orgAPI.createEmployee({
          profile_id: fields.profile_id,
          title: fields.title.trim(),
          team_id: fields.team_id || null,
          level: modal.level,
          parent_id: modal.parentId,
        });
        if (pendingFile) await orgAPI.uploadPhoto(saved.id, pendingFile);
      }
    }, modal.mode === 'edit' ? 'Saved' : 'Added to the tree');
  };

  const removePhoto = (person) =>
    run(async () => {
      await orgAPI.removePhoto(person.id);
      setModal((m) => (m ? { ...m, person: { ...m.person, has_photo: false, photo_url: null } } : m));
    }, 'Photo removed');

  const deletePerson = async (person) => {
    const label = person.level === 'TEAM_LEAD'
      ? `team "${person.team_name || person.name}" and its lead ${person.name}`
      : person.name;
    const confirmed = await confirmDialog({
      title: `Remove ${label}?`,
      message: 'People under them must be removed first.',
      confirmLabel: 'Remove',
      cancelLabel: 'Cancel',
      tone: 'danger',
    });
    if (!confirmed) return;
    run(() => orgAPI.deleteEmployee(person.id), 'Removed');
  };

  if (!isOpen) return null;

  const addLevel = current ? 'EXECUTIVE' : 'CEO';
  // Only C-level people are added by hand. Team leads and members come from Manage Departments and the Employee Directory.
  const canAddHere = allowCreate && (tree?.ceo ? path.length === 0 : true);

  return (
    <div className="modal-scrim" role="dialog" aria-modal="true" aria-label="Organization Tree">
      <div className="relative flex h-[100dvh] w-full max-w-6xl flex-col overflow-hidden rounded-none bg-canvas shadow-2xl sm:h-[90vh] sm:rounded-2xl">
        <div className="flex shrink-0 items-center justify-between gap-3 bg-gradient-to-r from-navy-900 to-navy-800 px-4 py-4 sm:rounded-t-2xl sm:px-6">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-white sm:text-xl">
              <Users className="h-5 w-5 text-gold-400" /> Organization Tree
            </h2>
            <p className="mt-0.5 truncate text-xs text-white/70">{titleText}</p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {state === 'ready' && (
              <button type="button" onClick={() => run(refreshKeepingPath)} className="rounded-lg bg-white/10 p-2 text-white hover:bg-white/20" aria-label="Refresh" disabled={busy}>
                <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
              </button>
            )}
            <button type="button" onClick={onClose} className="rounded-lg bg-white/10 p-2 text-white hover:bg-white/20" aria-label="Close">
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-8">
          {state === 'loading' && (
            <p className="flex items-center justify-center gap-2 py-24 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading the tree…
            </p>
          )}

          {state === 'error' && (
            <div className="space-y-3 py-20 text-center">
              <p className="text-sm font-semibold text-navy-900">{error}</p>
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={load}>
                <RefreshCw className="h-3.5 w-3.5" /> Try again
              </button>
            </div>
          )}

          {state === 'ready' && !tree?.ceo && (
            <div className="mx-auto max-w-md space-y-4 py-16 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-navy-900/5 text-navy-900">
                <Users className="h-7 w-7" />
              </div>
              <h3 className="font-display text-lg font-semibold text-navy-900">The tree is empty</h3>
              <p className="text-sm text-slate-500">Start with the CEO. Then add the executives (COO, CTO ...). Teams and people appear by themselves once a department has a team lead.</p>
              {allowCreate && (
                <button
                  type="button"
                  className="btn-gold inline-flex items-center gap-1.5"
                  onClick={() => setModal({ mode: 'add', level: 'CEO', parentId: null })}
                >
                  <Plus className="h-4 w-4" /> Add CEO
                </button>
              )}
            </div>
          )}

          {state === 'ready' && tree?.ceo && (
            <div className="space-y-6">
              {path.length > 0 && (
                <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => setPath((p) => p.slice(0, -1))}>
                  <ArrowLeft className="h-3.5 w-3.5" /> Back
                </button>
              )}

              {/* Breadcrumb */}
              <p className="text-[11px] text-slate-400">
                <button type="button" className="font-semibold text-navy-800 hover:underline" onClick={() => setPath([])}>CEO</button>
                {path.map((step, idx) => (
                  <span key={step.id}>
                    {' · '}
                    <button
                      type="button"
                      className="font-semibold text-navy-800 hover:underline"
                      onClick={() => setPath((p) => p.slice(0, idx + 1))}
                    >
                      {step.level === 'TEAM_LEAD' ? (step.team_name || step.name) : step.name}
                    </button>
                  </span>
                ))}
              </p>

              {/* Focused person */}
              <div className="flex flex-col items-center gap-3">
                {path.length === 0 ? (
                  <PersonCard
                    person={tree.ceo}
                    highlight
                    canEdit={allowEdit}
                    canDelete={false}
                    onEdit={(p) => setModal({ mode: 'edit', person: p })}
                  />
                ) : current.level === 'TEAM_LEAD' ? (
                  <div className="w-full max-w-sm rounded-2xl border border-gold-500/30 bg-white p-4 shadow-sm">
                    <p className="text-center text-[10px] font-bold uppercase tracking-[0.14em] text-gold-700">{current.team_name || 'Team'}</p>
                    <div className="mt-3 flex flex-col items-center">
                      <PersonCard
                        person={current}
                        subtitle={`Team Lead · ${current.title}`}
                        highlight
                        canEdit={allowEdit}
                        canDelete={allowDelete}
                        onEdit={(p) => setModal({ mode: 'edit', person: p })}
                        onDelete={deletePerson}
                      />
                    </div>
                  </div>
                ) : (
                  <PersonCard
                    person={current}
                    highlight
                    canEdit={allowEdit}
                    canDelete={allowDelete}
                    onEdit={(p) => setModal({ mode: 'edit', person: p })}
                    onDelete={deletePerson}
                  />
                )}
                <div className="h-8 w-0.5 bg-slate-300" />
              </div>

              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-navy-900">
                  {path.length === 0 && 'Executives'}
                  {current?.level === 'EXECUTIVE' && 'Teams and managers'}
                  {current?.level === 'MANAGER' && 'Teams'}
                  {current?.level === 'TEAM_LEAD' && 'Team members'}
                </p>
                {canAddHere && addLevel && (
                  <button
                    type="button"
                    className="btn-gold inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs"
                    onClick={() => setModal({
                      mode: 'add',
                      level: addLevel,
                      parentId: path.length === 0 ? tree.ceo.id : current.id,
                    })}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {path.length === 0 ? ADD_LABEL.CEO : ADD_LABEL[current.level]}
                  </button>
                )}
              </div>

              {children.length === 0 && (
                <p className="rounded-xl border border-dashed border-line px-4 py-8 text-center text-sm text-slate-500">
                  Nothing under here yet. People appear here by themselves once their department has a team lead.
                </p>
              )}

              {/* Children: C-level people and team leads open a level down; members are the last level */}
              {children.length > 0 && (
                <ConnectorRow>
                  {children.map((child) => (
                    child.level === 'TEAM_LEAD' ? (
                      <TeamCard
                        key={child.id}
                        lead={child}
                        onOpen={() => setPath((p) => [...p, child])}
                        canEdit={allowEdit}
                        onEdit={(p) => setModal({ mode: 'edit', person: p })}
                      />
                    ) : (
                      <PersonCard
                        key={child.id}
                        person={child}
                        onOpen={child.level === 'MEMBER' ? undefined : () => setPath((p) => [...p, child])}
                        canEdit={allowEdit}
                        canDelete={allowDelete}
                        onEdit={(p) => setModal({ mode: 'edit', person: p })}
                        onDelete={deletePerson}
                      />
                    )
                  ))}
                </ConnectorRow>
              )}

              {tree.storage === 'local' && allowEdit && (
                <p className="pt-4 text-center text-[10px] text-slate-400">
                  Photos are stored on this server locally.
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      {modal && (modal.mode === 'edit' ? allowEdit : allowCreate) && (
        <PersonFormModal
          mode={modal.mode}
          person={modal.person}
          level={modal.level}
          parentId={modal.parentId}
          busy={busy}
          departments={departments}
          parentOptions={[]}
          onClose={() => !busy && setModal(null)}
          onSave={savePerson}
          onRemovePhoto={allowEdit ? removePhoto : undefined}
        />
      )}
    </div>
  );
}
