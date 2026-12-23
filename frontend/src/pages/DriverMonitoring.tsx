import React, { useState, useEffect } from 'react';
import {
  Eye,
  AlertTriangle,
  Compass,
  Activity,
  CheckCircle2,
  Clock,
  ShieldAlert,
} from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import { cameraApi, alertsApi } from '../services/api';
import { CameraTelemetry, SecurityAlert } from '../types';

export const DriverMonitoring: React.FC = () => {
  const [telemetry, setTelemetry] = useState<CameraTelemetry | null>(null);
  const [safetyAlerts, setSafetyAlerts] = useState<SecurityAlert[]>([]);
  const [chartData, setChartData] = useState<Array<{ time: string; eyeOpenness: number; yaw: number }>>([]);

  useEffect(() => {
    let mounted = true;

    const pollSafety = async () => {
      try {
        const [camRes, altRes] = await Promise.allSettled([
          cameraApi.getStatus(),
          alertsApi.list(false),
        ]);

        if (!mounted) return;

        if (camRes.status === 'fulfilled') {
          const t = camRes.value.data;
          setTelemetry(t);

          const nowLabel = new Date().toLocaleTimeString([], { minute: '2-digit', second: '2-digit' });
          setChartData((prev) => [
            ...prev.slice(-19),
            {
              time: nowLabel,
              eyeOpenness: Math.round((t.eye_openness ?? 1.0) * 100),
              yaw: t.head_yaw ?? 0,
            },
          ]);
        }

        if (altRes.status === 'fulfilled') {
          const filtered = altRes.value.filter((a) =>
            a.alert_type.includes('DROWSINESS') || a.alert_type.includes('DISTRACTION')
          );
          setSafetyAlerts(filtered.slice(0, 8));
        }
      } catch (e) {
        console.error('Error fetching safety data:', e);
      }
    };

    pollSafety();
    const interval = setInterval(pollSafety, 2000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  return (
    <div className="space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Driver Monitoring & Attentiveness AI</h1>
          <p className="text-xs text-slate-400 mt-1">
            Facial landmark ocular analysis (EAR proxy) and head orientation tracking to prevent fatigue and distraction accidents.
          </p>
        </div>
      </div>

      {/* Top 3 Metric Gauges */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {/* Eye Openness */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400">Ocular State (EAR)</span>
            <Eye className="w-4 h-4 text-purple-400" />
          </div>
          <div className="flex items-baseline justify-between">
            <span className="text-3xl font-bold font-mono text-white">
              {Math.round((telemetry?.eye_openness ?? 1.0) * 100)}%
            </span>
            <span className={`text-xs font-semibold px-2 py-0.5 rounded ${
              (telemetry?.eye_openness ?? 1.0) < 0.25
                ? 'bg-red-500/20 text-red-400'
                : 'bg-emerald-500/20 text-emerald-400'
            }`}>
              {(telemetry?.eye_openness ?? 1.0) < 0.25 ? 'CLOSED' : 'OPEN'}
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
          <p className="text-[11px] text-slate-500">
            Consecutive closed: <span className="text-white font-mono">{telemetry?.drowsiness_detected ? 'TRIGGERED' : '0 frames'}</span>
          </p>
        </div>

        {/* Head Orientation */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400">Head Direction</span>
            <Compass className="w-4 h-4 text-blue-400" />
          </div>
          <div className="flex items-baseline justify-between">
            <span className="text-2xl font-bold font-mono text-white">
              {telemetry?.head_direction || 'FORWARD'}
            </span>
            <span className="text-xs font-mono text-blue-400">
              Yaw: {telemetry?.head_yaw ?? 0}°
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs pt-1 border-t border-slate-800 text-slate-400">
            <div>Pitch: <span className="text-white font-mono">{telemetry?.head_pitch ?? 0}°</span></div>
            <div>Attentive: <span className={telemetry?.distraction_detected ? 'text-amber-400' : 'text-emerald-400'}>
              {telemetry?.distraction_detected ? 'DISTRACTED' : 'FOCUSED'}
            </span></div>
          </div>
        </div>

        {/* Diagnostic Status */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-400">Active Driver Target</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="space-y-1">
            <span className="text-lg font-bold text-white block truncate">
              {telemetry?.active_driver || 'Seat Unoccupied'}
            </span>
            <p className="text-xs text-slate-400 font-mono">
              Status: <span className="text-emerald-400">{telemetry?.verification_status || 'SCANNING'}</span>
            </p>
          </div>
          <div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400 flex items-center justify-between">
            <span>Landmark Engine:</span>
            <span className="text-emerald-400 font-semibold">YuNet 5-Point Active</span>
          </div>
        </div>
      </div>

      {/* Chart: Real-time Eye Openness vs Head Yaw */}
      <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-3">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-400" />
            <span>Real-Time Driver Attention Waveform</span>
          </h2>
          <div className="flex items-center gap-4 text-xs">
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 bg-emerald-400 rounded-full" />
              <span className="text-slate-400">Eye Openness (%)</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 bg-blue-400 rounded-full" />
              <span className="text-slate-400">Head Yaw (Deg)</span>
            </div>
          </div>
        </div>

        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
              <YAxis stroke="#64748b" tick={{ fontSize: 10 }} domain={[-40, 110]} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  border: '1px solid #334155',
                  borderRadius: '8px',
                  fontSize: '12px',
                }}
              />
              <Line
                type="monotone"
                dataKey="eyeOpenness"
                stroke="#10b981"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="yaw"
                stroke="#38bdf8"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Historical Attentiveness Alerts */}
      <div className="bg-slate-900 border border-slate-800 p-5 rounded-2xl shadow-xl space-y-4">
        <h2 className="text-sm font-bold text-white flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-400" />
          <span>Fatigue & Distraction Safety Log</span>
        </h2>

        {safetyAlerts.length === 0 ? (
          <div className="py-10 text-center text-xs text-slate-500">
            No drowsiness or distraction warning events recorded on this trip.
          </div>
        ) : (
          <div className="space-y-2.5">
            {safetyAlerts.map((alt) => (
              <div
                key={alt.id}
                className="p-3 bg-slate-800/40 border border-slate-800 rounded-xl flex items-center justify-between text-xs"
              >
                <div className="flex items-center gap-3">
                  <div className={`p-2 rounded-lg ${alt.alert_type.includes('DROWSINESS') ? 'bg-red-500/20 text-red-400' : 'bg-amber-500/20 text-amber-400'}`}>
                    <ShieldAlert className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-white">{alt.title}</h3>
                    <p className="text-slate-400 text-[11px]">{alt.description}</p>
                  </div>
                </div>
                <span className="text-[11px] text-slate-500 font-mono">
                  {new Date(alt.timestamp).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
