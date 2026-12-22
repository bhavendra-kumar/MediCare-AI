"use client";

import React, { createContext, useContext, useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { setStoredLanguage } from "@/lib/clinical";
import { signOutFirebase } from "@/lib/firebase";

export interface User {
  id: string;
  name: string;
  email: string;
  language?: string;
  avatar?: string;
  bio?: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string, user: User) => void;
  logout: () => void;
  updateUser: (updates: Partial<User>) => void;
  isAuthenticated: boolean;
  isLoading: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function isTokenExpired(jwtToken: string): boolean {
  try {
    const parts = jwtToken.split(".");
    if (parts.length !== 3) return true;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const payload = JSON.parse(atob(padded)) as { exp?: number };
    if (typeof payload.exp === "number") {
      return Date.now() >= payload.exp * 1000;
    }
    return false;
  } catch {
    return true;
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const isLoggingOutRef = React.useRef(false);
  const router = useRouter();

  const logout = React.useCallback(() => {
    if (isLoggingOutRef.current) return;
    isLoggingOutRef.current = true;
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    void signOutFirebase();
    setToken(null);
    setUser(null);
    router.push("/login");
    setTimeout(() => {
      isLoggingOutRef.current = false;
    }, 300);
  }, [router]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const storedToken = localStorage.getItem("token");
      const storedUser = localStorage.getItem("user");

      if (storedToken && storedUser && !isTokenExpired(storedToken)) {
        try {
          setToken(storedToken);
          setUser(JSON.parse(storedUser));
        } catch {
          localStorage.removeItem("token");
          localStorage.removeItem("user");
        }
      } else if (storedToken || storedUser) {
        localStorage.removeItem("token");
        localStorage.removeItem("user");
      }
      setIsLoading(false);
    });

    const handleUnauthorized = () => {
      logout();
    };

    window.addEventListener("auth-unauthorized", handleUnauthorized);
    return () => {
      active = false;
      window.removeEventListener("auth-unauthorized", handleUnauthorized);
    };
  }, [logout]);

  const login = (newToken: string, newUser: User) => {
    localStorage.setItem("token", newToken);
    localStorage.setItem("user", JSON.stringify(newUser));
    if (newUser.language) {
      setStoredLanguage(newUser.language, newUser.email);
    }
    setToken(newToken);
    setUser(newUser);
  };

  const updateUser = (updates: Partial<User>) => {
    if (user) {
      const updatedUser = { ...user, ...updates };
      setUser(updatedUser);
      localStorage.setItem("user", JSON.stringify(updatedUser));
      
      // Update the demo_user specific to the email if it exists
      if (updatedUser.email) {
        localStorage.setItem(`demo_user_${updatedUser.email}`, JSON.stringify({
          name: updatedUser.name,
          email: updatedUser.email
        }));
      }
    }
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout, updateUser, isAuthenticated: !!token, isLoading }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
