import { alert } from "../test/fixtures";
import { sortAlerts } from "./useLiveAlerts";

describe("sortAlerts", () => {
  it("puts open before acknowledged, then by priority, then oldest first", () => {
    const sorted = sortAlerts([
      alert({ alert_id: "done", priority: "CRITICAL", status: "ACKNOWLEDGED" }),
      alert({ alert_id: "normal", priority: "NORMAL" }),
      alert({ alert_id: "high-new", priority: "HIGH", created_at: "2026-12-02T10:05:00Z" }),
      alert({ alert_id: "high-old", priority: "HIGH", created_at: "2026-12-02T10:01:00Z" }),
      alert({ alert_id: "crit", priority: "CRITICAL" }),
    ]);
    expect(sorted.map((a) => a.alert_id)).toEqual(["crit", "high-old", "high-new", "normal", "done"]);
  });
});
