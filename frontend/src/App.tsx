import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Layout } from './components/Layout';
import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { LiveMonitor } from './pages/LiveMonitor';
import { DriverMonitoring } from './pages/DriverMonitoring';
import { Approvals } from './pages/Approvals';
import { Drivers } from './pages/Drivers';
import { Trust } from './pages/Trust';
import { Alerts } from './pages/Alerts';
import { AuditLogs } from './pages/AuditLogs';
import { SystemAdmin } from './pages/SystemAdmin';
import { RahulProfile } from './pages/RahulProfile';

// Protected Route Guard
const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { token, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-slate-950 text-slate-300">
        <div className="flex flex-col items-center gap-3">
          <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-slate-400 font-mono">Authenticating GuardianDrive Node...</p>
        </div>
      </div>
    );
  }

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
};

// Owner Route Guard (Only Primary or Secondary Owner)
const OwnerRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isOwner, isRestrictedDriver, loading } = useAuth();

  if (loading) return null;

  if (isRestrictedDriver) {
    return <Navigate to="/my-profile" replace />;
  }

  if (!isOwner) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
};

// Primary Owner Exclusive Route Guard
const PrimaryOwnerRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isPrimaryOwner, isRestrictedDriver, loading } = useAuth();

  if (loading) return null;

  if (isRestrictedDriver) {
    return <Navigate to="/my-profile" replace />;
  }

  if (!isPrimaryOwner) {
    return <Navigate to="/" replace />;
  }

  return <>{children}</>;
};

// Home Redirect Component depending on Role
const HomeRedirect: React.FC = () => {
  const { isRestrictedDriver } = useAuth();
  if (isRestrictedDriver) {
    return <Navigate to="/my-profile" replace />;
  }
  return <Dashboard />;
};

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public Authentication Route */}
          <Route path="/login" element={<Login />} />

          {/* Authenticated Application Shell */}
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            {/* Dynamic Home based on role */}
            <Route index element={<HomeRedirect />} />

            {/* Owner Workflows */}
            <Route
              path="live"
              element={
                <OwnerRoute>
                  <LiveMonitor />
                </OwnerRoute>
              }
            />
            <Route
              path="safety"
              element={
                <OwnerRoute>
                  <DriverMonitoring />
                </OwnerRoute>
              }
            />
            <Route
              path="approvals"
              element={
                <OwnerRoute>
                  <Approvals />
                </OwnerRoute>
              }
            />
            <Route
              path="drivers"
              element={
                <OwnerRoute>
                  <Drivers />
                </OwnerRoute>
              }
            />
            <Route
              path="trust"
              element={
                <OwnerRoute>
                  <Trust />
                </OwnerRoute>
              }
            />
            <Route
              path="alerts"
              element={
                <OwnerRoute>
                  <Alerts />
                </OwnerRoute>
              }
            />
            <Route
              path="audit"
              element={
                <OwnerRoute>
                  <AuditLogs />
                </OwnerRoute>
              }
            />

            {/* Primary Owner Only */}
            <Route
              path="admin"
              element={
                <PrimaryOwnerRoute>
                  <SystemAdmin />
                </PrimaryOwnerRoute>
              }
            />

            {/* Restricted Driver Portal */}
            <Route path="my-profile" element={<RahulProfile />} />
          </Route>

          {/* Fallback route */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
