/**
 * The 2027 goals as the dashboard shows them: one figure per goal, each against its target.
 *
 * GOALS.md holds the definitions. The Python side keeps the same numbers in goals.py, and
 * tests/test_goals_in_step.py fails when GOALS.md, goals.py and GOAL_TARGETS below differ, so a
 * target is changed in all three together. No value imports here: `node --test` runs this file as is.
 */

import type { Snapshot } from "./snapshot";

export const GOAL_YEAR = 2027;

export const GOAL_TARGETS = {
  gross_revenue_ytd_usd: 180_000,
  mrr_usd: 10_000,
  newsletter_subscribers: 1_000_000,
  avg_unique_opens_per_campaign: 150_000,
  engaged_subscribers: 310_000,
};

export type GoalKey = keyof typeof GOAL_TARGETS;

export interface GoalFigure {
  key: GoalKey;
  goal: string;
  /** null = the snapshot holds no value for it (source failed, or fetched before the figure existed). */
  current: number | null;
  target: number;
  money: boolean;
  /** Plain-text detail under the figure. */
  note?: string;
  /** Revenue only: the two parts of `current`. */
  parts?: { stripe: number; manual: number };
}

/** A segment count older than this against the snapshot's own time is called out as not recounted. */
export const ENGAGED_STALE_DAYS = 3;

const positive = (v: unknown): number | null => (typeof v === "number" && isFinite(v) && v > 0 ? v : null);

/** Share of the target reached, in percent, held between 0 and 100. */
export function progressPct(current: number | null, target: number): number {
  if (current == null || !(target > 0)) return 0;
  return Math.max(0, Math.min(100, (current / target) * 100));
}

/** "2027-01-01" for beehiiv's unix-seconds timestamp; null when it is missing. */
export function countedOn(unixSeconds: number | null | undefined): string | null {
  return positive(unixSeconds) == null ? null : new Date((unixSeconds as number) * 1000).toISOString().slice(0, 10);
}

/** Whole days between the segment's last count and the snapshot's own time; null when either is unknown. */
export function daysSinceCount(unixSeconds: number | null | undefined, generatedAt: string): number | null {
  const generated = Date.parse(generatedAt);
  if (positive(unixSeconds) == null || isNaN(generated)) return null;
  return Math.floor((generated - (unixSeconds as number) * 1000) / 86_400_000);
}

export function goalFigures(snapshot: Snapshot): GoalFigure[] {
  const s = snapshot.snapshots;
  const ytd = s.revenue_ytd && s.revenue_ytd.year === GOAL_YEAR ? s.revenue_ytd : null;
  const opens = s.avg_unique_opens_per_campaign;
  const engaged = s.engaged_readers;
  const counted = countedOn(engaged?.last_calculated);
  const age = daysSinceCount(engaged?.last_calculated, snapshot.generated_at);
  const engagedRule = "on the list 60+ days and opened 2+ newsletter emails in the past 60 days";

  return [
    {
      key: "gross_revenue_ytd_usd",
      goal: `Total revenue in ${GOAL_YEAR}`,
      current: ytd ? ytd.stripe_gross_usd + ytd.manual_usd : null,
      target: GOAL_TARGETS.gross_revenue_ytd_usd,
      money: true,
      parts: ytd ? { stripe: ytd.stripe_gross_usd, manual: ytd.manual_usd } : undefined,
    },
    {
      key: "mrr_usd",
      goal: "Monthly recurring revenue (MRR)",
      current: positive(s.current_mrr),
      target: GOAL_TARGETS.mrr_usd,
      money: true,
    },
    {
      key: "newsletter_subscribers",
      goal: "Newsletter subscribers",
      current: positive(s.total_subscribers),
      target: GOAL_TARGETS.newsletter_subscribers,
      money: false,
      note: "active subscribers in beehiiv",
    },
    {
      key: "avg_unique_opens_per_campaign",
      goal: "Average unique opens per campaign",
      current: positive(opens?.avg_unique_opens),
      target: GOAL_TARGETS.avg_unique_opens_per_campaign,
      money: false,
      note: opens?.campaigns_count
        ? opens.window_days
          ? `average of ${opens.campaigns_count} regular editions (One Helpful Idea + main newsletter) in the last ${opens.window_days} days`
          : `average of ${opens.campaigns_count} campaigns sent to 100k+ subscribers`
        : undefined,
    },
    {
      key: "engaged_subscribers",
      goal: "Engaged subscribers",
      current: positive(engaged?.engaged),
      target: GOAL_TARGETS.engaged_subscribers,
      money: false,
      note:
        counted == null
          ? engagedRule
          : age != null && age >= ENGAGED_STALE_DAYS
            ? `${engagedRule}; beehiiv has not recounted since ${counted}`
            : `${engagedRule}; counted ${counted}`,
    },
  ];
}

/** The two 2026 goals that have no 2027 target, still shown under the table. */
export function trackedWithoutTarget(snapshot: Snapshot): { label: string; value: string }[] {
  const s = snapshot.snapshots;
  const position = positive(s.keyword_overall?.position);
  return [
    { label: "active paying subscribers", value: positive(s.active_subscribers) == null ? "no data" : String(Math.round(s.active_subscribers)) },
    { label: 'Google position for "personality test"', value: position == null ? "no impressions" : position.toFixed(1) },
  ];
}
