import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { fetchCurrentUser, loginUser, registerUser } from "../api/auth";
import { setAuthToken, setUnauthorizedHandler } from "../api/client";
import type {
  LoginRequest,
  RegisterRequest,
  TokenResponse,
  UserResponse,
} from "../types/api";

interface AuthContextValue {
  user: UserResponse | null;
  accessToken: string | null;
  expiresIn: number | null;
  isAuthenticated: boolean;
  sessionNotice: string | null;
  clearSessionNotice: () => void;
  signIn: (payload: LoginRequest) => Promise<UserResponse>;
  signUp: (payload: RegisterRequest) => Promise<UserResponse>;
  refreshUser: () => Promise<UserResponse>;
  signOut: (notice?: string) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Stores the short-lived JWT access token strictly in React memory (never localStorage).
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserResponse | null>(null);
  const [expiresIn, setExpiresIn] = useState<number | null>(null);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  const applyTokenResponse = useCallback((resp: TokenResponse): UserResponse => {
    setAuthToken(resp.access_token);
    setAccessToken(resp.access_token);
    setExpiresIn(resp.expires_in);
    setUser(resp.user);
    setSessionNotice(null);
    return resp.user;
  }, []);

  const signOut = useCallback((notice?: string) => {
    setAuthToken(null);
    setAccessToken(null);
    setExpiresIn(null);
    setUser(null);
    setSessionNotice(notice ?? null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      signOut("Your session expired or became invalid. Please sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  const signIn = useCallback(
    async (payload: LoginRequest): Promise<UserResponse> => {
      const resp = await loginUser(payload);
      return applyTokenResponse(resp);
    },
    [applyTokenResponse]
  );

  const signUp = useCallback(
    async (payload: RegisterRequest): Promise<UserResponse> => {
      const resp = await registerUser(payload);
      return applyTokenResponse(resp);
    },
    [applyTokenResponse]
  );

  const refreshUser = useCallback(async (): Promise<UserResponse> => {
    const fresh = await fetchCurrentUser();
    setUser(fresh);
    return fresh;
  }, []);

  const clearSessionNotice = useCallback(() => setSessionNotice(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      expiresIn,
      isAuthenticated: Boolean(accessToken && user),
      sessionNotice,
      clearSessionNotice,
      signIn,
      signUp,
      refreshUser,
      signOut,
    }),
    [
      user,
      accessToken,
      expiresIn,
      sessionNotice,
      clearSessionNotice,
      signIn,
      signUp,
      refreshUser,
      signOut,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
