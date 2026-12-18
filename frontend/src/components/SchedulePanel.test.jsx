import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import SchedulePanel from "./SchedulePanel";

vi.mock("../services/researchService", () => ({ researchService: { schedule: vi.fn() } }));
const { researchService } = await import("../services/researchService");

describe("SchedulePanel", () => {
  it("turns on a weekly refresh", async () => {
    const updated = { id: 4, refresh_interval_days: 7, next_refresh_at: "2027-01-01T09:00:00Z", refresh_count: 0 };
    researchService.schedule.mockResolvedValue(updated);
    const onChange = vi.fn();
    render(<SchedulePanel project={{ id: 4, refresh_interval_days: null, refresh_count: 0 }} onChange={onChange} />);

    expect(screen.getByRole("radio", { name: "Off" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(screen.getByRole("radio", { name: "Weekly" }));
    expect(researchService.schedule).toHaveBeenCalledWith(4, 7);
    expect(onChange).toHaveBeenCalledWith(updated);
  });

  it("shows when the next refresh happens", () => {
    render(
      <SchedulePanel project={{ id: 4, refresh_interval_days: 30, next_refresh_at: "2027-01-01T09:00:00Z", refresh_count: 2 }} onChange={vi.fn()} />,
    );
    expect(screen.getByRole("radio", { name: "Monthly" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText(/Next refresh:/)).toBeInTheDocument();
    expect(screen.getByText(/Refreshed 2 times so far/)).toBeInTheDocument();
  });
});
