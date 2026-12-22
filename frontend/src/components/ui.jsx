import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, X, AlertCircle, AlertTriangle } from 'lucide-react';

// Queue to store toasts if pushToast isn't ready yet
let toastQueue = [];
let pushToast = null;
let lastToastKey = '';
let lastToastAt = 0;

export const toast = (msg, type = 'success') => {
  const key = `${type}:${msg}`;
  const now = Date.now();
  // Prevent identical toast spam within 800ms (StrictMode / double-submit)
  if (key === lastToastKey && now - lastToastAt < 800) {
    return;
  }
  lastToastKey = key;
  lastToastAt = now;

  if (pushToast) {
    pushToast({ msg, type });
  } else {
    toastQueue.push({ msg, type });
  }
};

let confirmResolver = null;
let pushConfirm = null;
let pendingConfirm = null;

const normalizeConfirm = (options) => {
  const opts = typeof options === 'string' ? { message: options } : (options || {});
  return {
    title: opts.title || 'Please confirm',
    message: opts.message || '',
    confirmLabel: opts.confirmLabel || 'OK',
    cancelLabel: opts.cancelLabel || 'Cancel',
    tone: opts.tone === 'default' ? 'default' : 'danger',
  };
};

/** In-app OK/Cancel dialog. Never uses the browser's localhost confirm box. */
export const confirmDialog = (options) =>
  new Promise((resolve) => {
    if (confirmResolver) confirmResolver(false);
    confirmResolver = resolve;
    const payload = normalizeConfirm(options);
    if (pushConfirm) pushConfirm(payload);
    else pendingConfirm = payload;
  });

export function ToastHost() {
  const [items, setItems] = useState([]);
  const idRef = useRef(0);

  useEffect(() => {
    pushToast = ({ msg, type = 'success' }) => {
      const id = ++idRef.current;
      setItems((p) => [...p, { id, msg, type }]);

      setTimeout(() => {
        setItems((p) => p.filter((t) => t.id !== id));
      }, 4000);
    };

    toastQueue.forEach((t) => pushToast(t));
    toastQueue = [];

    const nativeAlert = window.alert.bind(window);
    window.alert = (message) => {
      toast(String(message ?? ''), 'error');
    };

    return () => {
      pushToast = null;
      window.alert = nativeAlert;
    };
  }, []);

  return (
    <div className="pointer-events-none fixed top-24 md:top-16 left-1/2 z-[100] flex w-full max-w-md -translate-x-1/2 flex-col items-center gap-2 px-4">
      {items.map((t) => {
        const isError = t.type === 'error';
        
        return (
          <div
            key={t.id}
            className={`pointer-events-auto flex w-full items-center gap-3 rounded-xl border px-4 py-3 shadow-lg animate-slide-in-down ${
              isError 
                ? 'border-red-400 bg-red-50' 
                : 'border-emerald-300 bg-emerald-50'
            }`}
          >
            {isError ? (
              <AlertCircle className="h-5 w-5 shrink-0 text-red-600" />
            ) : (
              <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
            )}
            <span className={`text-sm font-semibold ${
              isError 
                ? 'text-red-700' 
                : 'text-emerald-700'
            }`}>{t.msg}</span>
            <button
              onClick={() => setItems((p) => p.filter((x) => x.id !== t.id))}
              className={`ml-auto rounded-lg p-1 transition-colors ${
                isError
                  ? 'text-red-400 hover:bg-red-100 hover:text-red-700'
                  : 'text-emerald-400 hover:bg-emerald-100 hover:text-emerald-700'
              }`}
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}

export function ConfirmHost() {
  const [dialog, setDialog] = useState(null);

  useEffect(() => {
    pushConfirm = setDialog;
    if (pendingConfirm) {
      setDialog(pendingConfirm);
      pendingConfirm = null;
    }
    return () => {
      pushConfirm = null;
    };
  }, []);

  useEffect(() => {
    if (!dialog) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') finish(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dialog]);

  const finish = (ok) => {
    setDialog(null);
    const resolve = confirmResolver;
    confirmResolver = null;
    if (resolve) resolve(ok);
  };

  if (!dialog) return null;

  const danger = dialog.tone !== 'default';

  return (
    <div
      className="fixed inset-0 z-[110] flex items-center justify-center bg-navy-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="app-confirm-title"
      onClick={() => finish(false)}
    >
      <div
        className="w-full max-w-md rounded-2xl border border-line bg-white p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <div className={`mt-0.5 rounded-full p-2 ${danger ? 'bg-amber-50' : 'bg-navy-900/5'}`}>
            <AlertTriangle className={`h-5 w-5 ${danger ? 'text-amber-600' : 'text-navy-900'}`} />
          </div>
          <div className="min-w-0 flex-1">
            <h2 id="app-confirm-title" className="text-base font-semibold text-navy-900">
              {dialog.title}
            </h2>
            {dialog.message ? (
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-600">
                {dialog.message}
              </p>
            ) : null}
          </div>
        </div>
        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={() => finish(false)}
            className="rounded-lg border border-line px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            {dialog.cancelLabel}
          </button>
          <button
            type="button"
            autoFocus
            onClick={() => finish(true)}
            className={`rounded-lg px-4 py-2 text-sm font-semibold text-white ${
              danger ? 'bg-rose-600 hover:bg-rose-700' : 'bg-navy-900 hover:bg-navy-800'
            }`}
          >
            {dialog.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function Sparkline({ points, className = '' }) {
  const w = 96;
  const h = 32;
  const max = Math.max(...points, 1);
  const min = Math.min(...points);
  const span = max - min || 1;
  const step = w / (points.length - 1);
  const coords = points.map((p, i) => `${(i * step).toFixed(1)},${(h - 4 - ((p - min) / span) * (h - 8)).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className={className} preserveAspectRatio="none" aria-hidden>
      <polyline
        points={`0,${h} ${coords.join(' ')} ${w},${h}`}
        fill="currentColor"
        className="text-gold-500/10"
        stroke="none"
      />
      <polyline
        points={coords.join(' ')}
        fill="none"
        stroke="currentColor"
        className="text-gold-500"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Progress({ value, tone = 'gold' }) {
  const tones = {
    gold: 'bg-gradient-to-r from-gold-600 to-gold-400',
    emerald: 'bg-gradient-to-r from-emerald-600 to-emerald-400',
    sky: 'bg-gradient-to-r from-sky-600 to-sky-400',
  };
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      <div
        className={`h-full rounded-full ${tones[tone]} transition-all duration-700 ease-out`}
        style={{ width: `${value}%` }}
      />
    </div>
  );
}

export function SectionTitle({ children, sub }) {
  return (
    <div>
      <h2 className="text-base font-bold text-navy-900">{children}</h2>
      {sub && <p className="mt-0.5 text-xs text-slate-500">{sub}</p>}
    </div>
  );
}

export function EmptyHint({ children }) {
  return <p className="px-1 py-8 text-center text-sm text-slate-400">{children}</p>;
}
