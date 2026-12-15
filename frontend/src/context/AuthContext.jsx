/**
 * frontend/src/context/AuthContext.jsx
 * Authentication, Session Hydration, TOTP MFA, and Global Role Context.
 */
import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { apiRequest, setOnUnauthorized } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [role, setRole] = useState(null);
  const [scopes, setScopes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  const handleUnauthorized = useCallback(() => {
    setUser(null);
    setRole(null);
    setScopes([]);
    setLoading(false);
    const curPath = typeof window !== "undefined" ? window.location.pathname : "";
    const isPublicPath =
      curPath.startsWith("/directory") ||
      curPath.startsWith("/verify") ||
      curPath === "/login" ||
      curPath === "/calendar";
    if (!isPublicPath) {
      navigate("/login?reason=session_expired");
    }
  }, [navigate]);

  useEffect(() => {
    setOnUnauthorized(handleUnauthorized);
  }, [handleUnauthorized]);

  // Session Hydration on initial app load
  const hydrateSession = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await apiRequest("/api/iam/auth/me", { skipAuthRedirect: true });
      if (data?.user) {
        setUser(data.user);
        setRole(data.role || data.user.role || null);
        setScopes(data.scopes || []);
      } else {
        setUser(null);
        setRole(null);
        setScopes([]);
      }
    } catch (err) {
      // 401 or network error on cold start is normal for unauthenticated guests
      setUser(null);
      setRole(null);
      setScopes([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    hydrateSession();
  }, [hydrateSession]);

  const login = async (identifier, password) => {
    setError(null);
    const result = await apiRequest("/api/iam/auth/login", {
      method: "POST",
      body: { identifier, password },
    });

    if (!result.mfa_required && result.user) {
      setUser(result.user);
      setRole(result.role || result.user.role || null);
      setScopes(result.scopes || []);
    }
    return result;
  };

  const verifyMfa = async (mfaChallengeToken, totpCode) => {
    setError(null);
    const result = await apiRequest("/api/iam/auth/mfa/verify", {
      method: "POST",
      body: {
        mfa_challenge_token: mfaChallengeToken,
        totp_code: totpCode,
      },
    });

    if (result.user) {
      setUser(result.user);
      setRole(result.role || result.user.role || null);
      setScopes(result.scopes || []);
    }
    return result;
  };

  const logout = async () => {
    try {
      await apiRequest("/api/iam/auth/logout", { method: "POST" });
    } catch (_) {
      // Clean up local state regardless of server response
    }
    setUser(null);
    setRole(null);
    setScopes([]);
    navigate("/login");
  };

  const setupMfa = async () => {
    return await apiRequest("/api/iam/auth/mfa/setup", { method: "POST" });
  };

  const confirmMfa = async (totpCode) => {
    const result = await apiRequest("/api/iam/auth/mfa/confirm", {
      method: "POST",
      body: { totp_code: totpCode },
    });
    // Refresh user object to reflect mfa_enabled: true
    await hydrateSession();
    return result;
  };

  const value = {
    user,
    role,
    scopes,
    loading,
    error,
    isAuthenticated: !!user,
    login,
    verifyMfa,
    logout,
    refreshUser: hydrateSession,
    setupMfa,
    confirmMfa,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
