import React, { useState, useEffect } from 'react';
import { Outlet, Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Shield,
  Video,
  UserCheck,
  Bell,
  Sparkles,
  FileText,
  Settings,
  LogOut,
  Activity,
  AlertTriangle,
  Eye,
  User,
  LayoutDashboard,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { alertsApi, cameraApi } from '../services/api';

export const Layout: React.FC = () => {
  const { user, logout, isOwner, isPrimaryOwner, isRestrictedDriver } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [unreadAlerts, setUnreadAlerts] = useState<number>(0);
  const [cameraState, setCameraState] = useState<string>('STREAMING');

  useEffect(() => {
    let mounted = true;
    const fetchStatus = async () => {
      if (!isOwner) return;
      try {
        const [alertSummary, camStatus] = await Promise.allSettled([
          alertsApi.getSummary(),
          cameraApi.getStatus(),
        ]);

        if (mounted) {
          if (alertSummary.status === 'fulfilled') {
            setUnreadAlerts(alertSummary.value.unread_count);
          }
          if (camStatus.status === 'fulfilled') {
            setCameraState(camStatus.value.data.state);
          }
        }
      } catch (err) {
        console.error('Error in status poller:', err);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 6000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, [isOwner]);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const navItemClass = (path: string) => {
    const active = location.pathname === path;
    return `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
      active
        ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30'
        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
    }`;
  };

  return (
    <div className="flex h-screen bg-slate-950 text-slate-100 overflow-hidden font-sans">
      {/* Sidebar */}
      <aside className="w-64 border-r border-slate-800/80 bg-slate-900/70 backdrop-blur-md flex flex-col shrink-0">
        {/* Brand */}
        <div className="h-16 flex items-center px-5 border-b border-slate-800/80 gap-3">
          <div className="p-2 bg-blue-600/20 border border-blue-500/40 rounded-xl text-blue-400">
            <Shield className="w-5 h-5" />
          </div>
          <div>
            <h1 className="font-bold text-base tracking-wide text-white flex items-center gap-1.5">
              GuardianDrive <span className="text-xs px-1.5 py-0.5 bg-blue-500/20 text-blue-400 rounded border border-blue-500/30 font-semibold">AI</span>
            </h1>
            <p className="text-[11px] text-slate-400">Driver Security System</p>
          </div>
        </div>

        {/* Navigation */}
        <div className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {/* Owner Views */}
          {isOwner && (
            <>
              <div className="px-3 pb-2 text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
                Vehicle Control
              </div>
              <Link to="/" className={navItemClass('/')}>
                <LayoutDashboard className="w-4 h-4" />
                <span>Dashboard</span>
              </Link>
              <Link to="/live" className={navItemClass('/live')}>
                <Video className="w-4 h-4" />
                <span>Live Studio</span>
              </Link>
              <Link to="/safety" className={navItemClass('/safety')}>
                <Eye className="w-4 h-4" />
                <span>Driver Safety AI</span>
              </Link>

              <div className="pt-4 px-3 pb-2 text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
                Identity & Access
              </div>
              <Link to="/approvals" className={navItemClass('/approvals')}>
                <UserCheck className="w-4 h-4" />
                <span>Access Approvals</span>
              </Link>
              <Link to="/drivers" className={navItemClass('/drivers')}>
                <Activity className="w-4 h-4" />
                <span>Enrolled Drivers</span>
              </Link>
              <Link to="/trust" className={navItemClass('/trust')}>
                <Sparkles className="w-4 h-4" />
                <span>Trust Engine</span>
              </Link>
              <Link to="/alerts" className={navItemClass('/alerts')}>
                <Bell className="w-4 h-4" />
                <span className="flex-1">Security Alerts</span>
                {unreadAlerts > 0 && (
                  <span className="px-1.5 py-0.5 text-[10px] font-bold bg-red-500 text-white rounded-full">
                    {unreadAlerts}
                  </span>
                )}
              </Link>

              <div className="pt-4 px-3 pb-2 text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
                Auditing & Core
              </div>
              <Link to="/audit" className={navItemClass('/audit')}>
                <FileText className="w-4 h-4" />
                <span>Audit Logs</span>
              </Link>

              {/* Primary Owner Exclusive Administration */}
              {isPrimaryOwner && (
                <Link to="/admin" className={navItemClass('/admin')}>
                  <Settings className="w-4 h-4" />
                  <span>Root Admin</span>
                </Link>
              )}
            </>
          )}

          {/* Restricted Driver Portal */}
          {isRestrictedDriver && (
            <>
              <div className="px-3 pb-2 text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
                Driver Portal
              </div>
              <Link to="/my-profile" className={navItemClass('/my-profile')}>
                <User className="w-4 h-4" />
                <span>My Profile & Trips</span>
              </Link>
            </>
          )}
        </div>

        {/* User Card */}
        <div className="p-3 border-t border-slate-800/80 bg-slate-900/40">
          <div className="flex items-center justify-between p-2 rounded-lg bg-slate-800/50">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="w-8 h-8 rounded-lg bg-blue-600/30 border border-blue-500/40 flex items-center justify-center text-blue-300 font-bold text-xs shrink-0">
                {user?.full_name?.charAt(0) || 'U'}
              </div>
              <div className="overflow-hidden">
                <p className="text-xs font-medium text-white truncate">{user?.full_name}</p>
                <span className={`text-[10px] px-1.5 py-0.5 rounded font-semibold inline-block ${
                  user?.role === 'PRIMARY_OWNER'
                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/30'
                    : user?.role === 'SECONDARY_OWNER'
                    ? 'bg-blue-500/20 text-blue-300 border border-blue-500/30'
                    : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                }`}>
                  {user?.role?.replace('_', ' ')}
                </span>
              </div>
            </div>
            <button
              onClick={handleLogout}
              title="Logout"
              className="p-1.5 text-slate-400 hover:text-red-400 hover:bg-red-500/10 rounded-md transition-all"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top Header */}
        <header className="h-16 border-b border-slate-800/80 bg-slate-900/40 backdrop-blur-md px-6 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <span className="text-xs text-slate-400 font-medium">Vehicle Edge Node:</span>
            <span className="flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-slate-800/80 border border-slate-700 text-slate-300 font-mono">
              <span className={`w-2 h-2 rounded-full animate-pulse ${
                cameraState === 'STREAMING' ? 'bg-emerald-400' : cameraState === 'FALLBACK' ? 'bg-amber-400' : 'bg-red-400'
              }`} />
              CAM: {cameraState}
            </span>
          </div>

          <div className="flex items-center gap-3">
            {unreadAlerts > 0 && isOwner && (
              <button
                onClick={() => navigate('/alerts')}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1 bg-red-500/20 border border-red-500/40 text-red-300 rounded-full hover:bg-red-500/30 transition-all"
              >
                <AlertTriangle className="w-3.5 h-3.5" />
                <span>{unreadAlerts} Security Alert{unreadAlerts > 1 ? 's' : ''}</span>
              </button>
            )}

            <div className="text-xs text-slate-400 bg-slate-800/40 border border-slate-800 px-3 py-1 rounded-md">
              GPS: <span className="text-amber-400 font-semibold">Location unavailable</span>
            </div>
          </div>
        </header>

        {/* Viewport Content */}
        <main className="flex-1 overflow-y-auto p-6 bg-slate-950">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
