import React, { useState, useEffect } from 'react';
import {
  User,
  ShieldCheck,
  Lock,
  KeyRound,
  FileCheck,
  Calendar,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { driversApi, authApi } from '../services/api';
import { Driver } from '../types';

export const RahulProfile: React.FC = () => {
  const { user } = useAuth();
  const [driverProfile, setDriverProfile] = useState<Driver | null>(null);
  const [loading, setLoading] = useState(true);

  // Password change state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [pwdMsg, setPwdMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [pwdLoading, setPwdLoading] = useState(false);

  useEffect(() => {
    const fetchProfile = async () => {
      if (user?.driver_id) {
        try {
          const d = await driversApi.get(user.driver_id);
          setDriverProfile(d);
        } catch (e) {
          console.error('Error fetching driver profile:', e);
        }
      }
      setLoading(false);
    };
    fetchProfile();
  }, [user]);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdLoading(true);
    setPwdMsg(null);
    try {
      await authApi.changePassword(currentPassword, newPassword);
      setPwdMsg({ type: 'success', text: 'Password changed successfully.' });
      setCurrentPassword('');
      setNewPassword('');
    } catch (err: any) {
      setPwdMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to change password.' });
    } finally {
      setPwdLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Driver Authorization Portal</h1>
          <p className="text-xs text-slate-400 mt-1">
            Personal driver authorization profile and credentials.
          </p>
        </div>
        <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
          AUTHORIZED DRIVER
        </span>
      </div>

      {/* Driver Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-emerald-500/20 border border-emerald-500/40 flex items-center justify-center text-emerald-400 font-bold text-xl">
            {user?.full_name?.charAt(0) || 'R'}
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">{user?.full_name}</h2>
            <p className="text-xs text-slate-400">@{user?.username} • {user?.email}</p>
            <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded font-mono mt-1 inline-block">
              Role: RESTRICTED_DRIVER
            </span>
          </div>
        </div>

        {driverProfile && (
          <div className="pt-4 border-t border-slate-800 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="p-3 bg-slate-800/40 rounded-xl border border-slate-800">
              <span className="text-slate-400 block mb-1">License Number:</span>
              <span className="text-white font-mono font-bold text-sm">
                {driverProfile.license_number || 'On File'}
              </span>
            </div>
            <div className="p-3 bg-slate-800/40 rounded-xl border border-slate-800">
              <span className="text-slate-400 block mb-1">Biometric Consent:</span>
              <span className="text-emerald-400 font-semibold flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4" />
                <span>Verified & On Record</span>
              </span>
            </div>
          </div>
        )}

        {driverProfile?.notes && (
          <div className="p-3.5 bg-slate-800/30 border border-slate-800 rounded-xl text-xs text-slate-300">
            <span className="text-slate-500 font-medium block mb-0.5">Authorization Notes:</span>
            <span>"{driverProfile.notes}"</span>
          </div>
        )}
      </div>

      {/* Security Isolation Notice */}
      <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-start gap-3.5 text-xs text-slate-400">
        <Lock className="w-5 h-5 text-blue-400 shrink-0 mt-0.5" />
        <div>
          <h3 className="font-semibold text-slate-200">Role-Based Access Isolation Notice</h3>
          <p className="text-[11px] leading-relaxed mt-0.5">
            As a Restricted Driver, you have verified access to operate the vehicle. In compliance with vehicle security policies, owner administrative tools, security incident feeds, other drivers' biometric records, and camera controls are restricted from your account and enforced at the server level (HTTP 403 Forbidden).
          </p>
        </div>
      </div>

      {/* Change Password Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <h3 className="text-sm font-bold text-white flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-blue-400" />
          <span>Update Account Password</span>
        </h3>

        {pwdMsg && (
          <div
            className={`p-3 rounded-xl border text-xs ${
              pwdMsg.type === 'success'
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                : 'bg-red-500/10 border-red-500/30 text-red-300'
            }`}
          >
            {pwdMsg.text}
          </div>
        )}

        <form onSubmit={handleChangePassword} className="space-y-3 max-w-md">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">New Password (Min. 8 characters)</label>
            <input
              type="password"
              required
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Min 8 chars, uppercase, digit, special symbol"
              className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <button
            type="submit"
            disabled={pwdLoading || !currentPassword || !newPassword}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white rounded-xl text-xs font-semibold transition-all shadow-md shadow-blue-600/20"
          >
            {pwdLoading ? 'Updating...' : 'Update Password'}
          </button>
        </form>
      </div>
    </div>
  );
};
