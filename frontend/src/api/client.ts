import axios, { AxiosError } from "axios";
import { useAuthStore } from "@/store/authStore";
import type { ApiErrorEnvelope } from "@/types/api";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120_000,
});

apiClient.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorEnvelope>) => {
    if (error.response?.status === 401) {
      const url = error.config?.url ?? "";
      if (!url.includes("/auth/login") && !url.includes("/auth/register")) {
        useAuthStore.getState().logout();
      }
    }
    return Promise.reject(error);
  }
);

export function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError<ApiErrorEnvelope>(err)) {
    return (
      err.response?.data?.error?.message ||
      err.response?.data?.detail ||
      err.message ||
      "Request failed."
    );
  }
  if (err instanceof Error) return err.message;
  return "An unexpected error occurred.";
}
