import { Routes, Route, Navigate } from 'react-router-dom';
import Navbar from './components/Navbar.jsx';
import Footer from './components/Footer.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import Landing from './pages/Landing.jsx';
import Login from './pages/Login.jsx';
import Dashboard from './pages/Dashboard.jsx';
import DevOpsSettings from './pages/DevOpsSettings.jsx';
import ServerReport from './pages/ServerReport.jsx';
import Logs from './pages/Logs.jsx';
import Profile from './pages/Profile.jsx';

const guard = (el) => <ProtectedRoute>{el}</ProtectedRoute>;

export default function App() {
  return (
    <div className="app">
      <Navbar />
      <main className="main">
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/dashboard" element={guard(<Dashboard />)} />
          <Route path="/devops" element={guard(<DevOpsSettings />)} />
          <Route path="/profile" element={guard(<Profile />)} />
          <Route path="/report" element={guard(<ServerReport />)} />
          <Route path="/report/:serverId" element={guard(<ServerReport />)} />
          <Route path="/logs" element={guard(<Logs />)} />
          <Route path="/logs/:serverId" element={guard(<Logs />)} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <Footer />
    </div>
  );
}
