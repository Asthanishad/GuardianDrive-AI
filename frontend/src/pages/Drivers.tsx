import React, { useState, useEffect } from 'react';
import {
  UserCheck,
  Plus,
  Trash2,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  FileCheck,
  ShieldCheck,
  Calendar,
  Layers,
  Key,
} from 'lucide-react';
import { driversApi } from '../services/api';
import { Driver } from '../types';

export const Drivers: React.FC = () => {
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [loading, setLoading] = useState(true);
  const [showEnrollModal, setShowEnrollModal] = useState(false);
  const [showReenrollModal, setShowReenrollModal] = useState<Driver | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Form states
  const [name, setName] = useState('');
  const [licenseNumber, setLicenseNumber] = useState('');
  const [notes, setNotes] = useState('');
  const [consentGiven, setConsentGiven] = useState(true);
  const [useCamera, setUseCamera] = useState(true);

  const fetchDrivers = async () => {
    try {
      const data = await driversApi.list();
      setDrivers(data);
    } catch (e) {
      console.error('Error fetching driver list:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDrivers();
  }, []);

  const handleEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!consentGiven) {
      setFeedback('Biometric consent is mandatory to enroll a driver.');
      return;
    }

    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await driversApi.enroll({
        name,
        license_number: licenseNumber || undefined,
        notes: notes || undefined,
        consent_given: consentGiven,
        capture_from_camera: useCamera,
      });

      setFeedback(`Driver '${res.driver.name}' successfully enrolled with verified face samples!`);
      setShowEnrollModal(false);
      setName('');
      setLicenseNumber('');
      setNotes('');
      await fetchDrivers();
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setFeedback(typeof detail === 'string' ? detail : detail?.message || 'Enrollment failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleReenroll = async (driver: Driver) => {
    setSubmitting(true);
    setFeedback(null);
    try {
      await driversApi.reenroll(driver.id, {
        consent_given: true,
        capture_from_camera: true,
      });
      setFeedback(`Biometric template for '${driver.name}' updated successfully.`);
      setShowReenrollModal(null);
      await fetchDrivers();
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setFeedback(typeof detail === 'string' ? detail : detail?.message || 'Re-enrollment failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (driver: Driver) => {
    if (!confirm(`Are you sure you want to permanently delete '${driver.name}' and all associated biometric embeddings?`)) {
      return;
    }
    try {
      await driversApi.delete(driver.id);
      setFeedback(`Driver '${driver.name}' and biometric templates permanently removed.`);
      await fetchDrivers();
    } catch (err: any) {
      setFeedback(err.response?.data?.detail || 'Deletion failed.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Authorized Driver Management</h1>
          <p className="text-xs text-slate-400 mt-1">
            Enrolled drivers with verified consent and 128-dimensional biometric facial embeddings.
          </p>
        </div>
        <div>
          <button
            onClick={() => {
              setFeedback(null);
              setShowEnrollModal(true);
            }}
            className="flex items-center gap-2 px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-semibold transition-all shadow-lg shadow-blue-600/20"
          >
            <Plus className="w-4 h-4" />
            <span>Enroll New Driver</span>
          </button>
        </div>
      </div>

      {feedback && (
        <div className="p-3 bg-blue-500/10 border border-blue-500/30 rounded-xl text-blue-300 text-xs flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="text-blue-400 hover:text-white font-bold ml-2">×</button>
        </div>
      )}

      {/* Drivers List */}
      {loading ? (
        <div className="py-16 text-center text-xs text-slate-500">Loading enrolled drivers...</div>
      ) : drivers.length === 0 ? (
        <div className="py-20 text-center bg-slate-900/40 border border-slate-800 rounded-2xl">
          <ShieldCheck className="w-8 h-8 text-slate-600 mx-auto mb-3" />
          <p className="text-sm font-semibold text-slate-300">No Authorized Drivers Enrolled</p>
          <p className="text-xs text-slate-500 mt-1">Click "Enroll New Driver" to capture and register a driver template.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {drivers.map((d) => (
            <div
              key={d.id}
              className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-emerald-500/20 border border-emerald-500/40 flex items-center justify-center text-emerald-400 font-bold text-sm">
                      {d.name.charAt(0)}
                    </div>
                    <div>
                      <h3 className="text-sm font-bold text-white">{d.name}</h3>
                      <p className="text-[11px] text-slate-400 font-mono">
                        {d.license_number || 'License on file'}
                      </p>
                    </div>
                  </div>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                    AUTHORIZED
                  </span>
                </div>

                {d.notes && <p className="text-xs text-slate-400 mt-3 italic line-clamp-2">"{d.notes}"</p>}

                <div className="mt-4 pt-3 border-t border-slate-800 space-y-2 text-xs text-slate-400">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Layers className="w-3.5 h-3.5" />
                      <span>Biometric Samples:</span>
                    </span>
                    <span className="text-white font-mono font-semibold">{d.sample_count} samples</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5" />
                      <span>Enrolled:</span>
                    </span>
                    <span className="text-slate-300 font-mono">
                      {new Date(d.enrolled_at).toLocaleDateString()}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <FileCheck className="w-3.5 h-3.5 text-emerald-400" />
                      <span>Biometric Consent:</span>
                    </span>
                    <span className="text-emerald-400 font-semibold">Verified</span>
                  </div>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="pt-3 border-t border-slate-800 flex items-center gap-2">
                <button
                  onClick={() => setShowReenrollModal(d)}
                  className="flex-1 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5 transition-all"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Re-enroll</span>
                </button>
                <button
                  onClick={() => handleDelete(d)}
                  className="p-1.5 text-slate-400 hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-all"
                  title="Delete Driver"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Enrollment Modal */}
      {showEnrollModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-blue-400" />
                <span>Driver Biometric Enrollment</span>
              </h2>
              <button onClick={() => setShowEnrollModal(false)} className="text-slate-400 hover:text-white font-bold">×</button>
            </div>

            <form onSubmit={handleEnroll} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Driver Full Name *</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Alex Mercer"
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Driver License / ID Number</label>
                <input
                  type="text"
                  value={licenseNumber}
                  onChange={(e) => setLicenseNumber(e.target.value)}
                  placeholder="e.g. DL-2026-99214"
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Notes / Authorization Terms</label>
                <textarea
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g. Commute and weekend family trips..."
                  rows={2}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>

              {/* Sample Capture Selection */}
              <div className="p-3 bg-slate-800/40 border border-slate-800 rounded-xl space-y-2">
                <label className="text-xs font-semibold text-slate-300 block">Biometric Capture Mode</label>
                <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="radio"
                    checked={useCamera}
                    onChange={() => setUseCamera(true)}
                    className="text-blue-600 focus:ring-0"
                  />
                  <span>Capture 3 high-quality samples automatically from active camera feed</span>
                </label>
              </div>

              {/* Mandatory Biometric Consent */}
              <div className="p-3 bg-blue-500/10 border border-blue-500/20 rounded-xl">
                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentGiven}
                    onChange={(e) => setConsentGiven(e.target.checked)}
                    className="mt-0.5 rounded text-blue-600 focus:ring-0"
                  />
                  <span className="text-[11px] text-slate-300 leading-tight">
                    <strong>Explicit Biometric Consent:</strong> I confirm that the driver has consented to facial template extraction for vehicle security and access authentication. Raw frames will not be permanently stored.
                  </span>
                </label>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowEnrollModal(false)}
                  className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium rounded-xl transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !consentGiven || !name}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold rounded-xl transition-all shadow-lg shadow-blue-600/20"
                >
                  {submitting ? 'Acquiring Samples...' : 'Complete Enrollment'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Re-enroll Confirm Modal */}
      {showReenrollModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <RotateCcw className="w-5 h-5 text-blue-400" />
              <span>Update Biometric Template</span>
            </h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Capture 3 new face samples from the live stream to replace the biometric prototype for{' '}
              <strong className="text-white">{showReenrollModal.name}</strong>.
            </p>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowReenrollModal(null)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium rounded-xl transition-all"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => handleReenroll(showReenrollModal)}
                disabled={submitting}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold rounded-xl transition-all shadow-lg shadow-blue-600/20"
              >
                {submitting ? 'Updating...' : 'Capture & Update'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
