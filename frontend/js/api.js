// Calls to the backend. No keys live in the frontend.

const TIMEOUT_MS = 75000; // the server may make several model calls per message

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function createApi(base) {
  let session = null;

  async function request(path, { method = "GET", body, token } = {}) {
    const headers = {};
    if (body) headers["Content-Type"] = "application/json";
    const auth = token ?? session?.token;
    if (auth) headers["X-Session-Token"] = auth;

    let response;
    try {
      response = await fetch(base + path, {
        method,
        headers,
        body: body && JSON.stringify(body),
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch {
      throw new ApiError(0, "network", "Can't reach the server. Check it is running, then try again.");
    }
    if (response.status === 204) return null;
    const data = await response.json().catch(() => null);
    if (!response.ok || !data) {
      const error = data?.error || {};
      throw new ApiError(response.status, error.code, error.message || "Something went wrong.");
    }
    return data;
  }

  return {
    current: () => session,
    health: () => request("/health"),
    async open(id, token) {
      const data = await request(`/sessions/${id}`, { token });
      session = { id, token };
      return data;
    },
    remove: (id, token) => request(`/sessions/${id}`, { method: "DELETE", token }),
    async audio(messageId) {
      const response = await fetch(`${base}/sessions/${session.id}/messages/${messageId}/audio`, {
        headers: { "X-Session-Token": session.token },
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) throw new ApiError(response.status, "voice", "No audio");
      return response.blob();
    },
    end: () => request(`/sessions/${session.id}/end`, { method: "POST" }),
    flag: (messageId) => request(`/sessions/${session.id}/messages/${messageId}/flag`, { method: "POST" }),
    async createSession() {
      session = null;
      const data = await request("/sessions", { method: "POST" });
      session = { id: data.session_id, token: data.session_token };
      return data;
    },
    sendMessage(text, inputMode, clientMessageId) {
      return request(`/sessions/${session.id}/messages`, {
        method: "POST",
        body: { text, input_mode: inputMode, client_message_id: clientMessageId },
      });
    },
    requestSupport: () => request(`/sessions/${session.id}/support`, { method: "POST" }),
    pause: () => request(`/sessions/${session.id}/pause`, { method: "POST" }),
    resume: () => request(`/sessions/${session.id}/resume`, { method: "POST" }),
  };
}
