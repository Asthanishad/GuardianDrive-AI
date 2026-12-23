import React, { useState, useEffect } from 'react';
import {
  Bell,
  CheckCheck,
  AlertTriangle,
  ShieldAlert,
  Info,
  Clock,
  Check,
} from 'lucide-react';
import { alertsApi } from '../services/api';
import { SecurityAlert, AlertSeverity } from '../types';

export const Alerts: React.FC = () => {
  const [alerts, setAlerts] = useState<SecurityAlert[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  const fetchAlerts = async () => {
    try {
      const data = await alertsApi.list(unreadOnly);
      setAlerts(data);
    } catch (e) {
      console.error('Error fetching alerts:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAlerts();
    const interval = setInterval(fetchAlerts, 4000);
    return () => clearInterval(interval);
  }, [unreadOnly]);

  const handleMarkRead = async (id: string) => {
    try {
      await alertsApi.markRead(id);
      await fetchAlerts();
    } catch (e) {
      console.error('Error marking alert read:', e);
    }
  };

  const handleMarkAllRead = async () => {
    setActionLoading(true);
    try {
      await alertsApi.markAllRead();
      await fetchAlerts();
    } catch (e) {
      console.error('Error marking all alerts read:', e);
    } finally {
      setActionLoading(false);
    }
  };

  const severityBadge = (sev: AlertSeverity) => {
    switch (sev) {
      case 'CRITICAL':
        return 'bg-red-500/20 text-red-400 border-red-500/40';
      case 'HIGH':
        return 'bg-orange-500/20 text-orange-400 border-orange-500/40';
      case 'MEDIUM':
        return 'bg-amber-500/20 text-amber-400 border-amber-500/40';
      case 'LOW':
        return 'bg-blue-500/20 text-blue-400 border-blue-500/40';
      default:
        return 'bg-slate-700/40 text-slate-300 border-slate-700';
    }
  };

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Security Incident & Alert Center</h1>
          <p className="text-xs text-slate-400 mt-1">
            Owner-only persistent threat monitoring, drowsiness warnings, and access violations.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => setUnreadOnly(e.target.checked)}
              className="rounded text-blue-600 focus:ring-0"
            />
            <span>Unread Only</span>
          </label>

          <button
            onClick={handleMarkAllRead}
            disabled={actionLoading || alerts.every((a) => a.is_read)}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg text-xs font-medium transition-all disabled:opacity-40"
          >
            <CheckCheck className="w-3.5 h-3.5 text-blue-400" />
            <span>Mark All as Read</span>
          </button>
        </div>
      </div>

      {/* Alerts List */}
      {loading ? (
        <div className="py-16 text-center text-xs text-slate-500">Loading security alerts...</div>
      ) : alerts.length === 0 ? (
        <div className="py-20 text-center bg-slate-900/40 border border-slate-800 rounded-2xl">
          <Bell className="w-8 h-8 text-slate-600 mx-auto mb-3" />
          <p className="text-sm font-semibold text-slate-300">No Security Alerts</p>
          <p className="text-xs text-slate-500 mt-1">All monitoring thresholds and driver access statuses are nominal.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {alerts.map((alt) => (
            <div
              key={alt.id}
              className={`p-4 rounded-xl border transition-all flex items-start justify-between gap-4 ${
                !alt.is_read
                  ? 'bg-slate-900/90 border-slate-700/80 shadow-lg'
                  : 'bg-slate-900/40 border-slate-800/40 text-slate-400'
              }`}
            >
              <div className="flex items-start gap-3.5">
                <div className={`p-2.5 rounded-xl border mt-0.5 shrink-0 ${severityBadge(alt.severity)}`}>
                  {alt.severity === 'CRITICAL' || alt.severity === 'HIGH' ? (
                    <AlertTriangle className="w-4 h-4" />
                  ) : alt.severity === 'MEDIUM' ? (
                    <ShieldAlert className="w-4 h-4" />
                  ) : (
                    <Info className="w-4 h-4" />
                  )}
                </div>

                <div className="space-y-1">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h3 className="text-xs font-bold text-white">{alt.title}</h3>
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded border uppercase ${severityBadge(alt.severity)}`}>
                      {alt.severity}
                    </span>
                    <span className="text-[10px] text-slate-400 bg-slate-800 px-2 py-0.5 rounded font-mono">
                      {alt.alert_type}
                    </span>
                  </div>

                  <p className="text-xs text-slate-300 leading-relaxed">{alt.description}</p>

                  <div className="flex items-center gap-4 text-[11px] text-slate-400 pt-1">
                    <span className="flex items-center gap-1 font-mono">
                      <Clock className="w-3 h-3 text-slate-400" />
                      {new Date(alt.timestamp).toLocaleString()}
                    </span>
                    {alt.approval_id && (
                      <span className="text-blue-400">Ref: Approval #{alt.approval_id.slice(0, 8)}</span>
                    )}
                  </div>
                </div>
              </div>

              {!alt.is_read && (
                <button
                  onClick={() => handleMarkRead(alt.id)}
                  title="Mark as Read"
                  className="p-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white rounded-lg transition-all shrink-0"
                >
                  <Check className="w-4 h-4" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
