import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  PackageSearch, Smartphone, Laptop, Search, Plus, Loader2, AlertCircle, RefreshCw,
  Download, Undo2, BadgeCheck, CalendarDays, Phone, CreditCard, X, UserRound,
  Pencil, Trash2, ChevronDown, ChevronUp,
} from 'lucide-react';
import { Footer } from '../components/Footer';
import { confirmDialog, toast } from '../components/ui';
import { usePermission } from '../context/PermissionContext';
import { assetsAPI, employeeAPI } from '../services/api';

const PAGE_SIZE = 40;
const OTHER_MAX_LINES = 8;

const TABS = [
  {
    key: 'phone_sim',
    label: 'Phone & SIM Asset',
    short: 'Phone & SIM',
    Icon: Smartphone,
    blurb: 'Issue company mobile + SIM, download the Asset Handover Excel, and look up who held a number from–to.',
  },
  {
    key: 'other',
    label: 'Other Asset',
    short: 'Other Asset',
    Icon: Laptop,
    blurb: 'Laptops and other hardware — fills the official Other Asset handover PDF (up to 8 lines).',
  },
];

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function formatDay(iso) {
  if (!iso) return '—';
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename || 'download';
  a.click();
  URL.revokeObjectURL(url);
}

function emptyOtherLine() {
  return { particulars: '', cft_tag_no: '', serial_number: '', qty: '1', remarks: '' };
}

