import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  X, Loader2, FileText, Printer, Download, ExternalLink, ArrowLeft, AlertTriangle, AlertCircle, RefreshCw,
} from 'lucide-react';
import { toast } from '../../components/ui';
import { letterAPI } from '../../services/api';
import { describeEmployeeError, shiftTodayIso, todayIso } from '../../utils/employeeView';

const digitsOnly = (v) => String(v ?? '').replace(/[^\d]/g, '');

/** Opening values for the form: what we already know about the person, then the template's defaults. */
function initialValues(template, employee) {
  const fullName = (employee?.full_name || '').trim();
  const known = {
    full_name: fullName,
    first_name: fullName.split(/\s+/)[0] || '',
    employee_id: employee?.employee_id || '',
    designation: employee?.designation || '',
    date_of_joining: employee?.date_of_joining || '',
    last_working_day: employee?.exit?.last_working_day || '',
  };
  const values = {};
  for (const f of template.fields) {
    let value = '';
    if (f.prefill && known[f.prefill]) value = known[f.prefill];
    else if (f.default === 'today') value = todayIso();
    else if (f.default !== undefined && f.default !== null) value = String(f.default);

    if (f.type === 'date' && value) {
      const outside = value < shiftTodayIso(f.min_days ?? -366) || value > shiftTodayIso(f.max_days ?? 366);
      if (outside) value = f.default === 'today' ? todayIso() : '';
    }
    values[f.key] = value;
  }
  return values;
}

/**
 * Which letter type opens first. For someone who has resigned it is the relieving letter (normally
 * it already exists, prepared automatically). Otherwise the first type.
 */
function openingTemplate(list, employee) {
  if (employee?.exit) {
    const match = list.find((t) => t.key === 'relieving');
    if (match) return match;
  }
  return list[0];
}

