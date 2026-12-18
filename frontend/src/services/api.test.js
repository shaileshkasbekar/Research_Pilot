import { describe, expect, it } from "vitest";
import { getErrorMessage } from "./api";

describe("getErrorMessage", () => {
  it("uses the server's message", () => {
    expect(getErrorMessage({ response: { status: 409, data: { detail: "Already running" } } })).toBe("Already running");
  });

  it("joins validation errors", () => {
    const error = { response: { status: 422, data: { detail: [{ msg: "too short" }, { msg: "required" }] } } };
    expect(getErrorMessage(error)).toBe("too short; required");
  });

  it("explains server and network failures in plain words", () => {
    expect(getErrorMessage({ response: { status: 503, data: {} } })).toMatch(/server had a problem/);
    expect(getErrorMessage({ request: {} })).toMatch(/Cannot reach/);
    expect(getErrorMessage(new Error("x"), "Fallback")).toBe("Fallback");
  });
});
