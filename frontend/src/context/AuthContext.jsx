import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { tokenStore } from "../services/api";
import { authService } from "../services/researchService";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(tokenStore.get()));

  useEffect(() => {
    if (!tokenStore.get()) return;
    authService
      .me()
      .then(setUser)
      .catch(() => tokenStore.clear())
      .finally(() => setLoading(false));
  }, []);

  const handleAuth = useCallback((data) => {
    tokenStore.set(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  /** Reload the signed-in user (e.g. after verifying the email address). */
  const refreshUser = useCallback(() => {
    if (!tokenStore.get()) return Promise.resolve(null);
    return authService.me().then(setUser).catch(() => null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      loading,
      setUser,
      refreshUser,
      login: (email, password) => authService.login({ email, password }).then(handleAuth),
      // Creates the account but does not sign in: the user logs in on the next page.
      register: (fullName, email, password) =>
        authService.register({ full_name: fullName, email, password }).then((data) => data.user),
      logout: () => {
        tokenStore.clear();
        setUser(null);
      },
    }),
    [user, loading, handleAuth, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
