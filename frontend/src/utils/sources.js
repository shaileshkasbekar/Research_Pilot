/** Sources from uploaded documents have a document:// address: show them, but never as a web link. */
export function isWebUrl(url) {
  return typeof url === "string" && /^https?:\/\//i.test(url);
}

/** Props for an <a> that points at a source: a new-tab link for web pages, plain text otherwise. */
export function linkProps(url) {
  return isWebUrl(url) ? { href: url, target: "_blank", rel: "noopener noreferrer" } : {};
}

export function isUploaded(source) {
  return source?.source_type === "uploaded" || (typeof source?.url === "string" && source.url.startsWith("document://"));
}
