import axios from 'axios';
import {
  User,
  Driver,
  ApprovalRequest,
  SecurityAlert,
  TrustRecommendation,
  AuditLog,
  CameraTelemetry,
  SystemSummary,
} from '../types';

export const API_BASE = '';

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Attach Authorization Bearer token to requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('guardiandrive_token');
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auto-redirect to login on 401
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('guardiandrive_token');
      localStorage.removeItem('guardiandrive_user');
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  login: async (username: string, password: string) => {
    const res = await api.post('/api/auth/login', { username, password });
    return res.data;
  },
  getMe: async (): Promise<User> => {
    const res = await api.get('/api/auth/me');
    return res.data;
  },
  changePassword: async (currentPassword: string, newPassword: string) => {
    const res = await api.post('/api/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    });
    return res.data;
  },
};

export const cameraApi = {
  getStatus: async (): Promise<{ status: string; data: CameraTelemetry }> => {
    const res = await api.get('/api/camera/status');
    return res.data;
  },
  control: async (action: 'start' | 'stop' | 'restart' | 'reset_background') => {
    const res = await api.post('/api/camera/control', { action });
    return res.data;
  },
};

export const driversApi = {
  list: async (): Promise<Driver[]> => {
    const res = await api.get('/api/drivers');
    return res.data;
  },
  get: async (id: string): Promise<Driver> => {
    const res = await api.get(`/api/drivers/${id}`);
    return res.data;
  },
  enroll: async (payload: {
    name: string;
    license_number?: string;
    notes?: string;
    consent_given: boolean;
    capture_from_camera?: boolean;
    samples?: string[];
  }) => {
    const res = await api.post('/api/drivers/enroll', payload);
    return res.data;
  },
  reenroll: async (
    id: string,
    payload: {
      consent_given: boolean;
      capture_from_camera?: boolean;
      samples?: string[];
    }
  ) => {
    const res = await api.post(`/api/drivers/${id}/re-enroll`, payload);
    return res.data;
  },
  delete: async (id: string) => {
    const res = await api.delete(`/api/drivers/${id}`);
    return res.data;
  },
};

export const approvalsApi = {
  list: async (status?: string): Promise<ApprovalRequest[]> => {
    const res = await api.get('/api/approvals', {
      params: status ? { status_filter: status } : {},
    });
    return res.data;
  },
  getSummary: async (): Promise<{
    pending_count: number;
    approved_count: number;
    rejected_count: number;
  }> => {
    const res = await api.get('/api/approvals/summary');
    return res.data;
  },
  decide: async (id: string, action: 'approve' | 'reject', notes?: string) => {
    const res = await api.post(`/api/approvals/${id}/decision`, {
      action,
      notes,
    });
    return res.data;
  },
  triggerUnknown: async (): Promise<ApprovalRequest> => {
    const res = await api.post('/api/approvals/trigger-unknown');
    return res.data;
  },
};

export const alertsApi = {
  list: async (unreadOnly = false): Promise<SecurityAlert[]> => {
    const res = await api.get('/api/alerts', {
      params: { unread_only: unreadOnly },
    });
    return res.data;
  },
  getSummary: async (): Promise<{
    total_count: number;
    unread_count: number;
    critical_count: number;
  }> => {
    const res = await api.get('/api/alerts/summary');
    return res.data;
  },
  markRead: async (id: string) => {
    const res = await api.post(`/api/alerts/${id}/read`);
    return res.data;
  },
  markAllRead: async () => {
    const res = await api.post('/api/alerts/mark-all-read');
    return res.data;
  },
};

export const trustApi = {
  list: async (): Promise<TrustRecommendation[]> => {
    const res = await api.get('/api/trust');
    return res.data;
  },
  decide: async (
    id: string,
    action: 'accept' | 'dismiss',
    driverName?: string,
    notes?: string
  ) => {
    const res = await api.post(`/api/trust/${id}/decision`, {
      action,
      driver_name: driverName,
      notes,
    });
    return res.data;
  },
};

export const auditApi = {
  list: async (limit = 100): Promise<AuditLog[]> => {
    const res = await api.get('/api/audit-logs', { params: { limit } });
    return res.data;
  },
};

export const systemApi = {
  getSummary: async (): Promise<SystemSummary> => {
    const res = await api.get('/api/system/summary');
    return res.data;
  },
  transferOwnership: async (targetUserId: string, primaryOwnerPassword: string) => {
    const res = await api.post('/api/system/transfer-ownership', {
      target_user_id: targetUserId,
      primary_owner_password: primaryOwnerPassword,
    });
    return res.data;
  },
  reset: async (primaryOwnerPassword: string, confirmPhrase: string) => {
    const res = await api.post('/api/system/reset', {
      primary_owner_password: primaryOwnerPassword,
      confirm_phrase: confirmPhrase,
    });
    return res.data;
  },
  cleanupEvidence: async (retentionDays = 14, dryRun = false) => {
    const res = await api.post('/api/system/cleanup-evidence', null, {
      params: { retention_days: retentionDays, dry_run: dryRun },
    });
    return res.data;
  },
};
