import { describe, expect, it } from "vitest";
import { isUploaded, isWebUrl, linkProps } from "./sources";

describe("source links", () => {
  it("links web pages in a new tab", () => {
    expect(linkProps("https://example.com/a")).toEqual({
      href: "https://example.com/a",
      target: "_blank",
      rel: "noopener noreferrer",
    });
  });

  it("never turns uploaded documents or unsafe schemes into links", () => {
    expect(linkProps("document://3/notes.pdf")).toEqual({});
    expect(linkProps("javascript:alert(1)")).toEqual({});
    expect(isWebUrl(undefined)).toBe(false);
  });

  it("recognises uploaded sources", () => {
    expect(isUploaded({ source_type: "uploaded", url: "x" })).toBe(true);
    expect(isUploaded({ source_type: "primary", url: "document://1/a.txt" })).toBe(true);
    expect(isUploaded({ source_type: "primary", url: "https://a.org" })).toBe(false);
  });
});
