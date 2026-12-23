import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  Video,
  UserCheck,
  Bell,
  Sparkles,
  Activity,
  AlertTriangle,
  ArrowRight,
  ShieldCheck,
  Eye,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import {
  systemApi,
  approvalsApi,
  alertsApi,
  cameraApi,
} from '../services/api';
import {
  SystemSummary,
  ApprovalRequest,
  SecurityAlert,
  CameraTelemetry,
} from '../types';

export const Dashboard: React.FC = () => {
  const [summary, setSummary] = useState<SystemSummary | null>(null);
  const [telemetry, setTelemetry] = useState<CameraTelemetry | null>(null);
  const [recentApprovals, setRecentApprovals] = useState<ApprovalRequest[]>([]);
  const [recentAlerts, setRecentAlerts] = useState<SecurityAlert[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const loadDashboard = async () => {
      try {
        const [sumRes, camRes, appRes, altRes] = await Promise.allSettled([
          systemApi.getSummary(),
          cameraApi.getStatus(),
          approvalsApi.list('PENDING'),
          alertsApi.list(false),
        ]);

        if (!active) return;

        if (sumRes.status === 'fulfilled') setSummary(sumRes.value);
        if (camRes.status === 'fulfilled') setTelemetry(camRes.value.data);
        if (appRes.status === 'fulfilled') setRecentApprovals(appRes.value.slice(0, 3));
        if (altRes.status === 'fulfilled') setRecentAlerts(altRes.value.slice(0, 4));
      } catch (e) {
        console.error('Error loading dashboard:', e);
      } finally {
        if (active) setLoading(false);
      }
    };

    loadDashboard();
    const interval = setInterval(loadDashboard, 5000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  return (
    <div className="space-y-6">
      {/* Title & Edge Status Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Vehicle Security Operations Center</h1>
          <p className="text-xs text-slate-400 mt-1">
            Real-time biometric access control, attentiveness monitoring & threat mitigation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/live"
            className="flex items-center gap-2 px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium transition-all shadow-lg shadow-blue-600/20"
          >
            <Video className="w-3.5 h-3.5" />
            <span>Open Live Studio</span>
          </Link>
        </div>
      </div>

      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Camera Feed Card */}
        <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Camera Pipeline</span>
            <span className="p-2 bg-blue-500/10 text-blue-400 rounded-lg">
              <Video className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-lg font-bold text-white">
              {telemetry?.state || 'ONLINE'}
            </span>
            <span className="text-xs text-slate-400 font-mono">
              ({telemetry?.source_type || 'WEBCAM'})
            </span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1">
            FPS: <span className="text-emerald-400 font-medium">{telemetry?.fps || 20}</span> | Motion:{' '}
            <span className={telemetry?.motion_detected ? 'text-amber-400 font-medium' : 'text-slate-400'}>
              {telemetry?.motion_detected ? 'DETECTED' : 'Clear'}
            </span>
          </p>
        </div>

        {/* Enrolled Drivers */}
        <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Enrolled Drivers</span>
            <span className="p-2 bg-emerald-500/10 text-emerald-400 rounded-lg">
              <ShieldCheck className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white">
              {summary?.total_drivers ?? 0}
            </span>
            <span className="text-xs text-slate-400">Authorized profiles</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1">Biometric templates stored</p>
        </div>

        {/* Pending Approvals */}
        <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Pending Approvals</span>
            <span className="p-2 bg-amber-500/10 text-amber-400 rounded-lg">
              <UserCheck className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-amber-400">
              {summary?.pending_approvals ?? 0}
            </span>
            <span className="text-xs text-slate-400">Awaiting owner sign-off</span>
          </div>
          <Link to="/approvals" className="text-[11px] text-amber-400/80 hover:text-amber-300 mt-1 inline-flex items-center gap-1">
            <span>Review requests</span>
            <ArrowRight className="w-3 h-3" />
          </Link>
        </div>

        {/* Security Alerts */}
        <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Security Alerts</span>
            <span className="p-2 bg-red-500/10 text-red-400 rounded-lg">
              <Bell className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-red-400">
              {summary?.unread_alerts ?? 0}
            </span>
            <span className="text-xs text-slate-400">Unread notifications</span>
          </div>
          <Link to="/alerts" className="text-[11px] text-red-400/80 hover:text-red-300 mt-1 inline-flex items-center gap-1">
            <span>View alert center</span>
            <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
      </div>

      {/* Driver Attentiveness & Safety Overview Banner */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="p-3 bg-purple-500/10 border border-purple-500/30 text-purple-400 rounded-xl">
            <Eye className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">Driver Monitoring AI (Fatigue & Distraction)</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Live status:{' '}
              <span className={`font-semibold ${
                telemetry?.drowsiness_detected ? 'text-red-400' : telemetry?.distraction_detected ? 'text-amber-400' : 'text-emerald-400'
              }`}>
                {telemetry?.monitoring_status || 'Attentive (Eyes Open, Facing Road)'}
              </span>
            </p>
          </div>
        </div>
        <div className="flex items-center gap-4 text-xs font-mono">
          <div className="px-3 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg">
            Head Yaw: <span className="text-blue-400">{telemetry?.head_yaw ?? 0}°</span>
          </div>
          <div className="px-3 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg">
            Direction: <span className="text-emerald-400">{telemetry?.head_direction || 'FORWARD'}</span>
          </div>
          <Link
            to="/safety"
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 rounded-lg transition-all"
          >
            Safety Details →
          </Link>
        </div>
      </div>

      {/* Main 2-Column Split: Pending Approvals & Recent Security Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pending Approvals */}
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-amber-400" />
              <h2 className="text-sm font-semibold text-white">Pending Unknown Driver Requests</h2>
            </div>
            <Link to="/approvals" className="text-xs text-blue-400 hover:underline">
              View All ({summary?.pending_approvals ?? 0})
            </Link>
          </div>

          {recentApprovals.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              <CheckCircle2 className="w-6 h-6 text-slate-600 mx-auto mb-2" />
              <span>No pending driver authorization requests.</span>
            </div>
          ) : (
            <div className="space-y-3">
              {recentApprovals.map((req) => (
                <div
                  key={req.id}
                  className="p-3.5 bg-slate-800/40 border border-slate-800 rounded-xl flex items-center justify-between gap-3"
                >
                  <div className="flex items-center gap-3">
                    <img
                      src={`/api/snapshots/${req.snapshot_path}`}
                      alt="Unknown Driver Evidence"
                      className="w-12 h-12 object-cover rounded-lg border border-slate-700 bg-slate-800"
                      onError={(e) => {
                        (e.target as HTMLImageElement).src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" fill="%23475569"><rect width="48" height="48"/></svg>';
                      }}
                    />
                    <div>
                      <p className="text-xs font-semibold text-white">Unknown Driver Detected</p>
                      <p className="text-[11px] text-slate-400">
                        {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })} • Match Conf: {(req.face_confidence * 100).toFixed(0)}%
                      </p>
                      <span className="text-[10px] text-amber-400 bg-amber-500/10 px-1.5 py-0.5 rounded border border-amber-500/20">
                        {req.location_status}
                      </span>
                    </div>
                  </div>
                  <Link
                    to="/approvals"
                    className="px-3 py-1.5 bg-amber-600/20 border border-amber-500/30 hover:bg-amber-600/30 text-amber-300 text-xs font-medium rounded-lg transition-all"
                  >
                    Review
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Security Alerts Feed */}
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Bell className="w-4 h-4 text-red-400" />
              <h2 className="text-sm font-semibold text-white">Live Security Incident Feed</h2>
            </div>
            <Link to="/alerts" className="text-xs text-blue-400 hover:underline">
              Alert Center →
            </Link>
          </div>

          {recentAlerts.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              <ShieldCheck className="w-6 h-6 text-slate-600 mx-auto mb-2" />
              <span>No recent security incidents logged.</span>
            </div>
          ) : (
            <div className="space-y-2.5">
              {recentAlerts.map((alt) => (
                <div
                  key={alt.id}
                  className={`p-3 rounded-lg border text-xs transition-all ${
                    !alt.is_read
                      ? 'bg-slate-800/60 border-slate-700/80'
                      : 'bg-slate-900/30 border-slate-800/40 text-slate-400'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-semibold text-white">{alt.title}</span>
                    <span
                      className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                        alt.severity === 'CRITICAL' || alt.severity === 'HIGH'
                          ? 'bg-red-500/20 text-red-400 border border-red-500/30'
                          : alt.severity === 'MEDIUM'
                          ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                          : 'bg-blue-500/20 text-blue-400 border border-blue-500/30'
                      }`}
                    >
                      {alt.severity}
                    </span>
                  </div>
                  <p className="text-slate-300 line-clamp-1">{alt.description}</p>
                  <span className="text-[10px] text-slate-500 mt-1 block">
                    {new Date(alt.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
