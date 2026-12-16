import { afterEach, describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ConnectionInfo, { defaultApiBase } from '../components/ConnectionInfo.jsx';

const conn = { serverId: 'SRV-TEST01', apiKey: 'k3y-secret', url: 'https://site.example/' };
const realLocation = window.location;
const setLocation = (href) => {
  const u = new URL(href);
  Object.defineProperty(window, 'location', { configurable: true, value: { ...u, origin: u.origin, port: u.port, protocol: u.protocol, hostname: u.hostname } });
};
afterEach(() => Object.defineProperty(window, 'location', { configurable: true, value: realLocation }));

describe('швидке встановлення агента', () => {
  it('через тунель / nginx — адреса без :8000, команда містить SRV і ключ', () => {
    setLocation('https://demo.trycloudflare.com/dashboard');
    expect(defaultApiBase()).toBe('https://demo.trycloudflare.com');
    render(<ConnectionInfo connection={conn} />);
    const cmd = screen.getByText(/install\.sh/).textContent;
    expect(cmd).toContain('curl -fsSL https://demo.trycloudflare.com/api/agent/install.sh | sudo bash -s --');
    expect(cmd).toContain('--server SRV-TEST01');
    expect(cmd).toContain('--key k3y-secret');
    expect(cmd).not.toContain(':8000');
  });

  it('сервер розробки Vite (:5173) — бекенд на :8000; вкладка Windows', async () => {
    setLocation('http://localhost:5173/dashboard');
    expect(defaultApiBase()).toBe('http://localhost:8000');
    render(<ConnectionInfo connection={conn} />);
    await userEvent.click(screen.getByRole('tab', { name: 'Windows (IIS)' }));
    const cmd = screen.getByText(/install\.ps1/).textContent;
    expect(cmd).toContain('http://localhost:8000/api/agent/install.ps1');
    expect(cmd).toContain('-Server SRV-TEST01');
  });
});
