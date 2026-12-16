import { render } from '@testing-library/react';
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom';
import App from '../App.jsx';
import { AuthProvider } from '../auth/AuthContext.jsx';
import { ToastProvider } from '../components/Toast.jsx';

function Where() {
  const loc = useLocation();
  return <output data-testid="location">{loc.pathname}</output>;
}

export function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <ToastProvider><App /></ToastProvider>
        <Routes><Route path="*" element={<Where />} /></Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}
