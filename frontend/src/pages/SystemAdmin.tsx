import React, { useState, useEffect } from 'react';
import {
  Settings,
  ShieldAlert,
  ArrowRightLeft,
  Trash2,
  Lock,
  AlertTriangle,
  CheckCircle2,
  Database,
  Calendar,
} from 'lucide-react';
import { systemApi, api } from '../services/api';
import { User } from '../types';

export const SystemAdmin: React.FC = () => {
  const [users, setUsers] = useState<User[]>([]);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; msg: string } | null>(null);
  const [loadingUsers, setLoadingUsers] = useState(true);

  // Transfer Ownership state
  const [targetUserId, setTargetUserId] = useState('');
  const [transferPassword, setTransferPassword] = useState('');
  const [transferring, setTransferring] = useState(false);

  // System Reset state
  const [resetPassword, setResetPassword] = useState('');
  const [confirmPhrase, setConfirmPhrase] = useState('');
  const [resetting, setResetting] = useState(false);

  // Retention cleanup state
  const [retentionDays, setRetentionDays] = useState(14);
  const [cleaning, setCleaning] = useState(false);

  useEffect(() => {
    const fetchUsers = async () => {
      try {
        const res = await api.get('/api/users');
        setUsers(res.data);
      } catch (e) {
        console.error('Error fetching users for admin view:', e);
      } finally {
        setLoadingUsers(false);
      }
    };
    fetchUsers();
  }, []);

  const secondaryOwners = users.filter((u) => u.role === 'SECONDARY_OWNER' && u.is_active);

  const handleTransferOwnership = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetUserId || !transferPassword) return;
    setTransferring(true);
    setFeedback(null);
    try {
      const res = await systemApi.transferOwnership(targetUserId, transferPassword);
      setFeedback({ type: 'success', msg: res.message });
      setTransferPassword('');
      setTimeout(() => {
        window.location.reload();
      }, 2000);
    } catch (err: any) {
      setFeedback({ type: 'error', msg: err.response?.data?.detail || 'Ownership transfer failed.' });
    } finally {
      setTransferring(false);
    }
  };

  const handleResetSystem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (confirmPhrase !== 'RESET GUARDIANDRIVE') {
      setFeedback({ type: 'error', msg: 'Confirmation phrase must exactly match "RESET GUARDIANDRIVE".' });
      return;
    }

    setResetting(true);
    setFeedback(null);
    try {
      const res = await systemApi.reset(resetPassword, confirmPhrase);
      setFeedback({ type: 'success', msg: res.message });
      setResetPassword('');
      setConfirmPhrase('');
      setTimeout(() => {
        window.location.reload();
      }, 2500);
    } catch (err: any) {
      setFeedback({ type: 'error', msg: err.response?.data?.detail || 'System reset failed.' });
    } finally {
      setResetting(false);
    }
  };

  const handleCleanupEvidence = async (dryRun: boolean) => {
    setCleaning(true);
    setFeedback(null);
    try {
      const res = await systemApi.cleanupEvidence(retentionDays, dryRun);
      setFeedback({
        type: 'success',
        msg: `Retention scan complete (${dryRun ? 'DRY RUN' : 'EXECUTED'}): ${res.deleted_files_count} files removed, ${res.purged_records_count} records updated.`,
      });
    } catch (err: any) {
      setFeedback({ type: 'error', msg: err.response?.data?.detail || 'Evidence cleanup failed.' });
    } finally {
      setCleaning(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight flex items-center gap-2">
            <Settings className="w-5 h-5 text-purple-400" />
            <span>Primary Owner Administration</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Root administrative controls, cryptographic credential delegation, and operational factory reset.
          </p>
        </div>
      </div>

      {feedback && (
        <div
          className={`p-3.5 rounded-xl border text-xs flex items-center justify-between ${
            feedback.type === 'success'
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
              : 'bg-red-500/10 border-red-500/30 text-red-300'
          }`}
        >
          <span>{feedback.msg}</span>
          <button onClick={() => setFeedback(null)} className="font-bold ml-2">×</button>
        </div>
      )}

      {/* Section 1: Transfer Primary Ownership */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex items-center gap-3 pb-3 border-b border-slate-800">
          <div className="p-2 bg-blue-500/10 text-blue-400 rounded-lg">
            <ArrowRightLeft className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">Transfer Primary Ownership</h2>
            <p className="text-xs text-slate-400">
              Delegate supreme root authority to an active Secondary Owner. Requires password re-authentication.
            </p>
          </div>
        </div>

        <form onSubmit={handleTransferOwnership} className="space-y-4 max-w-lg">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Select Secondary Owner Target
            </label>
            <select
              value={targetUserId}
              onChange={(e) => setTargetUserId(e.target.value)}
              required
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-blue-500"
            >
              <option value="">-- Choose active Secondary Owner --</option>
              {secondaryOwners.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} (@{u.username} - {u.email})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Primary Owner Password (Re-authentication)
            </label>
            <input
              type="password"
              required
              value={transferPassword}
              onChange={(e) => setTransferPassword(e.target.value)}
              placeholder="Confirm your active password"
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <button
            type="submit"
            disabled={transferring || !targetUserId || !transferPassword}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white rounded-xl text-xs font-semibold transition-all shadow-lg shadow-blue-600/20"
          >
            {transferring ? 'Executing Delegation...' : 'Transfer Primary Ownership'}
          </button>
        </form>
      </div>

      {/* Section 2: Evidence Retention Management */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex items-center gap-3 pb-3 border-b border-slate-800">
          <div className="p-2 bg-emerald-500/10 text-emerald-400 rounded-lg">
            <Calendar className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">Evidence Retention Policy & Storage Purge</h2>
            <p className="text-xs text-slate-400">
              Enforce evidence lifecycle policy. Deletes old snapshots from disk beyond threshold days. Never removes pending evidence.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-slate-400">Retention Window:</span>
            <input
              type="number"
              min={1}
              max={365}
              value={retentionDays}
              onChange={(e) => setRetentionDays(parseInt(e.target.value) || 14)}
              className="w-20 px-2.5 py-1.5 bg-slate-800 border border-slate-700 rounded-lg text-white font-mono"
            />
            <span className="text-slate-400">days</span>
          </div>

          <button
            type="button"
            onClick={() => handleCleanupEvidence(true)}
            disabled={cleaning}
            className="px-3.5 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg text-xs font-medium transition-all"
          >
            Preview Dry Run
          </button>
          <button
            type="button"
            onClick={() => handleCleanupEvidence(false)}
            disabled={cleaning}
            className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold transition-all shadow-md shadow-emerald-600/20"
          >
            {cleaning ? 'Purging...' : 'Purge Expired Snapshots'}
          </button>
        </div>
      </div>

      {/* Section 3: Factory Reset System */}
      <div className="bg-slate-900 border border-red-500/30 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex items-center gap-3 pb-3 border-b border-slate-800">
          <div className="p-2 bg-red-500/10 text-red-400 rounded-lg">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">Factory Reset Operational State</h2>
            <p className="text-xs text-red-400/80">
              DANGER ZONE: Clears all approvals, security alerts, trust recommendations, drivers, and non-owner accounts. Preserves Primary Owner credentials.
            </p>
          </div>
        </div>

        <form onSubmit={handleResetSystem} className="space-y-4 max-w-lg">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Type <strong className="text-red-400 font-mono">RESET GUARDIANDRIVE</strong> to confirm:
            </label>
            <input
              type="text"
              required
              value={confirmPhrase}
              onChange={(e) => setConfirmPhrase(e.target.value)}
              placeholder="RESET GUARDIANDRIVE"
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-red-500 font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Primary Owner Password
            </label>
            <input
              type="password"
              required
              value={resetPassword}
              onChange={(e) => setResetPassword(e.target.value)}
              placeholder="Confirm your active password"
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-red-500"
            />
          </div>

          <button
            type="submit"
            disabled={resetting || confirmPhrase !== 'RESET GUARDIANDRIVE' || !resetPassword}
            className="px-4 py-2 bg-red-600 hover:bg-red-500 disabled:opacity-30 text-white rounded-xl text-xs font-semibold transition-all shadow-lg shadow-red-600/20"
          >
            {resetting ? 'Resetting System...' : 'Execute Operational Factory Reset'}
          </button>
        </form>
      </div>
    </div>
  );
};
