import React, { useState, useEffect } from 'react';
import {
  Video,
  Play,
  Square,
  RotateCw,
  Sliders,
  ShieldAlert,
  Eye,
  CheckCircle2,
  AlertTriangle,
  Compass,
} from 'lucide-react';
import { cameraApi, approvalsApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { CameraTelemetry } from '../types';

export const LiveMonitor: React.FC = () => {
  const { token } = useAuth();
  const [telemetry, setTelemetry] = useState<CameraTelemetry | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [loadingAction, setLoadingAction] = useState(false);
  const [streamNonce, setStreamNonce] = useState<number>(Date.now());
  const [simulationTriggered, setSimulationTriggered] = useState(false);

  useEffect(() => {
    let mounted = true;
    const pollTelemetry = async () => {
      try {
        const res = await cameraApi.getStatus();
        if (mounted) {
          setTelemetry(res.data);
        }
      } catch (e) {
        console.error('Error fetching live camera telemetry:', e);
      }
    };

    pollTelemetry();
    const interval = setInterval(pollTelemetry, 1500);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  const handleControl = async (action: 'start' | 'stop' | 'restart' | 'reset_background') => {
    setLoadingAction(true);
    setActionMsg(null);
    try {
      const res = await cameraApi.control(action);
      setActionMsg(res.message);
      setStreamNonce(Date.now());
      const updated = await cameraApi.getStatus();
      setTelemetry(updated.data);
    } catch (e: any) {
      setActionMsg(e.response?.data?.detail || 'Control action failed.');
    } finally {
      setLoadingAction(false);
    }
  };

  const handleTriggerSimulation = async () => {
    setSimulationTriggered(true);
    setActionMsg(null);
    try {
      const approval = await approvalsApi.triggerUnknown();
      setActionMsg(`Simulated unknown driver detected! Approval request created (ID: ${approval.id.slice(0, 8)}).`);
    } catch (e: any) {
      setActionMsg(e.response?.data?.detail || 'Failed to trigger unknown simulation.');
    } finally {
      setSimulationTriggered(false);
    }
  };

  const streamUrl = `/api/stream/video_feed?token=${encodeURIComponent(token || '')}&_n=${streamNonce}`;

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Live Camera & Telemetry Studio</h1>
          <p className="text-xs text-slate-400 mt-1">
            Real-time DirectShow video pipeline with YuNet face detection & behavioral attentiveness HUD.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleTriggerSimulation}
            disabled={simulationTriggered}
            className="flex items-center gap-2 px-3 py-1.5 bg-amber-600 hover:bg-amber-500 text-white rounded-lg text-xs font-medium transition-all shadow-lg shadow-amber-600/20 disabled:opacity-50"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>{simulationTriggered ? 'Simulating...' : 'Trigger Unknown Driver Test'}</span>
          </button>
        </div>
      </div>

      {actionMsg && (
        <div className="p-3 bg-blue-500/10 border border-blue-500/30 rounded-xl text-blue-300 text-xs flex items-center justify-between">
          <span>{actionMsg}</span>
          <button onClick={() => setActionMsg(null)} className="text-blue-400 hover:text-white font-bold ml-2">×</button>
        </div>
      )}

      {/* Main Grid: Stream & Control Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Live Stream Viewport (2 Cols) */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-2xl flex flex-col">
          {/* Stream Header Bar */}
          <div className="h-12 bg-slate-900/90 border-b border-slate-800 px-4 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-ping" />
              <span className="text-xs font-semibold text-white tracking-wide uppercase">
                Direct Video Feed
              </span>
              <span className="text-[11px] text-slate-400 font-mono">
                ({telemetry?.source_type || 'STREAM'})
              </span>
            </div>
            <div className="flex items-center gap-3 text-xs font-mono">
              <span className="text-slate-400">
                FPS: <span className="text-emerald-400 font-bold">{telemetry?.fps || 0}</span>
              </span>
              <span className="text-slate-400">
                Frames: <span className="text-white">{telemetry?.frame_count || 0}</span>
              </span>
            </div>
          </div>

          {/* MJPEG Viewport */}
          <div className="relative aspect-video bg-black flex items-center justify-center overflow-hidden">
            <img
              src={streamUrl}
              alt="Live Video Stream"
              className="w-full h-full object-contain"
              onError={() => {
                console.warn('MJPEG stream connection error.');
              }}
            />

            {/* In-feed Active Driver Badge Overlay */}
            <div className="absolute bottom-4 left-4 flex items-center gap-2 bg-slate-950/80 backdrop-blur-md px-3 py-1.5 rounded-lg border border-slate-700/80 text-xs shadow-lg">
              <span className="text-slate-400">Driver:</span>
              <span className="font-semibold text-white">
                {telemetry?.active_driver || 'Seat Unoccupied'}
              </span>
              <span
                className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                  telemetry?.verification_status === 'AUTHORIZED'
                    ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                    : telemetry?.verification_status === 'UNKNOWN'
                    ? 'bg-red-500/20 text-red-400 border border-red-500/30'
                    : 'bg-slate-700/50 text-slate-300'
                }`}
              >
                {telemetry?.verification_status || 'SCANNING'}
              </span>
            </div>
          </div>

          {/* Stream Footer Control Buttons */}
          <div className="p-4 bg-slate-900/90 border-t border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                onClick={() => handleControl('start')}
                disabled={loadingAction || telemetry?.state === 'STREAMING'}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white rounded-lg text-xs font-medium transition-all"
              >
                <Play className="w-3.5 h-3.5" />
                <span>Start</span>
              </button>
              <button
                onClick={() => handleControl('stop')}
                disabled={loadingAction || telemetry?.state === 'STOPPED'}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-red-600 hover:bg-red-500 disabled:opacity-40 text-white rounded-lg text-xs font-medium transition-all"
              >
                <Square className="w-3.5 h-3.5" />
                <span>Stop</span>
              </button>
              <button
                onClick={() => handleControl('restart')}
                disabled={loadingAction}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-700 hover:bg-slate-600 text-white rounded-lg text-xs font-medium transition-all"
              >
                <RotateCw className="w-3.5 h-3.5" />
                <span>Restart</span>
              </button>
              <button
                onClick={() => handleControl('reset_background')}
                disabled={loadingAction}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 rounded-lg text-xs font-medium transition-all"
                title="Recalibrates motion detection baseline"
              >
                <Sliders className="w-3.5 h-3.5" />
                <span>Calibrate Background</span>
              </button>
            </div>

            <div className="text-[11px] text-slate-400">
              Motion Sensitivity: Area &gt; 1500 px²
            </div>
          </div>
        </div>

        {/* Right Column: Driver Monitoring & Safety Diagnostics */}
        <div className="space-y-6">
          {/* Driver Attentiveness AI Panel */}
          <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2 text-purple-400">
                <Eye className="w-4 h-4" />
                <h2 className="text-sm font-bold text-white">Attentiveness AI Status</h2>
              </div>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                telemetry?.drowsiness_detected
                  ? 'bg-red-500/20 text-red-400 border border-red-500/30'
                  : telemetry?.distraction_detected
                  ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
              }`}>
                {telemetry?.drowsiness_detected ? 'DROWSY' : telemetry?.distraction_detected ? 'DISTRACTED' : 'FOCUSED'}
              </span>
            </div>

            {/* Ocular Gauge */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="text-slate-400">Eye Openness Ratio</span>
                <span className="font-mono font-bold text-white">
                  {Math.round((telemetry?.eye_openness ?? 1.0) * 100)}%
                </span>
              </div>
              <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 rounded-full ${
                    (telemetry?.eye_openness ?? 1.0) < 0.25 ? 'bg-red-500' : 'bg-emerald-500'
                  }`}
                  style={{ width: `${Math.min(100, Math.max(0, (telemetry?.eye_openness ?? 1.0) * 100))}%` }}
                />
              </div>
              <p className="text-[10px] text-slate-500 mt-1">
                Threshold: &lt;25% for &gt;15 frames triggers drowsiness alert
              </p>
            </div>

            {/* Head Orientation */}
            <div className="p-3 bg-slate-800/40 rounded-xl border border-slate-800 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400 flex items-center gap-1.5">
                  <Compass className="w-3.5 h-3.5 text-blue-400" />
                  <span>Head Direction:</span>
                </span>
                <span className="font-semibold text-white font-mono">
                  {telemetry?.head_direction || 'FORWARD'}
                </span>
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Estimated Yaw:</span>
                <span className="font-mono text-blue-400">{telemetry?.head_yaw ?? 0}°</span>
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Estimated Pitch:</span>
                <span className="font-mono text-purple-400">{telemetry?.head_pitch ?? 0}°</span>
              </div>
            </div>

            {/* Real-time Diagnostics List */}
            <div className="pt-2 border-t border-slate-800 space-y-2 text-xs">
              <div className="flex items-center justify-between text-slate-400">
                <span>Motion Detection:</span>
                <span className={telemetry?.motion_detected ? 'text-amber-400 font-bold' : 'text-slate-400'}>
                  {telemetry?.motion_detected ? `${telemetry.motion_percentage.toFixed(1)}% area` : 'None'}
                </span>
              </div>
              <div className="flex items-center justify-between text-slate-400">
                <span>Biometric Match:</span>
                <span className="text-white font-medium">
                  {telemetry?.verification_status || 'NONE'}
                </span>
              </div>
              <div className="flex items-center justify-between text-slate-400">
                <span>Safety Model Status:</span>
                <span className="text-emerald-400 flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3" />
                  <span>YuNet + SFace Operational</span>
                </span>
              </div>
            </div>
          </div>

          {/* Quick Notice Card */}
          <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl text-xs text-slate-400 space-y-2">
            <div className="flex items-center gap-2 text-amber-400 font-semibold">
              <AlertTriangle className="w-4 h-4" />
              <span>Simulated Testing Note</span>
            </div>
            <p className="text-[11px] leading-relaxed">
              If your physical laptop webcam is disabled or blocked by Windows privacy settings, GuardianDrive AI automatically falls back to the synthetic cabin simulation so all recognition, motion, and approval features remain 100% testable.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
