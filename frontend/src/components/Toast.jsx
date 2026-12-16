import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';

const ToastContext = createContext({ show: () => {} });

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const seq = useRef(0);
  const hide = useCallback((id) => setItems((list) => list.filter((t) => t.id !== id)), []);
  const show = useCallback((text, kind = 'ok', ms = 3500) => {
    const id = ++seq.current;
    setItems((list) => [...list.slice(-3), { id, text, kind }]);
    if (ms) setTimeout(() => hide(id), ms);
  }, [hide]);
  const value = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast toast--${t.kind}`}>
            <span className="toast__icon" aria-hidden="true">{t.kind === 'error' ? '✕' : '✓'}</span>
            <span>{t.text}</span>
            <button type="button" className="toast__close" aria-label="Закрити повідомлення" onClick={() => hide(t.id)}>✕</button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
