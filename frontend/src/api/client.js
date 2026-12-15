/**
 * frontend/src/api/client.js
 * CSRF-aware API Client with Zero-Trust credentials, 401 session expiration handling,
 * 503 Maintenance detection, and secure PDF blob streaming downloads.
 */

export class ApiError extends Error {
  constructor(status, code, message, details = null, isMaintenance = false) {
    super(message || "An unexpected API error occurred.");
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.isMaintenance = isMaintenance;
  }
}

let onUnauthorizedCallback = null;

export function setOnUnauthorized(callback) {
  onUnauthorizedCallback = callback;
}

export function getCookie(name) {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp("(^|;\\s*)(" + name + ")=([^;]*)"));
  return match ? decodeURIComponent(match[3]) : null;
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };

  // Attach CSRF Token on mutating HTTP requests
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrfToken = getCookie("mais_csrf_token");
    if (csrfToken) {
      headers["X-CSRF-Token"] = csrfToken;
    }
  }

  // Set Content-Type to application/json unless body is FormData (e.g. file upload)
  let body = options.body;
  if (body instanceof FormData) {
    delete headers["Content-Type"];
    delete headers["content-type"];
  } else if (body && typeof body !== "string") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  const fetchOptions = {
    ...options,
    method,
    headers,
    credentials: "include",
    body,
  };

  let response;
  try {
    response = await fetch(path, fetchOptions);
  } catch (err) {
    throw new ApiError(0, "NETWORK_ERROR", "Failed to connect to the server. Please check your connection.");
  }

  // Handle 503 Service Unavailable (Module in Maintenance Mode)
  if (response.status === 503) {
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {}
    throw new ApiError(
      503,
      "MODULE_MAINTENANCE",
      payload?.message || "This module is temporarily unavailable due to scheduled maintenance.",
      payload,
      true
    );
  }

  // Handle 401 Unauthorized (Session Expired / Invalid)
  if (response.status === 401) {
    if (onUnauthorizedCallback && !options.skipAuthRedirect) {
      onUnauthorizedCallback();
    }
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {}
    throw new ApiError(
      401,
      payload?.error || "UNAUTHORIZED",
      payload?.message || "Session has expired or is invalid. Please log in again.",
      payload
    );
  }

  // Parse JSON response
  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch (_) {
      data = null;
    }
  }

  if (!response.ok) {
    const errCode = data?.error || `HTTP_${response.status}`;
    const errMsg = data?.message || (typeof data?.error === "string" ? data.error : "Request failed.");
    const errDetails = data?.details || data;
    throw new ApiError(response.status, errCode, errMsg, errDetails);
  }

  return data;
}

export async function downloadPdf(path, defaultFilename = "document.pdf") {
  const headers = {};
  const csrfToken = getCookie("mais_csrf_token");
  if (csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  let response;
  try {
    response = await fetch(path, {
      method: "GET",
      credentials: "include",
      headers,
    });
  } catch (err) {
    throw new ApiError(0, "NETWORK_ERROR", "Failed to connect to the server for download.");
  }

  if (!response.ok) {
    let errJson = null;
    try {
      errJson = await response.json();
    } catch (_) {}
    throw new ApiError(
      response.status,
      errJson?.error || "DOWNLOAD_FAILED",
      errJson?.message || "Failed to download document.",
      errJson
    );
  }

  const blob = await response.blob();
  let filename = defaultFilename;
  const disposition = response.headers.get("content-disposition");
  if (disposition && disposition.includes("filename=")) {
    const match = disposition.match(/filename="?([^";]+)"?/);
    if (match && match[1]) {
      filename = match[1];
    }
  }

  const blobUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.URL.revokeObjectURL(blobUrl);
}
