import type { Role, Uuid } from "@/shared/types";

export interface User {
  id: Uuid;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
}
