import { createContext, useContext } from "react";

import type { User } from "@/features/auth/types";

export interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

/** Session de l'utilisateur connecté, fournie par AuthProvider. */
export const AuthContext = createContext<AuthState>(null!);

export const useAuth = () => useContext(AuthContext);
