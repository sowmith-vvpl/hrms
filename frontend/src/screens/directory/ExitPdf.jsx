import { useCallback, useEffect, useRef, useState } from 'react';
import {
  X, Loader2, FileText, Printer, Download, ExternalLink, AlertCircle, RefreshCw, AlertTriangle,
} from 'lucide-react';
import { exitAPI } from '../../services/api';

/**
 * Fetches the filled exit interview as a PDF and keeps an object URL for it.
 * The URL is released when the PDF is replaced or the component goes away.
 */
export function useExitPdf(interviewId) {
  const [state, setState] = useState('loading'); // loading | ready | error
  const [pdf, setPdf] = useState(null); // { url, filename }
  const [error, setError] = useState('');
  const urlRef = useRef(null);

  const load = useCallback(() => {
    if (interviewId == null) return undefined; // nothing to fetch yet
    let cancelled = false;
    setState('loading');
    setError('');
    exitAPI
      .pdf(interviewId)
      .then((result) => {
        if (cancelled) return;
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        urlRef.current = URL.createObjectURL(result.blob);
        setPdf({ url: urlRef.current, filename: result.filename || 'Exit Interview.pdf' });
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not create the PDF');
        setState('error');
      });
    return () => { cancelled = true; };
  }, [interviewId]);

  useEffect(() => load(), [load]);
  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current); }, []);

  return { state, pdf, error, reload: load };
}

/** The PDF with Print, Download and Open in new tab. Printing uses the same file the server drew. */
export function ExitPdfView({ pdf, state, error, onReload, tall = false }) {
  const frame = useRef(null);

  if (state === 'loading') {
    return (
      <p className="flex items-center justify-center gap-2 px-5 py-16 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Preparing the form…
      </p>
    );
  }
  if (state === 'error') {
    return (
      <div className="space-y-3 px-5 py-14 text-center">
        <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
        <p className="text-sm font-semibold text-navy-900">{error}</p>
        <button type="button" onClick={onReload} className="btn-ghost inline-flex items-center gap-1.5">
          <RefreshCw className="h-3.5 w-3.5" /> Try again
        </button>
      </div>
    );
  }

  const print = () => {
    try {
      frame.current.contentWindow.focus();
      frame.current.contentWindow.print();
    } catch {
      window.open(pdf.url, '_blank', 'noopener');
    }
  };
  const download = () => {
    const a = document.createElement('a');
    a.href = pdf.url;
    a.download = pdf.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  return (
    <div className="space-y-3">
      <iframe
        ref={frame}
        title="Exit interview preview"
        src={pdf.url}
        className={`w-full rounded-lg border border-line bg-white ${tall ? 'h-[66vh]' : 'h-[62vh]'}`}
      />
      <p className="text-center text-[11px] text-slate-500">
        If the preview stays blank on your device, use “Open in new tab” or “Download PDF”.
      </p>
      <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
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
  );
}

export const FontNotice = () => (
  <div className="flex gap-2.5 rounded-xl border border-amber-300/60 bg-amber-50 px-3.5 py-3 text-[11px] leading-relaxed text-amber-900">
    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
    <p>
      This copy uses a substitute font because Verdana is not available on the server. The wording and layout are the
      same; line breaks can differ slightly from the original form.
    </p>
  </div>
);

/** A finished exit interview opened from the employee's profile (reprint any time). */
export function ExitPdfDialog({ interview, employeeName, onClose }) {
  const { state, pdf, error, reload } = useExitPdf(interview.id);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, []);
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Exit interview">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-navy-900/50 backdrop-blur-[1px]" onClick={onClose} />
      <div className="relative flex max-h-[95vh] w-full max-w-4xl animate-fade-up flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
        <div className="flex shrink-0 items-center justify-between gap-3 bg-navy-900 px-5 py-4 sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gold-500/15 text-gold-400">
              <FileText className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <h2 className="truncate font-display text-base font-semibold text-white sm:text-lg">Exit interview</h2>
              <p className="truncate text-[11px] text-slate-300">{pdf?.filename || employeeName}</p>
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-slate-100 px-3 py-3 sm:px-5">
          {interview.exact_font === false && <FontNotice />}
          <ExitPdfView pdf={pdf} state={state} error={error} onReload={reload} />
        </div>
      </div>
    </div>
  );
}
