import { describe, expect, it } from "vitest";
import { formatDate, formatHours, formatRand, hoursBetween, normaliseMobile, weekStart, toIsoDate } from "./index";

describe("formatters", () => {
  it("shows calendar dates as yyyy/MM/dd without a timezone shift", () => {
    expect(formatDate("2026-03-02")).toBe("2026/03/02");
    expect(formatDate(null)).toBe("");
  });
  it("formats hours and rand", () => {
    expect(formatHours(7.5)).toBe("7.5 h");
    expect(formatHours("8.00")).toBe("8 h");
    expect(formatRand(1234.5)).toBe("R 1 234,50");
  });
  it("normalises South African mobiles to E.164", () => {
    expect(normaliseMobile("082 123 4567")).toBe("+27821234567");
    expect(normaliseMobile("+27 72 000 1111")).toBe("+27720001111");
    expect(normaliseMobile("012 345 6789")).toBeNull();
  });
  it("computes worked hours net of breaks", () => {
    expect(hoursBetween("08:00", "16:30", 30)).toBe(8);
    expect(hoursBetween("10:00", "09:00")).toBe(0);
  });
  it("finds the Monday of the week", () => {
    expect(toIsoDate(weekStart(new Date(2026, 11, 3)))).toBe("2026-11-30");
    expect(toIsoDate(weekStart(new Date(2026, 10, 30)))).toBe("2026-11-30");
  });
});
