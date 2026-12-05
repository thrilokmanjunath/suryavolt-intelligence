import { describe, expect, it } from "vitest";
import { bill, monthlyChange, months, rupees, hours, cleanText, setting } from "../src/lib/format";
import { toCSV, validateDecision, type ReviewRecord } from "../src/lib/review";
import { buildQueue, filterQueue, emptyFilter } from "../src/lib/fleet";
import { mustRunWatts, DEFAULT_APPLIANCES } from "../src/lib/advisorInput";
import type { Alert, Device } from "../src/contracts/contract";

describe("format", () => {
  it("formats rupees, credits and monthly changes in plain words", () => {
    expect(rupees(123456)).toBe("₹1,23,456");
    expect(bill(-517)).toBe("₹517 credit");
    expect(monthlyChange(-420)).toBe("Saves ₹420 a month");
    expect(monthlyChange(0.2)).toBe("No change to the bill");
    expect(months(null)).toBe("Does not pay back");
    expect(months(300)).toBe("More than 20 years");
    expect(hours(0.5)).toBe("30 min");
  });
});

describe("review log rules", () => {
  it("requires a reviewer and a reason for overrides", () => {
    expect(validateDecision("", "Approve", "")).toMatch(/reviewer/);
    expect(validateDecision("Asha, service manager", "Reject", "")).toMatch(/reason/);
    expect(validateDecision("Asha, service manager", "Approve", "")).toBeNull();
  });
  it("neutralises spreadsheet formulas in CSV export", () => {
    const r = { id: "X", source: "fleet", reference: "=HYPERLINK(1)", title: "t", recommendation: "r", evidence: [], indicators: [], confidence: "c",
      created_at: "", created_by: "", status: "Open", events: [], outcome: "", outcome_note: "" } as ReviewRecord;
    expect(toCSV([r]).split("\n")[1]).toContain("'=HYPERLINK(1)");
  });
});

describe("fleet queue", () => {
  const dev = (id: string, area: string): Device => ({ device_id: id, area, family: "Home UPS", model: "m" } as unknown as Device);
  const al = (id: string, sev: 1 | 2 | 3, code: string): Alert => ({ alert_id: `${id}-${code}`, device_id: id, severity: sev, code, title: code, category: "Battery", status_basis: "confirmed" } as unknown as Alert);
  it("orders by urgency and filters by area and search", () => {
    const q = buildQueue([dev("A", "X"), dev("B", "Y"), dev("C", "Y")], [al("A", 2, "LOW"), al("B", 3, "SOLAR"), al("B", 1, "TEMP")]);
    expect(q.map((r) => r.device.device_id)).toEqual(["B", "A"]);
    expect(filterQueue(q, { ...emptyFilter, area: "X" }, () => "Not reviewed").length).toBe(1);
    expect(filterQueue(q, { ...emptyFilter, q: "solar" }, () => "Not reviewed")[0].device.device_id).toBe("B");
  });
});

describe("advisor inputs", () => {
  it("sums only must-run appliances", () => {
    expect(mustRunWatts(DEFAULT_APPLIANCES)).toBe(3 * 75 + 6 * 10 + 15 + 100 + 150);
  });
});

describe("display text", () => {
  it("shows the rupee sign without touching other words", () => {
    expect(cleanText("offer a Rs 600 installer visit")).toBe("offer a ₹600 installer visit");
    expect(cleanText("costs Rs 1,20,000 more")).toBe("costs ₹1,20,000 more");
    expect(cleanText("Rsvp and Rs. 5")).toBe("Rsvp and ₹5");
    expect(cleanText("headroom (800 W >= 515 W)")).toBe("headroom (800 W ≥ 515 W)");
    expect(cleanText(undefined)).toBe("");
  });
  it("turns setting codes into words", () => {
    expect(setting("solar_first")).toBe("Solar first");
    expect(setting("odd_code")).toBe("odd code");
    expect(setting(null)).toBe("not recorded");
  });
});
