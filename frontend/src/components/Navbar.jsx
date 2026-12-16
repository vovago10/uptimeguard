import { useEffect, useRef, useState } from 'react';
import { NavLink, Link, useNavigate } from 'react-router-dom';
import { useAuth, roleName, Avatar } from '../auth/AuthContext.jsx';

function Logo({ to = '/' }) {
  return (
    <Link to={to} className="logo">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill="#1e88e5" />
        <path d="M5 17h6l3-7 4 13 3-6h6" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span>Uptime<b>Guard</b></span>
    </Link>
  );
}

function ProfileMenu({ onNavigate }) {
  const { user, accounts, logout, switchTo, leaveForAnother } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const others = accounts.filter((a) => a.email !== user.email);

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc); };
  }, [open]);

  const go = (to) => { setOpen(false); onNavigate(); navigate(to); };
  const pick = async (a) => {
    setOpen(false);
    onNavigate();
    if (await switchTo(a)) navigate('/dashboard');
    else { leaveForAnother(); navigate(`/login?email=${encodeURIComponent(a.email)}`); }
  };
  const add = () => { setOpen(false); onNavigate(); leaveForAnother(); navigate('/login'); };
  const exit = () => { setOpen(false); onNavigate(); logout(); navigate('/'); };

  return (
    <div className="profile" ref={box}>
      <button type="button" className="profile__btn" aria-haspopup="menu" aria-expanded={open}
        aria-label={`Профіль: ${user.fullName}`} onClick={() => setOpen(!open)}>
        <Avatar user={user} size={32} />
        <span className="nav__role"><span>{user.fullName.split(/\s+/)[0]}</span><small>{roleName()}</small></span>
        <span className={`profile__caret ${open ? 'profile__caret--up' : ''}`} aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="profile__menu" role="menu" aria-label="Меню профілю">
          <div className="profile__head">
            <Avatar user={user} size={44} />
            <div><b>{user.fullName}</b><small>{user.email}</small></div>
          </div>
          <button type="button" role="menuitem" className="profile__item" onClick={() => go('/profile')}>
            <span aria-hidden="true">⚙</span> Налаштування профілю
          </button>
          <div className="profile__sep">Змінити акаунт</div>
          {others.map((a) => (
            <button key={a.email} type="button" role="menuitem" className="profile__item profile__acc" onClick={() => pick(a)}>
              <Avatar user={a} size={28} />
              <span><span>{a.fullName}</span><small>{a.email}{a.token ? '' : ' · потрібен вхід'}</small></span>
            </button>
          ))}
          <button type="button" role="menuitem" className="profile__item" onClick={add}>
            <span aria-hidden="true">＋</span> Додати акаунт
          </button>
          <div className="profile__line" />
          <button type="button" role="menuitem" className="profile__item profile__exit" onClick={exit}>
            <span aria-hidden="true">⎋</span> Вийти
          </button>
        </div>
      )}
    </div>
  );
}

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const { user } = useAuth();
  const links = user
    ? [{ to: '/dashboard', label: 'Дашборд' }, { to: '/logs', label: 'Логи' }, { to: '/report', label: 'Звіт надійності' },
      { to: '/devops', label: 'DevOps' }]
    : [{ to: '/', label: 'Головна' }];
  return (
    <header className="navbar">
      <div className="container navbar__inner">
        <Logo to={user ? '/dashboard' : '/'} />
        <button className="burger" aria-label={open ? 'Закрити меню' : 'Відкрити меню'} aria-expanded={open} aria-controls="main-nav" onClick={() => setOpen(!open)}>
          <span /><span /><span />
        </button>
        <nav id="main-nav" aria-label="Головне меню" className={`nav ${open ? 'nav--open' : ''}`}>
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.to === '/'} onClick={() => setOpen(false)}
              className={({ isActive }) => `nav__link ${isActive ? 'nav__link--active' : ''}`}>
              {l.label}
            </NavLink>
          ))}
          {user ? <ProfileMenu onNavigate={() => setOpen(false)} /> : (
            <NavLink to="/login" onClick={() => setOpen(false)} className={({ isActive }) => `nav__link nav__login ${isActive ? 'nav__link--active' : ''}`}>Увійти</NavLink>
          )}
        </nav>
      </div>
    </header>
  );
}
