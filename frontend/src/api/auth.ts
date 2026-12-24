import { apiClient } from "@/api/client";
import type { TokenResponse, User } from "@/types/api";

export async function loginRequest(email: string, password: string): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/auth/login", { email, password });
  return data;
}

export async function registerRequest(
  full_name: string,
  email: string,
  password: string
): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/auth/register", {
    full_name,
    email,
    password,
  });
  return data;
}

export async function fetchMeRequest(): Promise<User> {
  const { data } = await apiClient.get<User>("/auth/me");
  return data;
}
