import api from "./api";

export const authService = {
  register: (data) => api.post("/api/auth/register", data).then((r) => r.data),
  login: (data) => api.post("/api/auth/login", data).then((r) => r.data),
  me: () => api.get("/api/auth/me").then((r) => r.data),
};

export const researchService = {
  create: (data) => api.post("/api/research", data).then((r) => r.data),
  list: () => api.get("/api/research").then((r) => r.data),
  get: (id) => api.get(`/api/research/${id}`).then((r) => r.data),
  approve: (id, questions) => api.post(`/api/research/${id}/approve`, { questions }).then((r) => r.data),
  cancel: (id) => api.post(`/api/research/${id}/cancel`).then((r) => r.data),
  remove: (id) => api.delete(`/api/research/${id}`),
  report: (id, version) =>
    api.get(`/api/research/${id}/report`, { params: version ? { version } : {} }).then((r) => r.data),
  reportVersions: (id) => api.get(`/api/research/${id}/reports`).then((r) => r.data),

  /** Download an export (pdf | markdown) with the auth header, then save it as a file. */
  async download(id, format, version) {
    const response = await api.get(`/api/research/${id}/report/${format}`, {
      params: version ? { version } : {},
      responseType: "blob",
      timeout: 60000,
    });
    const disposition = response.headers["content-disposition"] || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `research-report.${format === "pdf" ? "pdf" : "md"}`;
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

export const healthService = {
  check: () => api.get("/api/health").then((r) => r.data),
};
