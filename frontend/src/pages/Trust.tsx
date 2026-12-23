import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  CheckCircle2,
  XCircle,
  Clock,
  ShieldCheck,
  UserPlus,
  AlertCircle,
  Lock,
} from 'lucide-react';
import { trustApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { TrustRecommendation } from '../types';

export const Trust: React.FC = () => {
  const { isPrimaryOwner } = useAuth();
  const [recommendations, setRecommendations] = useState<TrustRecommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedRec, setSelectedRec] = useState<TrustRecommendation | null>(null);
  const [driverName, setDriverName] = useState('');
  const [notes, setNotes] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetchRecommendations = async () => {
    try {
      const data = await trustApi.list();
      setRecommendations(data);
    } catch (e) {
      console.error('Error fetching trust recommendations:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecommendations();
    const interval = setInterval(fetchRecommendations, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleOpenAccept = (rec: TrustRecommendation) => {
    setSelectedRec(rec);
    setDriverName(rec.driver_name_suggestion || 'Trusted Driver');
    setNotes('');
    setFeedback(null);
  };

  const handleAccept = async () => {
    if (!selectedRec || !driverName.trim()) return;
    setActionLoading(true);
    setFeedback(null);
    try {
      await trustApi.decide(selectedRec.id, 'accept', driverName.trim(), notes);
      setFeedback(`Successfully enrolled '${driverName}' as an authorized trusted driver!`);
      setSelectedRec(null);
      await fetchRecommendations();
    } catch (err: any) {
      setFeedback(err.response?.data?.detail || 'Failed to accept trust recommendation.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDismiss = async (rec: TrustRecommendation) => {
    if (!confirm('Dismiss this trust recommendation?')) return;
    try {
      await trustApi.decide(rec.id, 'dismiss');
      setFeedback('Recommendation dismissed.');
      await fetchRecommendations();
    } catch (err: any) {
      setFeedback(err.response?.data?.detail || 'Dismissal failed.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">AI Trust Recommendation Engine</h1>
          <p className="text-xs text-slate-400 mt-1">
            Detects identities with ≥3 consecutive owner approvals and suggests permanent trusted driver enrollment.
          </p>
        </div>
      </div>

      {feedback && (
        <div className="p-3 bg-blue-500/10 border border-blue-500/30 rounded-xl text-blue-300 text-xs flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="text-blue-400 hover:text-white font-bold ml-2">×</button>
        </div>
      )}

      {/* Recommendations Grid */}
      {loading ? (
        <div className="py-16 text-center text-xs text-slate-500">Loading trust recommendations...</div>
      ) : recommendations.length === 0 ? (
        <div className="py-20 text-center bg-slate-900/40 border border-slate-800 rounded-2xl">
          <Sparkles className="w-8 h-8 text-slate-600 mx-auto mb-3" />
          <p className="text-sm font-semibold text-slate-300">No Pending Trust Recommendations</p>
          <p className="text-xs text-slate-500 mt-1">
            When an unknown guest driver accumulates 3 consecutive approvals without rejection, a recommendation appears here.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {recommendations.map((rec) => (
            <div
              key={rec.id}
              className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl flex flex-col justify-between"
            >
              {/* Snapshot Header */}
              {rec.sample_snapshot_path && (
                <div className="relative aspect-video bg-black/60 border-b border-slate-800 flex items-center justify-center overflow-hidden">
                  <img
                    src={`/api/snapshots/${rec.sample_snapshot_path}`}
                    alt="Driver Evidence Snapshot"
                    className="w-full h-full object-cover"
                    onError={(e) => {
                      (e.target as HTMLImageElement).src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" fill="%231e293b"><rect width="320" height="200"/></svg>';
                    }}
                  />
                  <div className="absolute top-3 right-3">
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase ${
                      rec.status === 'PENDING'
                        ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                        : rec.status === 'ACCEPTED'
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                        : 'bg-slate-700/50 text-slate-400'
                    }`}>
                      {rec.status}
                    </span>
                  </div>
                </div>
              )}

              {/* Card Body */}
              <div className="p-4 space-y-3 flex-1 flex flex-col justify-between">
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <h3 className="font-bold text-white text-sm">{rec.driver_name_suggestion}</h3>
                    <span className="text-[10px] text-purple-400 bg-purple-500/10 px-2 py-0.5 rounded font-mono font-semibold">
                      {rec.approval_count} Consecutive Approvals
                    </span>
                  </div>

                  <p className="text-slate-300 leading-relaxed text-xs">{rec.explanation}</p>

                  <div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
                    <div className="flex items-center justify-between">
                      <span>Fingerprint:</span>
                      <span className="font-mono text-slate-300">{rec.unknown_driver_fingerprint}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span>Created:</span>
                      <span className="font-mono">{new Date(rec.created_at).toLocaleDateString()}</span>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                {rec.status === 'PENDING' && (
                  <div className="pt-3 border-t border-slate-800">
                    {isPrimaryOwner ? (
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleOpenAccept(rec)}
                          className="flex-1 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all shadow-md shadow-blue-600/20"
                        >
                          <UserPlus className="w-3.5 h-3.5" />
                          <span>Enroll Driver</span>
                        </button>
                        <button
                          onClick={() => handleDismiss(rec)}
                          className="py-1.5 px-3 bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-white rounded-lg text-xs transition-all"
                        >
                          Dismiss
                        </button>
                      </div>
                    ) : (
                      <div className="p-2 bg-slate-800/40 rounded-lg text-[11px] text-slate-400 flex items-center gap-2">
                        <Lock className="w-3.5 h-3.5 text-purple-400 shrink-0" />
                        <span>Primary Owner authorization required to enroll.</span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Confirmation Modal */}
      {selectedRec && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              <span>Enroll Recommended Driver</span>
            </h3>

            <p className="text-xs text-slate-400 leading-relaxed">
              Confirm enrollment of this driver into the vehicle's authorized biometric database. Future trips by this person will be verified automatically.
            </p>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Driver Legal Name *</label>
              <input
                type="text"
                required
                value={driverName}
                onChange={(e) => setDriverName(e.target.value)}
                placeholder="e.g. Marcus Vance"
                className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Notes / Terms</label>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g. Frequent guest driver authorized for city driving."
                rows={2}
                className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setSelectedRec(null)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium rounded-xl transition-all"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleAccept}
                disabled={actionLoading || !driverName.trim()}
                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold rounded-xl transition-all shadow-lg shadow-emerald-600/20"
              >
                {actionLoading ? 'Enrolling...' : 'Confirm Enrollment'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
