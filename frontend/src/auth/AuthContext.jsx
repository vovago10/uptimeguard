import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import * as api from '../api/client.js';

const AuthContext = createContext(null);
const ACCOUNTS_KEY = 'ug_accounts';

const loadAccounts = () => {
  try {
    const list = JSON.parse(localStorage.getItem(ACCOUNTS_KEY) || '[]');
    return Array.isArray(list) ? list.filter((a) => a && a.email) : [];
  } catch {
    return [];
  }
};
const storeAccounts = (list) => localStorage.setItem(ACCOUNTS_KEY, JSON.stringify(list.slice(0, 5)));

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(!api.getToken());
  const [accounts, setAccounts] = useState(loadAccounts);

  const change = useCallback((fn) => setAccounts((prev) => {
    const next = fn(prev);
    storeAccounts(next);
    return next;
  }), []);

  const remember = useCallback((u, token) => change((prev) => {
    const old = prev.find((a) => a.id === u.id || a.email === u.email);
    return [{ id: u.id, email: u.email, fullName: u.fullName, avatar: u.avatar ?? null,
      token: token === undefined ? old?.token ?? null : token }, ...prev.filter((a) => a !== old)];
  }), [change]);

  useEffect(() => {
    if (!api.getToken()) return;
    api.me().then((u) => { setUser(u); remember(u, api.getToken()); })
      .catch(() => api.setToken(null)).finally(() => setReady(true));
  }, [remember]);

  const logout = useCallback(() => {
    const token = api.getToken();
    change((prev) => prev.filter((a) => !token || a.token !== token));
    api.setToken(null);
    localStorage.removeItem('ug_mock_user');
    setUser(null);
  }, [change]);

  const expire = useCallback(() => {
    const token = api.getToken();
    change((prev) => prev.map((a) => (token && a.token === token ? { ...a, token: null } : a)));
    api.setToken(null);
    setUser(null);
  }, [change]);

  useEffect(() => {
    window.addEventListener('ug:logout', expire);
    return () => window.removeEventListener('ug:logout', expire);
  }, [expire]);

  const accept = ({ token, user: u }) => {
    api.setToken(token);
    setUser(u);
    remember(u, token);
    return u;
  };
  const login = (email, password) => api.login(email, password).then(accept);
  const register = (data) => api.register(data).then(accept);

  const updateUser = (u, token) => {
    if (token) api.setToken(token);
    setUser(u);
    remember(u, token ?? api.getToken());
  };

  const switchTo = async (account) => {
    if (!account.token) return false;
    const prevToken = api.getToken();
    api.setToken(account.token);
    try {
      const u = await api.me();
      setUser(u);
      remember(u, account.token);
      return true;
    } catch {
      api.setToken(prevToken);
      change((prev) => prev.map((a) => (a.email === account.email ? { ...a, token: null } : a)));
      return false;
    }
  };

  const leaveForAnother = () => {
    api.setToken(null);
    localStorage.removeItem('ug_mock_user');
    setUser(null);
  };

  const forget = (email) => change((prev) => prev.filter((a) => a.email !== email));

  return (
    <AuthContext.Provider value={{ user, ready, login, register, logout, updateUser, accounts, switchTo, leaveForAnother, forget }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
export const roleName = () => 'DevOps-інженер';
const initialsOf = (name = '') => name.split(/\s+/).filter(Boolean).map((w) => w[0]).join('').slice(0, 2).toUpperCase() || '?';

export function Avatar({ user, size = 32, className = '' }) {
  const style = { width: size, height: size, fontSize: Math.round(size * 0.4) };
  return user?.avatar
    ? <img className={`avatar avatar--img ${className}`} src={user.avatar} alt="" style={style} />
    : <span className={`avatar ${className}`} aria-hidden="true" style={style}>{initialsOf(user?.fullName)}</span>;
}
