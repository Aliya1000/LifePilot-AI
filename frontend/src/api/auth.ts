import { apiRequest } from "./client";
import type {
  LoginRequest,
  RegisterRequest,
  TokenResponse,
  UserResponse,
} from "../types/api";

export function registerUser(payload: RegisterRequest): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/api/v1/auth/register", {
    method: "POST",
    body: payload,
    auth: false,
  });
}

export function loginUser(payload: LoginRequest): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: payload,
    auth: false,
  });
}

export function fetchCurrentUser(): Promise<UserResponse> {
  return apiRequest<UserResponse>("/api/v1/auth/me", {
    method: "GET",
  });
}
