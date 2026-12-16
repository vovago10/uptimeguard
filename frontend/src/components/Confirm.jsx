export default function Confirm({ text, confirmLabel = 'Так, виконати', danger = true, onConfirm, onCancel, busy }) {
  return (
    <div className={`confirm ${danger ? 'confirm--danger' : ''}`} role="alertdialog" aria-label={text}>
      <p>{text}</p>
      <div className="confirm__actions">
        <button type="button" className="btn btn--ghost" onClick={onCancel} disabled={busy}>Скасувати</button>
        <button type="button" className={`btn ${danger ? 'btn--solid-danger' : 'btn--primary'}`} onClick={onConfirm} disabled={busy}>
          {busy ? 'Зачекайте…' : confirmLabel}
        </button>
      </div>
    </div>
  );
}
