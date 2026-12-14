
import { apiRequest } from './api'

export interface User {
  id: string
  email: string
}

interface AuthResponse {
  access_token: string
  token_type: string
}

export async function register(email: string, password: string) {
  return apiRequest<User>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
}

export async function login(email: string, password: string) {
  const data = await apiRequest<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })

  localStorage.setItem('access_token', data.access_token)
  return data
}

export async function getCurrentUser() {
  return apiRequest<User>('/api/auth/me')
}

export function logout() {
  localStorage.removeItem('access_token')
}
