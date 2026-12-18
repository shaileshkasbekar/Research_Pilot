import api from "./api";

export const API_BASE = import.meta.env.VITE_API_URL || "";

export const authService = {
  register: (data) => api.post("/api/auth/register", data).then((r) => r.data),
  login: (data) => api.post("/api/auth/login", data).then((r) => r.data),
  me: () => api.get("/api/auth/me").then((r) => r.data),
  updateProfile: (data) => api.patch("/api/auth/me", data).then((r) => r.data),
  changePassword: (data) => api.post("/api/auth/me/password", data),
  deleteAccount: (password) => api.delete("/api/auth/me", { data: { password } }),
  forgotPassword: (email) => api.post("/api/auth/forgot-password", { email }).then((r) => r.data),
  resetPassword: (token, new_password) => api.post("/api/auth/reset-password", { token, new_password }),
  verifyEmail: (token) => api.post("/api/auth/verify-email", { token }).then((r) => r.data),
  resendVerification: () => api.post("/api/auth/verify-email/send").then((r) => r.data),
};

export const documentService = {
  /** Upload a PDF / DOCX / TXT / MD file; it becomes a source of the next research project. */
  upload: (file, onProgress) => {
    const form = new FormData();
    form.append("file", file);
    return api
      .post("/api/documents", form, {
        timeout: 120000,
        onUploadProgress: (e) => onProgress?.(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
      })
      .then((r) => r.data);
  },
  list: (unused = true) => api.get("/api/documents", { params: { unused } }).then((r) => r.data),
  remove: (id) => api.delete(`/api/documents/${id}`),
};

export const publicService = {
  report: (token) => api.get(`/api/public/reports/${token}`).then((r) => r.data),
  pdfUrl: (token) => `${import.meta.env.VITE_API_URL || ""}/api/public/reports/${token}/pdf`,
};

const EXT = { pdf: "pdf", markdown: "md", docx: "docx" };

export const researchService = {
  create: (data) => api.post("/api/research", data).then((r) => r.data),
  /** Paginated history: { items, total, page, page_size } */
  list: (params = {}) => api.get("/api/research", { params }).then((r) => r.data),
  get: (id) => api.get(`/api/research/${id}`).then((r) => r.data),
  progress: (id) => api.get(`/api/research/${id}/progress`).then((r) => r.data),
  logs: (id, afterId = 0) => api.get(`/api/research/${id}/logs`, { params: { after_id: afterId } }).then((r) => r.data),
  graph: (id) => api.get(`/api/research/${id}/graph`).then((r) => r.data),
  streamToken: (id) => api.post(`/api/research/${id}/stream-token`).then((r) => r.data),
  approve: (id, questions) => api.post(`/api/research/${id}/approve`, { questions }).then((r) => r.data),
  followUp: (id, questions) => api.post(`/api/research/${id}/follow-up`, { questions }).then((r) => r.data),
  cancel: (id) => api.post(`/api/research/${id}/cancel`).then((r) => r.data),
  remove: (id) => api.delete(`/api/research/${id}`),
  report: (id, version) =>
    api.get(`/api/research/${id}/report`, { params: version ? { version } : {} }).then((r) => r.data),
  reportVersions: (id) => api.get(`/api/research/${id}/reports`).then((r) => r.data),
  compare: (params) => api.get("/api/reports/compare", { params }).then((r) => r.data),
  share: (id) => api.post(`/api/research/${id}/share`).then((r) => r.data),
  unshare: (id) => api.delete(`/api/research/${id}/share`),
  ask: (id, question) => api.post(`/api/research/${id}/ask`, { question }, { timeout: 90000 }).then((r) => r.data),
  questions: (id) => api.get(`/api/research/${id}/questions`).then((r) => r.data),
  schedule: (id, interval_days) => api.put(`/api/research/${id}/schedule`, { interval_days }).then((r) => r.data),

  /** Download an export (pdf | markdown | docx) with the auth header, then save it as a file. */
  async download(id, format, version) {
    const response = await api.get(`/api/research/${id}/report/${format}`, {
      params: version ? { version } : {},
      responseType: "blob",
      timeout: 60000,
    });
    const disposition = response.headers["content-disposition"] || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `research-report.${EXT[format] || format}`;
    const url = URL.createObjectURL(response.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

export const statsService = {
  dashboard: (days = 14) => api.get("/api/stats/dashboard", { params: { days } }).then((r) => r.data),
  usage: () => api.get("/api/stats/usage").then((r) => r.data),
  evalResults: () => api.get("/api/eval/results").then((r) => r.data),
};

export const healthService = {
  check: () => api.get("/api/health").then((r) => r.data),
};