function Field({ field, value, onChange, inputRef, highlight = false }) {
  const label = (
    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
      {field.label}{field.required && <span className="text-rose-500"> *</span>}
    </span>
  );
  let input;
  if (field.type === 'date') {
    input = (
      <input
        ref={inputRef}
        type="date"
        className="input-base num"
        value={value}
        min={shiftTodayIso(field.min_days ?? -366)}
        max={shiftTodayIso(field.max_days ?? 366)}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  } else if (field.type === 'money') {
    input = (
      <input
        ref={inputRef}
        className="input-base num"
        inputMode="numeric"
        autoComplete="off"
        maxLength={14}
        value={value ? Number(value).toLocaleString('en-IN') : ''}
        onChange={(e) => onChange(digitsOnly(e.target.value).replace(/^0+(?=\d)/, ''))}
        placeholder="e.g. 3,28,000"
      />
    );
  } else {
    input = (
      <input
        ref={inputRef}
        className="input-base"
        autoComplete="off"
        maxLength={field.max_length || 100}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  return (
    <label className={`block min-w-0 ${highlight ? 'rounded-xl border border-gold-500/40 bg-gold-500/5 p-3.5 sm:col-span-2' : ''}`}>
      {label}
      <div className="mt-1">{input}</div>
      {field.hint && <span className="mt-1 block text-[11px] text-slate-500">{field.hint}</span>}
    </label>
  );
}

/**
 * Generate or reprint a letter.
 *   - New letter: asks for the details (the letter date first, every time), then shows the PDF.
 *   - `existing`: a letter that was already issued; opens its PDF straight away.
 * Printing, downloading and opening in a tab all use the same PDF the server drew.
 */
export function LetterDialog({ employee = null, existing = null, onClose, onIssued }) {
  const [phase, setPhase] = useState('loading'); // loading | form | preview | error
  const [templates, setTemplates] = useState([]);
  const [font, setFont] = useState(null);
  const [templateKey, setTemplateKey] = useState('');
  const [values, setValues] = useState({});
  const [pdf, setPdf] = useState(null); // { url, filename, exactFont }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const inFlight = useRef(false);
  const firstField = useRef(null);
  const frame = useRef(null);

  const template = useMemo(() => templates.find((t) => t.key === templateKey) || null, [templates, templateKey]);

  // The object URL of the PDF is released when it is replaced or the dialog closes
  useEffect(() => () => { if (pdf?.url) URL.revokeObjectURL(pdf.url); }, [pdf]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !busy) onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy, onClose]);

  const showPdf = useCallback((result, exactFont, family) => {
    setPdf({ url: URL.createObjectURL(result.blob), filename: result.filename || 'Letter.pdf', exactFont, family });
    setPhase('preview');
  }, []);

  // Who the letter is for is read once when the dialog opens, so a refresh of the page behind it
  // can never wipe what has been typed.
  const opening = useRef({ employee, existing });

  const start = useCallback(() => {
    const { employee: person, existing: issued } = opening.current;
    let cancelled = false;
    setPhase('loading');
    setError('');
    const work = issued
      ? letterAPI.pdf(issued.id).then((result) => { if (!cancelled) showPdf(result, issued.exact_font, issued.font_family); })
      : letterAPI.templates().then((data) => {
        if (cancelled) return;
        const list = data.templates || [];
        setTemplates(list);
        setFont(data.font || null);
        if (list.length === 0) throw new Error('No letter types are set up yet');
        const first = openingTemplate(list, person);
        setTemplateKey(first.key);
        setValues(initialValues(first, person));
        setPhase('form');
      });
    work.catch((err) => {
      if (cancelled) return;
      setError(err.message || 'Could not open the letter');
      setPhase('error');
    });
    return () => { cancelled = true; };
  }, [showPdf]);

  useEffect(() => start(), [start]);

  useEffect(() => {
    if (phase === 'form') firstField.current?.focus();
  }, [phase, templateKey]);

  const chooseTemplate = (key) => {
    const next = templates.find((t) => t.key === key);
    if (!next) return;
    setTemplateKey(key);
    setValues(initialValues(next, opening.current.employee));
  };

  const submit = async (e) => {
    e.preventDefault();
    if (inFlight.current || !template) return;

    const fields = {};
    for (const f of template.fields) {
      const raw = String(values[f.key] ?? '').trim();
      if (f.required && !raw) return toast(`Enter ${f.label}`, 'error');
      fields[f.key] = f.type === 'money' ? parseInt(raw, 10) : raw;
    }

    inFlight.current = true;
    setBusy(true);
    try {
      // One round-trip: save + draw the PDF once (avoids generating it twice)
      const result = await letterAPI.issueWithPdf({
        template_key: template.key,
        employee_profile_id: employee?.id ?? null,
        fields,
      });
      onIssued?.(result.letter);
      showPdf(result, result.letter.exact_font, result.letter.font_family);
    } catch (err) {
      toast(describeEmployeeError(err), 'error');
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };

  const print = () => {
    if (!pdf) return;
    try {
      frame.current.contentWindow.focus();
      frame.current.contentWindow.print();
    } catch {
      window.open(pdf.url, '_blank', 'noopener');
    }
  };

  const download = () => {
    if (!pdf) return;
    const a = document.createElement('a');
    a.href = pdf.url;
    a.download = pdf.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const wide = phase === 'preview';
  // Each letter type has its own font (and its own substitute if the original is not on the server)
  const templateFont = template?.font || font;
  const showFontNotice = phase === 'preview' ? pdf && pdf.exactFont === false : templateFont && templateFont.exact === false;
  const familyName = (phase === 'preview' ? pdf?.family : templateFont?.family) || 'Aptos';
  const fontNotice = (
    <div className="flex gap-2.5 rounded-xl border border-amber-300/60 bg-amber-50 px-3.5 py-3 text-[11px] leading-relaxed text-amber-900">
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <p>
        {templateFont?.font && phase !== 'preview' ? `This copy is printed in ${templateFont.font}, ` : 'This copy uses a substitute font, '}
        because the original letter font ({familyName}) is not installed on the server. The wording, layout and
        letterhead are the same; letters can differ by a word break here and there. Ask your administrator
        to add the {familyName} font files to get a letter identical to the original.
      </p>
    </div>
  );

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Letter">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-navy-900/50 backdrop-blur-[1px]" onClick={() => !busy && onClose()} />
      <div
        className={`relative flex max-h-[95vh] w-full animate-fade-up flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl ${
          wide ? 'max-w-4xl' : 'max-w-2xl'
        }`}
      >
        <div className="flex shrink-0 items-center justify-between gap-3 bg-navy-900 px-5 py-4 sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gold-500/15 text-gold-400">
              <FileText className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <h2 className="truncate font-display text-base font-semibold text-white sm:text-lg">
                {phase === 'preview' ? 'Your letter is ready' : existing ? existing.title : 'Generate a letter'}
              </h2>
              <p className="truncate text-[11px] text-slate-300">
                {phase === 'preview'
                  ? pdf?.filename
                  : existing
                    ? `${existing.recipient_name} · ${existing.letter_date}`
                    : employee ? `For ${employee.full_name}` : 'For someone who is not in the directory yet'}
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close" className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        {phase === 'loading' && (
          <p className="flex items-center justify-center gap-2 px-5 py-16 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" /> {existing ? 'Preparing the letter…' : 'Loading…'}
          </p>
        )}

        {phase === 'error' && (
          <div className="space-y-3 px-5 py-14 text-center">
            <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
            <p className="text-sm font-semibold text-navy-900">{error}</p>
            <button type="button" onClick={start} className="btn-ghost inline-flex items-center gap-1.5">
              <RefreshCw className="h-3.5 w-3.5" /> Try again
            </button>
          </div>
        )}

        {phase === 'form' && template && (
          <form onSubmit={submit} noValidate className="flex min-h-0 flex-1 flex-col">
            <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5 sm:px-7">
              {templates.length > 1 && (
                <label className="block">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Type of letter</span>
                  <select className="input-base mt-1" value={templateKey} onChange={(e) => chooseTemplate(e.target.value)}>
                    {templates.map((t) => <option key={t.key} value={t.key}>{t.title}</option>)}
                  </select>
                </label>
              )}
              {template.description && <p className="text-xs text-slate-500">{template.description}</p>}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {template.fields.map((f, index) => (
                  <Field
                    key={`${template.key}-${f.key}`}
                    field={f}
                    value={values[f.key] ?? ''}
                    onChange={(v) => setValues((prev) => ({ ...prev, [f.key]: v }))}
                    inputRef={index === 0 ? firstField : undefined}
                    highlight={f.key === 'letter_date'}
                  />
                ))}
              </div>

              {showFontNotice && fontNotice}
              <p className="text-[11px] text-slate-400">Every letter you generate is recorded with your name.</p>
            </div>
            <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-line bg-canvas/60 px-5 py-3.5 sm:flex-row sm:justify-end sm:px-7">
              <button type="button" className="btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
              <button type="submit" className="btn-gold inline-flex items-center justify-center gap-1.5" disabled={busy}>
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5" />}
                Generate letter
              </button>
            </div>
          </form>
        )}

        {phase === 'preview' && pdf && (
          <>
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-slate-100 px-3 py-3 sm:px-5">
              {showFontNotice && fontNotice}
              <iframe
                ref={frame}
                title="Letter preview"
                src={pdf.url}
                className="h-[62vh] w-full rounded-lg border border-line bg-white"
              />
              <p className="text-center text-[11px] text-slate-500">
                If the preview stays blank on your device, use “Open in new tab” or “Download PDF”.
              </p>
            </div>
            <div className="flex shrink-0 flex-col gap-2 border-t border-line bg-canvas/60 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-7">
              {existing ? (
                <span />
              ) : (
                <button type="button" className="btn-ghost inline-flex items-center justify-center gap-1.5" onClick={() => setPhase('form')}>
                  <ArrowLeft className="h-3.5 w-3.5" /> Change details
                </button>
              )}
              <div className="flex flex-col gap-2 sm:flex-row">
                <a href={pdf.url} target="_blank" rel="noopener noreferrer" className="btn-ghost inline-flex items-center justify-center gap-1.5">
                  <ExternalLink className="h-3.5 w-3.5" /> Open in new tab
                </a>
                <button type="button" className="btn-ghost inline-flex items-center justify-center gap-1.5" onClick={download}>
                  <Download className="h-3.5 w-3.5" /> Download PDF
                </button>
                <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5" onClick={print}>
                  <Printer className="h-3.5 w-3.5" /> Print
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
