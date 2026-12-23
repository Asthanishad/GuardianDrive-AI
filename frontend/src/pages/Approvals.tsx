import React, { useState, useEffect } from 'react';
import {
  UserCheck,
  CheckCircle2,
  XCircle,
  Clock,
  MapPin,
  Camera,
  MessageSquare,
  AlertCircle,
  Filter,
} from 'lucide-react';
import { approvalsApi } from '../services/api';
import { ApprovalRequest, ApprovalStatus } from '../types';

export const Approvals: React.FC = () => {
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [filter, setFilter] = useState<string>('PENDING');
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [selectedReq, setSelectedReq] = useState<ApprovalRequest | null>(null);
  const [decisionNotes, setDecisionNotes] = useState('');
  const [decisionAction, setDecisionAction] = useState<'approve' | 'reject'>('approve');
  const [showModal, setShowModal] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetchApprovals = async () => {
    try {
      const data = await approvalsApi.list(filter === 'ALL' ? undefined : filter);
      setApprovals(data);
    } catch (e) {
      console.error('Error fetching approval requests:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchApprovals();
    const interval = setInterval(fetchApprovals, 4000);
    return () => clearInterval(interval);
  }, [filter]);

  const openDecisionModal = (req: ApprovalRequest, action: 'approve' | 'reject') => {
    setSelectedReq(req);
    setDecisionAction(action);
    setDecisionNotes('');
    setShowModal(true);
  };

  const handleConfirmDecision = async () => {
    if (!selectedReq) return;
    setActionLoading(selectedReq.id);
    setFeedback(null);
    try {
      await approvalsApi.decide(selectedReq.id, decisionAction, decisionNotes);
      setFeedback(`Access successfully ${decisionAction === 'approve' ? 'approved' : 'rejected'}.`);
      setShowModal(false);
      await fetchApprovals();
    } catch (e: any) {
      setFeedback(e.response?.data?.detail || 'Decision submission failed.');
    } finally {
      setActionLoading(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Driver Access Approvals</h1>
          <p className="text-xs text-slate-400 mt-1">
            Two-owner authorization state machine for unknown driver detections and physical evidence review.
          </p>
        </div>

        {/* Filter Tabs */}
        <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 p-1 rounded-xl">
          {(['PENDING', 'APPROVED', 'REJECTED', 'ALL'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => {
                setFilter(tab);
                setLoading(true);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                filter === tab
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              {tab.charAt(0) + tab.slice(1).toLowerCase()}
            </button>
          ))}
        </div>
      </div>

      {feedback && (
        <div className="p-3 bg-blue-500/10 border border-blue-500/30 rounded-xl text-blue-300 text-xs flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="text-blue-400 hover:text-white font-bold ml-2">×</button>
        </div>
      )}

      {/* Approvals Grid */}
      {loading ? (
        <div className="py-16 text-center text-xs text-slate-500">Loading access approval queue...</div>
      ) : approvals.length === 0 ? (
        <div className="py-20 text-center bg-slate-900/40 border border-slate-800/80 rounded-2xl">
          <UserCheck className="w-8 h-8 text-slate-600 mx-auto mb-3" />
          <p className="text-sm font-semibold text-slate-300">No {filter.toLowerCase()} requests found</p>
          <p className="text-xs text-slate-500 mt-1">Unknown driver events will automatically appear here for review.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {approvals.map((req) => (
            <div
              key={req.id}
              className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl flex flex-col justify-between"
            >
              {/* Image Preview */}
              <div className="relative aspect-video bg-black/60 border-b border-slate-800 flex items-center justify-center overflow-hidden">
                <img
                  src={`/api/snapshots/${req.snapshot_path}`}
                  alt="Unknown Driver Evidence Snapshot"
                  className="w-full h-full object-cover"
                  onError={(e) => {
                    (e.target as HTMLImageElement).src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" fill="%231e293b"><rect width="320" height="200"/><text x="50%" y="50%" fill="%2364748b" text-anchor="middle" font-size="14">Evidence Snapshot</text></svg>';
                  }}
                />
                <div className="absolute top-3 right-3">
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-full backdrop-blur-md uppercase ${
                      req.status === 'PENDING'
                        ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                        : req.status === 'APPROVED'
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                        : 'bg-red-500/20 text-red-300 border border-red-500/40'
                    }`}
                  >
                    {req.status}
                  </span>
                </div>
              </div>

              {/* Card Body */}
              <div className="p-4 space-y-3 flex-1 flex flex-col justify-between">
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5" />
                      <span>Detected:</span>
                    </span>
                    <span className="text-white font-mono">
                      {new Date(req.created_at).toLocaleString([], {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit',
                      })}
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-slate-400">
                    <span className="flex items-center gap-1.5">
                      <Camera className="w-3.5 h-3.5" />
                      <span>Face Match Confidence:</span>
                    </span>
                    <span className="text-blue-400 font-mono font-semibold">
                      {(req.face_confidence * 100).toFixed(1)}%
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-slate-400">
                    <span className="flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5" />
                      <span>GPS Status:</span>
                    </span>
                    <span className="text-amber-400 font-medium">
                      {req.location_status}
                    </span>
                  </div>

                  {req.reviewed_by_username && (
                    <div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400">
                      Decided by <span className="text-white font-semibold">{req.reviewed_by_username}</span> on{' '}
                      {new Date(req.reviewed_at || '').toLocaleTimeString()}
                      {req.notes && <p className="italic text-slate-500 mt-0.5">"{req.notes}"</p>}
                    </div>
                  )}
                </div>

                {/* Actions for Pending Requests */}
                {req.status === 'PENDING' && (
                  <div className="pt-3 border-t border-slate-800 flex items-center gap-2">
                    <button
                      onClick={() => openDecisionModal(req, 'approve')}
                      disabled={actionLoading === req.id}
                      className="flex-1 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all shadow-md shadow-emerald-600/20"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Approve</span>
                    </button>
                    <button
                      onClick={() => openDecisionModal(req, 'reject')}
                      disabled={actionLoading === req.id}
                      className="flex-1 py-1.5 bg-red-600 hover:bg-red-500 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all shadow-md shadow-red-600/20"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Decision Notes Modal */}
      {showModal && selectedReq && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              {decisionAction === 'approve' ? (
                <>
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  <span>Authorize Driver Access</span>
                </>
              ) : (
                <>
                  <XCircle className="w-5 h-5 text-red-400" />
                  <span>Deny Vehicle Access</span>
                </>
              )}
            </h3>

            <p className="text-xs text-slate-400 leading-relaxed">
              {decisionAction === 'approve'
                ? 'Approving allows the detected individual temporary operational access to the vehicle.'
                : 'Rejecting denies vehicle access and logs a critical security alert.'}
            </p>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Decision Notes (Optional)
              </label>
              <textarea
                value={decisionNotes}
                onChange={(e) => setDecisionNotes(e.target.value)}
                placeholder="e.g. Authorized guest trip for valet / friend..."
                rows={3}
                className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium rounded-xl transition-all"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDecision}
                disabled={actionLoading !== null}
                className={`px-4 py-2 text-white text-xs font-semibold rounded-xl transition-all shadow-lg ${
                  decisionAction === 'approve'
                    ? 'bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/20'
                    : 'bg-red-600 hover:bg-red-500 shadow-red-600/20'
                }`}
              >
                {actionLoading ? 'Recording Decision...' : 'Confirm Decision'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
