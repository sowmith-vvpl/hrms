import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  X, Loader2, Award, Download, ExternalLink, Printer, Search, ArrowLeft, AlertCircle, RefreshCw, BadgeCheck, Building2,
} from 'lucide-react';
import { toast } from '../../components/ui';
import { certificateAPI, employeeAPI } from '../../services/api';

const SEARCH_DELAY_MS = 280;

function currentMonthValue() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
}

function monthLabel(value) {
  if (!/^\d{4}-\d{2}$/.test(value || '')) return '';
  const [y, m] = value.split('-').map(Number);
  return new Date(y, m - 1, 1).toLocaleString('en-IN', { month: 'long', year: 'numeric' });
}

/**
 * Certificate flow: pick type → pick employee + month → preview/download PDF
 * (same Word layout as the designed certificates).
 */
export function CertificateDialog({ onClose }) {
  const [types, setTypes] = useState([]);
  const [boot, setBoot] = useState('loading'); // loading | ready | error
  const [bootError, setBootError] = useState('');
  const [selectedType, setSelectedType] = useState(null);

  const [searchText, setSearchText] = useState('');
  const [search, setSearch] = useState('');
  const [people, setPeople] = useState([]);
  const [searching, setSearching] = useState(false);
  const [employee, setEmployee] = useState(null);
  const [awardMonth, setAwardMonth] = useState(currentMonthValue);

  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(null); // { url, filename, title }

  const searchReq = useRef(0);
  const previewUrlRef = useRef(null);

  const clearPreview = useCallback(() => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = null;
    }
    setPreview(null);
  }, []);

  useEffect(() => () => clearPreview(), [clearPreview]);

  const loadTypes = useCallback(async () => {
    setBoot('loading');
    setBootError('');
    try {
      const data = await certificateAPI.types();
      setTypes(data.types || []);
      setBoot('ready');
    } catch (err) {
      setBootError(err.message || 'Could not load certificate types');
      setBoot('error');
    }
  }, []);

  useEffect(() => { loadTypes(); }, [loadTypes]);

  useEffect(() => {
    const t = setTimeout(() => setSearch(searchText.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(t);
  }, [searchText]);

  useEffect(() => {
    if (!selectedType || employee) return undefined;
    const mine = ++searchReq.current;
    setSearching(true);
    employeeAPI
      .list({ search: search || undefined, status: 'active', limit: 20, offset: 0 })
      .then((data) => {
        if (mine !== searchReq.current) return;
        setPeople(data.items || []);
      })
      .catch((err) => {
        if (mine !== searchReq.current) return;
        setPeople([]);
        toast(err.message || 'Could not search employees', 'error');
      })
      .finally(() => {
        if (mine === searchReq.current) setSearching(false);
      });
    return undefined;
  }, [search, selectedType, employee]);

  const canGenerate = Boolean(selectedType && employee && awardMonth);

  const generate = async () => {
    if (!canGenerate || busy) return;
    setBusy(true);
    try {
      const result = await certificateAPI.generate({
        certificate_key: selectedType.key,
        employee_profile_id: employee.id,
        award_month: awardMonth,
      });
      clearPreview();
      const url = URL.createObjectURL(result.blob);
      previewUrlRef.current = url;
      setPreview({
        url,
        filename: result.filename || 'certificate.pdf',
        title: result.title || selectedType.title,
      });
    } catch (err) {
      toast(err.message || 'Could not generate the certificate', 'error');
    } finally {
      setBusy(false);
    }
  };

  const download = () => {
    if (!preview?.url) return;
    const a = document.createElement('a');
    a.href = preview.url;
    a.download = preview.filename || 'certificate.pdf';
    a.click();
  };

  const printPdf = () => {
    if (!preview?.url) return;
    const w = window.open(preview.url, '_blank', 'noopener,noreferrer');
    if (w) {
      const trigger = () => {
        try { w.focus(); w.print(); } catch { /* ignore */ }
      };
      setTimeout(trigger, 500);
    }
  };

  const subtitle = useMemo(() => {
    if (preview) return 'Preview — download or print when ready';
    if (!selectedType) return 'Choose which certificate to issue';
    if (!employee) return 'Select the employee to honour';
    return `Award month: ${monthLabel(awardMonth) || awardMonth}`;
  }, [preview, selectedType, employee, awardMonth]);

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-navy-950/50 p-0 sm:items-center sm:p-4" role="dialog" aria-modal="true">
      <div className="flex max-h-[100dvh] w-full max-w-3xl flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:max-h-[90vh] sm:rounded-2xl">
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-sm font-bold text-navy-900">
              <Award className="h-4 w-4 text-gold-500" />
              {preview ? preview.title : selectedType ? selectedType.title : 'Certificate'}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>
          </div>
          <button type="button" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-navy-900" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {boot === 'loading' && (
            <p className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading…
            </p>
          )}

          {boot === 'error' && (
            <div className="space-y-3 py-10 text-center">
              <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
              <p className="text-sm font-semibold text-navy-900">{bootError}</p>
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={loadTypes}>
                <RefreshCw className="h-3.5 w-3.5" /> Try again
              </button>
            </div>
          )}

          {boot === 'ready' && !preview && !selectedType && (
            <div className="grid gap-3 sm:grid-cols-2">
              {types.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => {
                    setSelectedType(t);
                    setEmployee(null);
                    setSearchText('');
                    setSearch('');
                    setPeople([]);
                  }}
                  className="rounded-2xl border border-line bg-slate-50/80 p-5 text-left transition hover:border-gold-500/40 hover:bg-gold-500/5"
                >
                  <p className="text-sm font-bold text-navy-900">{t.title}</p>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-500">{t.description}</p>
                </button>
              ))}
              {types.length === 0 && (
                <p className="sm:col-span-2 py-10 text-center text-sm text-slate-500">No certificate types are configured.</p>
              )}
            </div>
          )}

          {boot === 'ready' && !preview && selectedType && (
            <div className="space-y-5">
              <button
                type="button"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-navy-900"
                onClick={() => { setSelectedType(null); setEmployee(null); clearPreview(); }}
              >
                <ArrowLeft className="h-3.5 w-3.5" /> All certificates
              </button>

              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Award month</span>
                <input
                  type="month"
                  className="input-base mt-1 num max-w-xs"
                  value={awardMonth}
                  onChange={(e) => setAwardMonth(e.target.value)}
                />
              </label>

              {!employee ? (
                <div className="space-y-3">
                  <div className="relative">
                    <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      value={searchText}
                      onChange={(e) => setSearchText(e.target.value)}
                      placeholder="Search employee name or ID…"
                      className="input-base pl-9"
                      maxLength={100}
                      autoFocus
                    />
                  </div>
                  {searching && (
                    <p className="flex items-center gap-2 text-xs text-slate-500">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" /> Searching…
                    </p>
                  )}
                  <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
                    {people.map((p) => (
                      <li key={p.id}>
                        <button
                          type="button"
                          className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-slate-50"
                          onClick={() => setEmployee(p)}
                        >
                          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-navy-900 text-[11px] font-bold text-gold-400">
                            {(p.full_name || '?').split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase()}
                          </span>
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-semibold text-navy-900">{p.full_name}</span>
                            <span className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
                              <span className="num inline-flex items-center gap-1"><BadgeCheck className="h-3 w-3" />{p.employee_id}</span>
                              <span className="inline-flex items-center gap-1"><Building2 className="h-3 w-3" />{p.department || '—'}</span>
                            </span>
                          </span>
                        </button>
                      </li>
                    ))}
                    {!searching && people.length === 0 && (
                      <li className="px-4 py-8 text-center text-xs text-slate-500">No active employees match this search.</li>
                    )}
                  </ul>
                </div>
              ) : (
                <div className="rounded-xl border border-line bg-slate-50/80 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-bold text-navy-900">{employee.full_name}</p>
                      <p className="mt-1 text-xs text-slate-500">
                        {employee.employee_id}
                        {employee.department ? ` · ${employee.department}` : ''}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">Month: {monthLabel(awardMonth)}</p>
                    </div>
                    <button
                      type="button"
                      className="shrink-0 text-xs font-semibold text-slate-500 hover:text-navy-900"
                      onClick={() => setEmployee(null)}
                    >
                      Change
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {preview && (
            <div className="space-y-3">
              <iframe title="Certificate preview" src={preview.url} className="h-[min(62vh,560px)] w-full rounded-xl border border-line bg-slate-100" />
            </div>
          )}
        </div>

        <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-5 py-3">
          {preview ? (
            <>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => { clearPreview(); }}
              >
                Back
              </button>
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={printPdf}>
                <Printer className="h-4 w-4" /> Print
              </button>
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={() => window.open(preview.url, '_blank', 'noopener,noreferrer')}>
                <ExternalLink className="h-4 w-4" /> Open
              </button>
              <button type="button" className="btn-gold inline-flex items-center gap-1.5" onClick={download}>
                <Download className="h-4 w-4" /> Download PDF
              </button>
            </>
          ) : (
            <>
              <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
              <button
                type="button"
                className="btn-gold inline-flex items-center gap-1.5"
                disabled={!canGenerate || busy || boot !== 'ready'}
                onClick={generate}
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Award className="h-4 w-4" />}
                {busy ? 'Creating PDF…' : 'Generate PDF'}
              </button>
            </>
          )}
        </footer>
      </div>
    </div>
  );
}
