// src/api.js
// Fetch wrapper for RAFIQ FastAPI backend (supports both JSON and FormData).

const BASE_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

const TOKEN_KEY = "rafiq_token";
const USER_KEY = "rafiq_user";

export const auth = {
  getToken() {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  getUser() {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || "null"); } catch { return null; }
  },
  setSession(token, user) {
    try {
      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch { /* storage unavailable */ }
  },
  clear() {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } catch { /* storage unavailable */ }
  }
};

export class ApiError extends Error {
  constructor(message, status = 0, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

let onUnauthorized = null;
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

function readDetail(body, fallback) {
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map(d => `${(d.loc || []).filter(x => x !== "body").join(".")}: ${d.msg}`)
      .join(" | ");
  }
  return fallback;
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  const token = auth.getToken();
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;

  if (body !== undefined && !isFormData) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers.Authorization = `Bearer ${token}`;

  let res;
  try {
    res = await fetch(BASE_URL + path, {
      method,
      headers,
      body: body === undefined ? undefined : (isFormData ? body : JSON.stringify(body))
    });
  } catch {
    throw new ApiError("Network error", 0, "NETWORK");
  }

  let data = null;
  if (res.status !== 204) {
    try { data = await res.json(); } catch { data = null; }
  }

  if (!res.ok) {
    if (res.status === 401 && token && path !== "/auth/login") {
      auth.clear();
      if (onUnauthorized) onUnauthorized();
      throw new ApiError("Session expired", 401, "EXPIRED");
    }
    throw new ApiError(readDetail(data, `Request failed (${res.status})`), res.status);
  }

  return data;
}