function EmployeePicker({ value, onChange }) {
  const [text, setText] = useState('');
  const [search, setSearch] = useState('');
  const [people, setPeople] = useState([]);
  const [busy, setBusy] = useState(false);
  const req = useRef(0);

  useEffect(() => {
    const t = setTimeout(() => setSearch(text.trim()), 280);
    return () => clearTimeout(t);
  }, [text]);

  useEffect(() => {
    if (value) return undefined;
    const mine = ++req.current;
    setBusy(true);
    employeeAPI
      .list({ search: search || undefined, status: 'active', limit: 15, offset: 0 })
      .then((data) => {
        if (mine !== req.current) return;
        setPeople(data.items || []);
      })
      .catch((err) => {
        if (mine !== req.current) return;
        setPeople([]);
        toast(err.message || 'Could not search employees', 'error');
      })
      .finally(() => {
        if (mine === req.current) setBusy(false);
      });
    return undefined;
  }, [search, value]);

  if (value) {
    return (
      <div className="flex items-start justify-between gap-3 rounded-xl border border-line bg-slate-50/80 p-3.5">
        <div className="min-w-0">
          <p className="text-sm font-bold text-navy-900">{value.full_name}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {value.employee_id}
            {value.department ? ` · ${value.department}` : ''}
            {value.company_phone ? ` · Company phone ${value.company_phone}` : ''}
          </p>
        </div>
        <button type="button" className="text-xs font-semibold text-slate-500 hover:text-navy-900" onClick={() => onChange(null)}>
          Change
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          className="input-base pl-9"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Search employee name or ID…"
          maxLength={100}
        />
      </div>
      {busy && (
        <p className="flex items-center gap-2 text-xs text-slate-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Searching…
        </p>
      )}
      <ul className="max-h-48 divide-y divide-line overflow-y-auto rounded-xl border border-line">
        {people.map((p) => (
          <li key={p.id}>
            <button type="button" className="flex w-full items-start gap-3 px-3.5 py-2.5 text-left hover:bg-slate-50" onClick={() => onChange(p)}>
              <UserRound className="mt-0.5 h-4 w-4 shrink-0 text-slate-300" />
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold text-navy-900">{p.full_name}</span>
                <span className="text-[11px] text-slate-500">
                  {p.employee_id}
                  {p.department ? ` · ${p.department}` : ''}
                  {p.company_phone ? ` · ${p.company_phone}` : ''}
                </span>
              </span>
            </button>
          </li>
        ))}
        {!busy && people.length === 0 && (
          <li className="px-3.5 py-6 text-center text-xs text-slate-500">No active employees match.</li>
        )}
      </ul>
    </div>
  );
}

function Field({ label, required, children }) {
  return (
    <label className="block min-w-0">
      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
        {label}{required && <span className="text-rose-500"> *</span>}
      </span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

function Modal({ title, subtitle, onClose, children, wide = false }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-navy-950/50 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className={`flex max-h-[100dvh] w-full flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:max-h-[90vh] sm:rounded-2xl ${wide ? 'max-w-3xl' : 'max-w-2xl'}`}>
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <p className="text-sm font-bold text-navy-900">{title}</p>
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          <button type="button" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
      </div>
    </div>
  );
}

function ModalActions({ onClose, busy, onSubmit, submitLabel, icon: Icon = Download }) {
  return (
    <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-line pt-4">
      <button type="button" className="btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
      <button type="button" className="btn-gold inline-flex items-center gap-1.5" disabled={busy} onClick={onSubmit}>
        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Icon className="h-4 w-4" />}
        {busy ? 'Working…' : submitLabel}
      </button>
    </div>
  );
}

function PhoneSimDialog({ initial = null, onClose, onDone }) {
  const editing = Boolean(initial);
  const [employee, setEmployee] = useState(
    initial
      ? {
        id: initial.employee_profile_id,
        full_name: initial.employee_name,
        employee_id: initial.employee_code,
        department: initial.department,
        company_phone: initial.mobile_number,
      }
      : null,
  );
  const [mobile, setMobile] = useState(initial?.mobile_number || '');
  const [sim, setSim] = useState(initial?.sim_number || '');
  const [assetCode, setAssetCode] = useState(initial?.asset_code || '');
  const [handoverDate, setHandoverDate] = useState(initial?.handover_date || todayIso());
  const [handedBy, setHandedBy] = useState(initial?.handed_over_by || '');
  const [remarks, setRemarks] = useState(initial?.remarks || '');
  const [syncPhone, setSyncPhone] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!editing && employee?.company_phone && !mobile) setMobile(employee.company_phone);
  }, [employee, mobile, editing]);

  const submit = async () => {
    if (!editing && !employee) return toast('Select an employee', 'error');
    if (!mobile.trim()) return toast('Enter the company mobile number', 'error');
    if (!sim.trim()) return toast('Enter the SIM number', 'error');
    if (
      syncPhone
      && employee?.company_phone
      && employee.company_phone.replace(/\D/g, '') !== mobile.replace(/\D/g, '')
    ) {
      const replace = await confirmDialog({
        title: 'Replace company phone?',
        message: `Replace directory company phone ${employee.company_phone} with ${mobile.trim()}?`,
        confirmLabel: 'Replace',
        cancelLabel: 'Keep',
        tone: 'default',
      });
      if (!replace) return;
    }
    setBusy(true);
    try {
      const payload = {
        mobile_number: mobile.trim(),
        sim_number: sim.trim(),
        asset_code: assetCode.trim() || null,
        handover_date: handoverDate,
        handed_over_by: handedBy.trim() || null,
        remarks: remarks.trim() || null,
        sync_directory_phone: syncPhone,
      };
      const result = editing
        ? await assetsAPI.updatePhoneSim(initial.id, payload)
        : await assetsAPI.createPhoneSim({
          ...payload,
          employee_profile_id: employee.id,
          particulars: 'Mobile Phone + SIM',
        });
      saveBlob(result.blob, result.filename || 'Phone_SIM_Handover.xlsx');
      toast(editing ? 'Phone & SIM updated — form downloaded' : 'Phone & SIM issued — form downloaded');
      onDone();
      onClose();
    } catch (err) {
      toast(err.message || 'Could not save handover', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={editing ? 'Edit Phone & SIM Asset' : 'Issue Phone & SIM Asset'}
      subtitle="Fills the Asset Handover Excel and keeps assignment history"
      onClose={onClose}
    >
      <div className="space-y-4">
        <Field label="Employee">
          {editing ? (
            <p className="rounded-xl border border-line bg-slate-50/80 px-3.5 py-3 text-sm font-semibold text-navy-900">
              {initial.employee_name}
              <span className="mt-0.5 block text-xs font-normal text-slate-500">{initial.employee_code}{initial.department ? ` · ${initial.department}` : ''}</span>
            </p>
          ) : (
            <EmployeePicker value={employee} onChange={setEmployee} />
          )}
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Company mobile number" required>
            <input className="input-base num" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="e.g. 9876543210" maxLength={30} />
          </Field>
          <Field label="SIM number" required>
            <input className="input-base num" value={sim} onChange={(e) => setSim(e.target.value)} placeholder="SIM / ICCID" maxLength={60} />
          </Field>
          <Field label="Handset asset code">
            <input className="input-base" value={assetCode} onChange={(e) => setAssetCode(e.target.value)} maxLength={80} />
          </Field>
          <Field label="Handover date" required>
            <input type="date" className="input-base num" value={handoverDate} onChange={(e) => setHandoverDate(e.target.value)} />
          </Field>
          <Field label="Handed over by">
            <input className="input-base" value={handedBy} onChange={(e) => setHandedBy(e.target.value)} maxLength={150} />
          </Field>
          <Field label="Remarks">
            <input className="input-base" value={remarks} onChange={(e) => setRemarks(e.target.value)} maxLength={500} />
          </Field>
        </div>
        <label className="flex items-start gap-2 text-xs text-slate-600">
          <input type="checkbox" className="mt-0.5" checked={syncPhone} onChange={(e) => setSyncPhone(e.target.checked)} />
          <span>Also save this number as the employee’s <strong>Company phone</strong> in the directory</span>
        </label>
      </div>
      <ModalActions onClose={onClose} busy={busy} onSubmit={submit} submitLabel={editing ? 'Save & download Excel' : 'Issue & download Excel'} />
    </Modal>
  );
}

function OtherDialog({ initial = null, onClose, onDone }) {
  const editing = Boolean(initial);
  const [employee, setEmployee] = useState(
    initial
      ? {
        id: initial.employee_profile_id,
        full_name: initial.employee_name,
        employee_id: initial.employee_code,
        department: initial.department,
      }
      : null,
  );
  const [handoverDate, setHandoverDate] = useState(initial?.handover_date || todayIso());
  const [handedBy, setHandedBy] = useState(initial?.handed_over_by || '');
  const [remarks, setRemarks] = useState(initial?.remarks || '');
  const [items, setItems] = useState(
    initial?.items?.length
      ? initial.items.map((i) => ({
        particulars: i.particulars || '',
        cft_tag_no: i.cft_tag_no || '',
        serial_number: i.serial_number || '',
        qty: i.qty || '1',
        remarks: i.remarks || '',
      }))
      : [{ particulars: 'Laptop', cft_tag_no: '', serial_number: '', qty: '1', remarks: '' }],
  );
  const [busy, setBusy] = useState(false);

  const updateItem = (idx, key, value) => {
    setItems((prev) => prev.map((row, i) => (i === idx ? { ...row, [key]: value } : row)));
  };

  const submit = async () => {
    if (!editing && !employee) return toast('Select an employee', 'error');
    const cleaned = items.filter((i) => (i.particulars || '').trim());
    if (!cleaned.length) return toast('Add at least one asset line', 'error');
    if (cleaned.length > OTHER_MAX_LINES) return toast(`At most ${OTHER_MAX_LINES} lines on this form`, 'error');
    setBusy(true);
    try {
      const payload = {
        items: cleaned,
        handover_date: handoverDate,
        handed_over_by: handedBy.trim() || null,
        remarks: remarks.trim() || null,
      };
      const result = editing
        ? await assetsAPI.updateOther(initial.id, payload)
        : await assetsAPI.createOther({ ...payload, employee_profile_id: employee.id });
      saveBlob(result.blob, result.filename || 'Other_Asset_Handover.pdf');
      toast(editing ? 'Other asset updated — PDF downloaded' : 'Other asset issued — PDF downloaded');
      onDone();
      onClose();
    } catch (err) {
      toast(err.message || 'Could not save handover', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={editing ? 'Edit Other Asset' : 'Issue Other Asset'}
      subtitle={`Official handover PDF · max ${OTHER_MAX_LINES} lines`}
      onClose={onClose}
      wide
    >
      <div className="space-y-4">
        <Field label="Employee">
          {editing ? (
            <p className="rounded-xl border border-line bg-slate-50/80 px-3.5 py-3 text-sm font-semibold text-navy-900">
              {initial.employee_name}
              <span className="mt-0.5 block text-xs font-normal text-slate-500">{initial.employee_code}</span>
            </p>
          ) : (
            <EmployeePicker value={employee} onChange={setEmployee} />
          )}
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Handover date" required>
            <input type="date" className="input-base num" value={handoverDate} onChange={(e) => setHandoverDate(e.target.value)} />
          </Field>
          <Field label="Handed over by">
            <input className="input-base" value={handedBy} onChange={(e) => setHandedBy(e.target.value)} maxLength={150} />
          </Field>
        </div>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Asset lines ({items.length}/{OTHER_MAX_LINES})</p>
            <button
              type="button"
              className="text-xs font-semibold text-navy-900 disabled:opacity-40"
              disabled={items.length >= OTHER_MAX_LINES}
              onClick={() => setItems((p) => [...p, emptyOtherLine()])}
            >
              + Add line
            </button>
          </div>
          {items.map((row, idx) => (
            <div key={idx} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-6">
              <input className="input-base sm:col-span-2" placeholder="Particulars *" value={row.particulars} onChange={(e) => updateItem(idx, 'particulars', e.target.value)} />
              <input className="input-base" placeholder="CFT tag" value={row.cft_tag_no} onChange={(e) => updateItem(idx, 'cft_tag_no', e.target.value)} />
              <input className="input-base" placeholder="Serial no." value={row.serial_number} onChange={(e) => updateItem(idx, 'serial_number', e.target.value)} />
              <input className="input-base num" placeholder="Qty" value={row.qty} onChange={(e) => updateItem(idx, 'qty', e.target.value)} />
              <div className="flex gap-2">
                <input className="input-base min-w-0 flex-1" placeholder="Remarks" value={row.remarks} onChange={(e) => updateItem(idx, 'remarks', e.target.value)} />
                {items.length > 1 && (
                  <button type="button" className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" onClick={() => setItems((p) => p.filter((_, i) => i !== idx))} aria-label="Remove line">
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
        <Field label="Notes">
          <input className="input-base" value={remarks} onChange={(e) => setRemarks(e.target.value)} maxLength={500} />
        </Field>
      </div>
      <ModalActions onClose={onClose} busy={busy} onSubmit={submit} submitLabel={editing ? 'Save & download PDF' : 'Issue & download PDF'} />
    </Modal>
  );
}

function ReturnDialog({ item, onClose, onDone }) {
  const [returnedDate, setReturnedDate] = useState(todayIso());
  const [clearPhone, setClearPhone] = useState(item.category === 'phone_sim');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      const res = await assetsAPI.markReturned(item.id, {
        returned_date: returnedDate,
        clear_directory_phone: clearPhone,
        note: note.trim() || null,
      });
      toast(
        res.directory_phone_cleared
          ? 'Marked returned — company phone cleared in directory'
          : 'Marked returned',
      );
      onDone();
      onClose();
    } catch (err) {
      toast(err.message || 'Could not mark returned', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Mark asset returned" subtitle={`${item.employee_name} · ${item.transfer_no || 'handover'}`} onClose={onClose}>
      <div className="space-y-4">
        <Field label="Returned date" required>
          <input
            type="date"
            className="input-base num max-w-xs"
            value={returnedDate}
            min={item.handover_date || undefined}
            onChange={(e) => setReturnedDate(e.target.value)}
          />
        </Field>
        {item.category === 'phone_sim' && (
          <label className="flex items-start gap-2 text-xs text-slate-600">
            <input type="checkbox" className="mt-0.5" checked={clearPhone} onChange={(e) => setClearPhone(e.target.checked)} />
            <span>Clear this number from the employee’s <strong>Company phone</strong> in the directory (if it still matches)</span>
          </label>
        )}
        <Field label="Return note (optional)">
          <input className="input-base" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Condition / received by…" />
        </Field>
      </div>
      <ModalActions onClose={onClose} busy={busy} onSubmit={submit} submitLabel="Confirm return" icon={Undo2} />
    </Modal>
  );
}

function StatusBadge({ status }) {
  if (status === 'assigned') {
    return <span className="badge bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200">Assigned</span>;
  }
  return <span className="badge bg-slate-100 text-slate-600 ring-1 ring-slate-200">Returned</span>;
}

function HandoverCard({
  item, canEdit, canDelete, onReturn, onDownload, onEdit, onDelete,
}) {
  const [open, setOpen] = useState(false);
  const hasItems = item.category === 'other' && (item.items || []).length > 0;

  return (
    <div className="card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-bold text-navy-900">{item.employee_name}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {item.employee_code}
            {item.department ? ` · ${item.department}` : ''}
          </p>
        </div>
        <StatusBadge status={item.status} />
      </div>

      <div className="mt-4 space-y-2 border-t border-line pt-3 text-[11px] text-slate-500">
        {item.category === 'phone_sim' ? (
          <>
            <p className="num flex items-center gap-2"><Phone className="h-3.5 w-3.5 text-slate-300" /> {item.mobile_number || '—'}</p>
            <p className="num flex items-center gap-2"><CreditCard className="h-3.5 w-3.5 text-slate-300" /> SIM {item.sim_number || '—'}</p>
          </>
        ) : (
          <p className="flex items-center gap-2"><Laptop className="h-3.5 w-3.5 text-slate-300" /> {item.particulars || 'Other asset'}</p>
        )}
        <p className="flex items-center gap-2">
          <CalendarDays className="h-3.5 w-3.5 text-slate-300" />
          From {formatDay(item.handover_date)}
          {item.returned_date ? ` → to ${formatDay(item.returned_date)}` : ' → currently with employee'}
        </p>
        {item.transfer_no && (
          <p className="num flex items-center gap-2"><BadgeCheck className="h-3.5 w-3.5 text-slate-300" /> {item.transfer_no}</p>
        )}
        {item.handed_over_by && <p className="text-slate-400">Handed by {item.handed_over_by}</p>}
      </div>

      {hasItems && (
        <button type="button" className="mt-3 inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-navy-900" onClick={() => setOpen((v) => !v)}>
          {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          {open ? 'Hide lines' : `Show ${item.items.length} line${item.items.length === 1 ? '' : 's'}`}
        </button>
      )}
      {open && hasItems && (
        <ul className="mt-2 space-y-1.5 rounded-xl bg-slate-50/80 p-3 text-[11px] text-slate-600">
          {item.items.map((line, idx) => (
            <li key={idx} className="border-b border-line/70 pb-1.5 last:border-0 last:pb-0">
              <span className="font-semibold text-navy-900">{idx + 1}. {line.particulars}</span>
              <span className="mt-0.5 block text-slate-500">
                {[line.cft_tag_no && `CFT ${line.cft_tag_no}`, line.serial_number && `SN ${line.serial_number}`, line.qty && `Qty ${line.qty}`]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className="btn-ghost inline-flex items-center gap-1.5 text-xs" onClick={() => onDownload(item)}>
          <Download className="h-3.5 w-3.5" /> Form
        </button>
        {canEdit && item.status === 'assigned' && (
          <>
            <button type="button" className="btn-ghost inline-flex items-center gap-1.5 text-xs" onClick={() => onEdit(item)}>
              <Pencil className="h-3.5 w-3.5" /> Edit
            </button>
            <button type="button" className="btn-ghost inline-flex items-center gap-1.5 text-xs" onClick={() => onReturn(item)}>
              <Undo2 className="h-3.5 w-3.5" /> Return
            </button>
          </>
        )}
        {canDelete && (
          <button type="button" className="btn-ghost inline-flex items-center gap-1.5 text-xs text-rose-600 hover:bg-rose-50" onClick={() => onDelete(item)}>
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
        )}
      </div>
    </div>
  );
}

/** Assets desk — Phone/SIM + Other Asset handovers with full lifecycle actions. */
export function Assets() {
  const { canCreate, canEdit, canDelete } = usePermission();
  const [tab, setTab] = useState('phone_sim');
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [access, setAccess] = useState({});
  const [state, setState] = useState('loading');
  const [error, setError] = useState('');
  const [listSearch, setListSearch] = useState('');
  const [debouncedList, setDebouncedList] = useState('');
  const [status, setStatus] = useState('assigned');
  const [loadingMore, setLoadingMore] = useState(false);

  const [mobileQuery, setMobileQuery] = useState('');
  const [mobileResult, setMobileResult] = useState(null);
  const [mobileBusy, setMobileBusy] = useState(false);

  const [dialog, setDialog] = useState(null); // { type: 'phone'|'other'|'return', item? }
  const req = useRef(0);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedList(listSearch.trim()), 280);
    return () => clearTimeout(t);
  }, [listSearch]);

  const load = useCallback(async (append = false, offset = 0) => {
    const mine = ++req.current;
    if (append) setLoadingMore(true);
    else setState('loading');
    try {
      const data = await assetsAPI.list({
        category: tab,
        status: status || undefined,
        search: debouncedList || undefined,
        limit: PAGE_SIZE,
        offset,
      });
      if (mine !== req.current) return;
      setItems((prev) => (append ? [...prev, ...(data.items || [])] : (data.items || [])));
      setTotal(data.total || 0);
      if (data.access) setAccess(data.access);
      setError('');
      setState('ready');
    } catch (err) {
      if (mine !== req.current) return;
      if (append) toast(err.message || 'Could not load more', 'error');
      else {
        setError(err.message || 'Could not load assets');
        setState('error');
      }
    } finally {
      if (mine === req.current) setLoadingMore(false);
    }
  }, [tab, status, debouncedList]);

  useEffect(() => { load(false, 0); }, [load]);

  const activeTab = useMemo(() => TABS.find((t) => t.key === tab) || TABS[0], [tab]);
  const allowCreate = access.create ?? canCreate('assets');
  const allowEdit = access.edit ?? canEdit('assets');
  const allowDelete = access.delete ?? canDelete('assets');

  const searchMobile = async () => {
    const q = mobileQuery.trim();
    if (q.length < 7) return toast('Enter a mobile number to search', 'error');
    setMobileBusy(true);
    try {
      setMobileResult(await assetsAPI.searchMobile(q));
    } catch (err) {
      toast(err.message || 'Search failed', 'error');
      setMobileResult(null);
    } finally {
      setMobileBusy(false);
    }
  };

  const onDownload = async (item) => {
    try {
      const { blob, filename } = await assetsAPI.downloadForm(item.id);
      saveBlob(blob, filename || (item.category === 'phone_sim' ? 'handover.xlsx' : 'handover.pdf'));
    } catch (err) {
      toast(err.message || 'Could not download form', 'error');
    }
  };

  const onDelete = async (item) => {
    const confirmed = await confirmDialog({
      title: `Delete handover for ${item.employee_name}?`,
      message: 'This cannot be undone.',
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
      tone: 'danger',
    });
    if (!confirmed) return;
    try {
      await assetsAPI.remove(item.id, item.category === 'phone_sim' && item.status === 'assigned');
      toast('Handover deleted');
      load(false);
      if (mobileResult) searchMobile();
    } catch (err) {
      toast(err.message || 'Could not delete', 'error');
    }
  };

  const refreshAll = () => {
    load(false, 0);
    if (mobileResult && mobileQuery.trim().length >= 7) searchMobile();
  };

  return (
    <>
      <div className="page-shell">
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Assets & Exit Clearance</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 md:text-3xl">Asset Handover Desk</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Phone &amp; SIM or Other assets. Issue, edit, return, delete, and re-download the official forms — with a full from–to history for every company mobile.
          </p>
        </div>

        <div className="flex animate-fade-up flex-col gap-3 lg:flex-row lg:items-center" style={{ animationDelay: '40ms' }}>
          <div className="flex gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card">
            {TABS.map(({ key, short, Icon }) => (
              <button
                key={key}
                type="button"
                onClick={() => { setTab(key); setMobileResult(null); setItems([]); }}
                className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-all ${
                  tab === key ? 'bg-navy-900 text-white shadow-card' : 'text-slate-500 hover:text-navy-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" /> {short}
              </button>
            ))}
          </div>

          <div className="relative flex-1 lg:max-w-sm">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className="input-base pl-9"
              value={listSearch}
              onChange={(e) => setListSearch(e.target.value)}
              placeholder={tab === 'phone_sim' ? 'Filter by name, mobile, SIM…' : 'Filter by name, tag, serial, particulars…'}
              maxLength={100}
            />
          </div>

          <div className="flex gap-1 rounded-xl border border-line bg-white p-1 shadow-card">
            {[['assigned', 'With employee'], ['returned', 'Returned'], ['', 'All']].map(([v, label]) => (
              <button
                key={label}
                type="button"
                onClick={() => setStatus(v)}
                className={`rounded-lg px-3 py-2 text-xs font-semibold ${status === v ? 'bg-navy-900 text-white' : 'text-slate-500'}`}
              >
                {label}
              </button>
            ))}
          </div>

          {allowCreate && (
            <button
              type="button"
              className="btn-gold inline-flex items-center justify-center gap-1.5 lg:ml-auto"
              onClick={() => setDialog({ type: tab === 'phone_sim' ? 'phone' : 'other' })}
            >
              <Plus className="h-4 w-4" />
              {tab === 'phone_sim' ? 'Issue Phone & SIM' : 'Issue Other Asset'}
            </button>
          )}
        </div>

        <p className="animate-fade-up text-xs text-slate-500" style={{ animationDelay: '60ms' }}>
          {activeTab.blurb}
        </p>

        {tab === 'phone_sim' && (
          <div className="card animate-fade-up space-y-3 p-5" style={{ animationDelay: '80ms' }}>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <label className="block min-w-0 flex-1">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Search by company mobile</span>
                <div className="relative mt-1">
                  <Phone className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    className="input-base num pl-9"
                    value={mobileQuery}
                    onChange={(e) => setMobileQuery(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') searchMobile(); }}
                    placeholder="Enter mobile — see who held it and from when to when"
                    maxLength={30}
                  />
                </div>
              </label>
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" disabled={mobileBusy} onClick={searchMobile}>
                {mobileBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                Look up
              </button>
            </div>

            {mobileResult && (
              <div className="rounded-xl border border-line bg-canvas/50 p-4">
                <p className="text-xs font-semibold text-navy-900">
                  Results for <span className="num">{mobileResult.query}</span>
                </p>
                {mobileResult.current && (
                  <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-900 ring-1 ring-emerald-200">
                    Currently with <strong>{mobileResult.current.employee_name}</strong>
                    {' '}({mobileResult.current.employee_code}) since {formatDay(mobileResult.current.handover_date)}
                  </p>
                )}
                {mobileResult.directory_match && (
                  <p className="mt-2 text-xs text-slate-500">
                    Directory company phone on {mobileResult.directory_match.full_name} ({mobileResult.directory_match.employee_id})
                    {mobileResult.directory_match.is_active ? '' : ' · inactive'}
                  </p>
                )}
                {mobileResult.history.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-500">No Phone &amp; SIM handover history for this number yet.</p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {mobileResult.history.map((h) => (
                      <li key={h.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-white px-3 py-2 text-xs ring-1 ring-line">
                        <span className="font-semibold text-navy-900">{h.employee_name}</span>
                        <span className="text-slate-500">{h.employee_code}</span>
                        <span className="num text-slate-500">
                          {formatDay(h.handover_date)}
                          {' → '}
                          {h.returned_date ? formatDay(h.returned_date) : 'present'}
                        </span>
                        <StatusBadge status={h.status} />
                        {h.sim_number && <span className="num text-slate-400">SIM {h.sim_number}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        )}

        {state === 'loading' && (
          <p className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading handovers…
          </p>
        )}

        {state === 'error' && (
          <div className="card space-y-3 p-8 text-center">
            <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
            <p className="text-sm font-semibold text-navy-900">{error}</p>
            <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={() => load(false)}>
              <RefreshCw className="h-3.5 w-3.5" /> Try again
            </button>
          </div>
        )}

        {state === 'ready' && items.length === 0 && (
          <div className="card p-10 text-center">
            <PackageSearch className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-3 text-sm font-semibold text-navy-900">No handovers here yet</p>
            <p className="mt-1 text-xs text-slate-500">
              {allowCreate
                ? `Use “Issue ${tab === 'phone_sim' ? 'Phone & SIM' : 'Other Asset'}” to create the first record.`
                : 'Ask an admin for create access on Assets.'}
            </p>
          </div>
        )}

        {state === 'ready' && items.length > 0 && (
          <>
            <p className="text-xs text-slate-500">Showing {items.length} of {total}</p>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {items.map((item) => (
                <HandoverCard
                  key={item.id}
                  item={item}
                  canEdit={allowEdit}
                  canDelete={allowDelete}
                  onReturn={(row) => setDialog({ type: 'return', item: row })}
                  onDownload={onDownload}
                  onEdit={(row) => setDialog({ type: row.category === 'phone_sim' ? 'phone' : 'other', item: row })}
                  onDelete={onDelete}
                />
              ))}
            </div>
            {items.length < total && (
              <div className="flex justify-center">
                <button type="button" className="btn-ghost inline-flex items-center gap-1.5" disabled={loadingMore} onClick={() => load(true, items.length)}>
                  {loadingMore && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Show more ({total - items.length} left)
                </button>
              </div>
            )}
          </>
        )}
      </div>

      {dialog?.type === 'phone' && (
        <PhoneSimDialog initial={dialog.item || null} onClose={() => setDialog(null)} onDone={refreshAll} />
      )}
      {dialog?.type === 'other' && (
        <OtherDialog initial={dialog.item || null} onClose={() => setDialog(null)} onDone={refreshAll} />
      )}
      {dialog?.type === 'return' && dialog.item && (
        <ReturnDialog item={dialog.item} onClose={() => setDialog(null)} onDone={refreshAll} />
      )}

      <Footer />
    </>
  );
}
