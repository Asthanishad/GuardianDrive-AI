import React, { createContext, useContext, useState, useEffect } from 'react';
import { User, UserRole } from '../types';
import { authApi } from '../services/api';

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (token: string, user: User) => void;
  logout: () => void;
  refreshUser: () => Promise<void>;
  isOwner: boolean;
  isPrimaryOwner: boolean;
  isSecondaryOwner: boolean;
  isRestrictedDriver: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => {
    const saved = localStorage.getItem('guardiandrive_user');
    return saved ? JSON.parse(saved) : null;
  });
  const [token, setToken] = useState<string | null>(() => {
    return localStorage.getItem('guardiandrive_token');
  });
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const initAuth = async () => {
      if (token) {
        try {
          const freshUser = await authApi.getMe();
          setUser(freshUser);
          localStorage.setItem('guardiandrive_user', JSON.stringify(freshUser));
        } catch (err) {
          console.error('Session expired or invalid:', err);
          logout();
        }
      }
      setLoading(false);
    };
    initAuth();
  }, [token]);

  const login = (newToken: string, newUser: User) => {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem('guardiandrive_token', newToken);
    localStorage.setItem('guardiandrive_user', JSON.stringify(newUser));
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('guardiandrive_token');
    localStorage.removeItem('guardiandrive_user');
  };

  const refreshUser = async () => {
    if (!token) return;
    try {
      const freshUser = await authApi.getMe();
      setUser(freshUser);
      localStorage.setItem('guardiandrive_user', JSON.stringify(freshUser));
    } catch (e) {
      console.error('Error refreshing user profile:', e);
    }
  };

  const isPrimaryOwner = user?.role === 'PRIMARY_OWNER';
  const isSecondaryOwner = user?.role === 'SECONDARY_OWNER';
  const isRestrictedDriver = user?.role === 'RESTRICTED_DRIVER';
  const isOwner = isPrimaryOwner || isSecondaryOwner;

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        login,
        logout,
        refreshUser,
        isOwner,
        isPrimaryOwner,
        isSecondaryOwner,
        isRestrictedDriver,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
