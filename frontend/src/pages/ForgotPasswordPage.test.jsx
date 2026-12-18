import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../context/ThemeContext";
import ForgotPasswordPage from "./ForgotPasswordPage";

vi.mock("../services/researchService", () => ({ authService: { forgotPassword: vi.fn() } }));
const { authService } = await import("../services/researchService");

describe("ForgotPasswordPage", () => {
  it("sends the reset request and shows the same message for every address", async () => {
    authService.forgotPassword.mockResolvedValue({});
    render(
      <ThemeProvider>
        <MemoryRouter>
          <ForgotPasswordPage />
        </MemoryRouter>
      </ThemeProvider>,
    );
    await userEvent.type(screen.getByLabelText("Email address"), "  someone@example.com ");
    await userEvent.click(screen.getByRole("button", { name: /Send reset link/ }));

    expect(authService.forgotPassword).toHaveBeenCalledWith("someone@example.com");
    expect(await screen.findByText(/If an account exists/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to log in/ })).toHaveAttribute("href", "/login");
  });
});
