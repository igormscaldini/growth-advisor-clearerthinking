/**
 * Build a synthetic PeriodEntry for a user-picked [start, end] range, using:
 *   - the daily_window KPI series (sliced to the range)
 *   - the daily_window channel / campaign / revenue_category breakdowns
 *
 * Output matches the shape the tab components expect, so they don't need to know
 * whether the period came from a preset or a custom selection.
 */

import { PeriodEntry, RangeSlice, Snapshot } from "./snapshot";
import { daysBetween } from "./format";
import { sliceFlowDaily } from "./flow";

type DailyRow<K extends string> = { date: string } & Record<K, number>;

function inRange(date: string, start: string, end: string): boolean {
  return date >= start && date <= end;
}

function filterDaily<T extends { date: string }>(rows: T[], start: string, end: string): T[] {
  return rows.filter((r) => inRange(r.date, start, end));
}

function sumKey<K extends string>(rows: DailyRow<K>[], key: K): number {
  return rows.reduce((acc, r) => acc + (r[key] || 0), 0);
}

function impressionWeightedAvgPosition(
  rows: { date: string; position: number; impressions: number }[],
  start: string,
  end: string,
): number | null {
  const slice = filterDaily(rows, start, end);
  const totalImps = slice.reduce((s, r) => s + (r.impressions || 0), 0);
  if (!totalImps) return null;
  return slice.reduce((s, r) => s + r.position * (r.impressions || 0), 0) / totalImps;
}

function buildSlice(snapshot: Snapshot, start: string, end: string): RangeSlice {
  const win = snapshot.daily_window.kpi;
  const daily90 = snapshot.daily_window;

  // --- Daily KPI series sliced to [start, end] ---
  const ga4Daily = filterDaily(win.ga4_daily, start, end);
  const stripeDailyAll = filterDaily(win.stripe_m.daily, start, end);
  const stripeDailySplit = filterDaily(win.stripe_m.daily_split, start, end);
  const mrrHistory = filterDaily(win.mrr_history, start, end);
  const bhDailyRates = filterDaily(win.bh_daily_rates, start, end);
  const newSubsDaily = filterDaily(win.new_subs_daily.daily, start, end);
  const cogDaily = filterDaily(win.cog_sales.daily, start, end);
  const pdfDaily = filterDaily(win.pdf_sales.daily, start, end);
  const newStripeSubsDaily = filterDaily(win.new_stripe_subs?.daily || [], start, end);
  const adsDaily = filterDaily(win.ads.daily, start, end);
  const kwDaily = filterDaily(win.kw_pos.daily, start, end);

  // --- Aggregate GA4 audience metrics from daily ---
  const usersTotal = sumKey(ga4Daily, "users");
  const modulesStartedTotal = sumKey(ga4Daily, "modules_started");
  const modulesFinishedTotal = sumKey(ga4Daily, "modules_finished");

  // --- Aggregate Stripe ---
  const grossUsd = stripeDailyAll.reduce((s, r) => s + (r.revenue || 0), 0);
  const subUsd = stripeDailySplit.reduce((s, r) => s + (r.subscription || 0), 0);
  const nonSubUsd = stripeDailySplit.reduce((s, r) => s + (r.non_subscription || 0), 0);

  // --- beehiiv campaigns sent in [start, end]: totals and rates defined exactly as the presets
  // define them in data_layer.beehiiv_metrics (opens / sent, clicks / sent, unsubs / sent). The
  // per-campaign rows also feed the New Newsletter Subscribers card's unsubscriber bars.
  const campaigns = filterDaily(win.bh?.per_campaign || [], start, end);
  const sentTotal = campaigns.reduce((s, c) => s + (c.sent || 0), 0);
  const opensTotal = campaigns.reduce((s, c) => s + (c.opens || 0), 0);
  const clicksTotal = campaigns.reduce((s, c) => s + (c.clicks || 0), 0);
  const unsubsTotal = campaigns.reduce((s, c) => s + (c.unsubs || 0), 0);
  // Fallback when the window carries no per-campaign rows: mean of the daily rates.
  const bhRatesNonZero = bhDailyRates.filter((r) => r.open_rate || r.unsubscribe_rate || r.click_rate);
  const meanRate = (key: "open_rate" | "click_rate" | "unsubscribe_rate") =>
    bhRatesNonZero.length ? bhRatesNonZero.reduce((s, r) => s + r[key], 0) / bhRatesNonZero.length : 0;
  const avgOpen = sentTotal ? opensTotal / sentTotal : meanRate("open_rate");
  const avgClick = sentTotal ? clicksTotal / sentTotal : meanRate("click_rate");
  const avgUnsub = sentTotal ? unsubsTotal / sentTotal : meanRate("unsubscribe_rate");

  // --- Aggregate new subscribers daily ---
  const newSubsTotal = newSubsDaily.reduce((s, r) => s + (r.count || 0), 0);

  // --- Aggregate cog/pdf/ads ---
  const cogTotal = cogDaily.reduce((s, r) => s + (r.count || 0), 0);
  const pdfTotal = pdfDaily.reduce((s, r) => s + (r.count || 0), 0);
  const newStripeSubsTotal = newStripeSubsDaily.reduce((s, r) => s + (r.count || 0), 0);
  const adsSpend = adsDaily.reduce((s, r) => s + (r.spend || 0), 0);
  const adsImps = adsDaily.reduce((s, r) => s + (r.impressions || 0), 0);
  const adsClicks = adsDaily.reduce((s, r) => s + (r.clicks || 0), 0);
  const adsConv = adsDaily.reduce((s, r) => s + (r.conversions || 0), 0);

  // --- Aggregate GSC keyword position (impression-weighted) ---
  const kwAvg = impressionWeightedAvgPosition(kwDaily, start, end);
  const kwClicks = kwDaily.reduce((s, r) => s + (r.clicks || 0), 0);
  const kwImps = kwDaily.reduce((s, r) => s + (r.impressions || 0), 0);

  // --- Aggregate channel breakdown ---
  const channelTotals: Map<string, number> = new Map();
  for (const row of daily90.channel) {
    if (!inRange(row.date, start, end)) continue;
    channelTotals.set(row.channel, (channelTotals.get(row.channel) || 0) + row.count);
  }
  const modulesByChannel = [...channelTotals.entries()]
    .map(([channel, count]) => ({ channel, count }))
    .sort((a, b) => b.count - a.count);

  // --- Aggregate campaign breakdown ---
  const campaignTotals: Map<string, number> = new Map();
  for (const row of daily90.campaign) {
    if (!inRange(row.date, start, end)) continue;
    campaignTotals.set(row.campaign, (campaignTotals.get(row.campaign) || 0) + row.count);
  }
  const modulesByCampaign = [...campaignTotals.entries()]
    .map(([campaign, count]) => ({ campaign, count }))
    .sort((a, b) => b.count - a.count);

  // --- Aggregate revenue by category ---
  const cat = { subscriptions: 0, pdf: 0, cognitive: 0, tips: 0, other: 0 };
  for (const row of daily90.revenue_category) {
    if (!inRange(row.date, start, end)) continue;
    cat.subscriptions += row.subscriptions;
    cat.pdf += row.pdf;
    cat.cognitive += row.cognitive;
    cat.tips += row.tips || 0;
    cat.other += row.other;
  }

  // Get current MRR snapshot — not range-dependent
  const currentMrr = snapshot.snapshots.current_mrr;

  return {
    ga4: {
      users: usersTotal,
      sessions: 0,
      pageviews: 0,
      modules_started: modulesStartedTotal,
      modules_finished: modulesFinishedTotal,
    },
    ga4_daily: ga4Daily,
    stripe_m: {
      revenue_usd: grossUsd,
      gross_usd: grossUsd,
      refunded_usd: 0,
      subscription_usd: subUsd,
      non_subscription_usd: nonSubUsd,
      daily: stripeDailyAll,
      daily_split: stripeDailySplit,
    },
    mrr_history: mrrHistory.length ? mrrHistory : [{ date: end, mrr: currentMrr }],
    bh: {
      error: null,
      total_subscribers: 0,
      new_subscribers: 0,
      campaigns_count: campaigns.length || bhRatesNonZero.length,
      emails_sent: sentTotal,
      email_opens: opensTotal,
      email_clicks: clicksTotal,
      open_rate: avgOpen,
      click_rate: avgClick,
      unsubscribes: unsubsTotal,
      unsubscribe_rate: avgUnsub,
      engaged_readers: 0,
      opens_per_campaign: campaigns.length ? opensTotal / campaigns.length : 0,
      per_campaign: campaigns,
      period_used_for_new_subs: "custom",
    },
    bh_daily_rates: bhDailyRates,
    new_subs_daily: {
      total: newSubsTotal,
      daily: newSubsDaily,
      error: null,
      capped: false,
    },
    cog_sales: { total: cogTotal, daily: cogDaily },
    pdf_sales: { total: pdfTotal, daily: pdfDaily },
    new_stripe_subs: { total: newStripeSubsTotal, daily: newStripeSubsDaily, error: null },
    ads: {
      spend_usd: adsSpend,
      impressions: adsImps,
      clicks: adsClicks,
      conversions: adsConv,
      daily: adsDaily,
      error: null,
    },
    modules_by_channel: modulesByChannel,
    modules_by_campaign: modulesByCampaign,
    kw_pos: { daily: kwDaily, avg_position: kwAvg, clicks: kwClicks, impressions: kwImps, keyword: win.kw_pos.keyword },
    revenue_cat: cat,
    flow: snapshot.daily_window.flow ? sliceFlowDaily(snapshot.daily_window.flow, start, end) : undefined,
  };
}

/**
 * Build a PeriodEntry for a custom [start, end] range.
 * Prior period = same length, immediately before start, if it fits inside the daily window.
 */
export function buildCustomPeriod(snapshot: Snapshot, start: string, end: string): PeriodEntry {
  const days = daysBetween(start, end);
  const startD = new Date(start);
  const priorEnd = new Date(startD);
  priorEnd.setDate(priorEnd.getDate() - 1);
  const priorStart = new Date(priorEnd);
  priorStart.setDate(priorStart.getDate() - days + 1);

  const priorStartIso = priorStart.toISOString().slice(0, 10);
  const priorEndIso = priorEnd.toISOString().slice(0, 10);
  const dailyMin = snapshot.daily_window.start;

  const priorFits = priorStartIso >= dailyMin;
  const priorSlice = priorFits
    ? buildSlice(snapshot, priorStartIso, priorEndIso)
    : buildSlice(snapshot, start, end); // fallback: no real prior — pass current so variance() returns null naturally

  return {
    start,
    end,
    prior_start: priorStartIso,
    prior_end: priorEndIso,
    derived: true,
    days,
    current: buildSlice(snapshot, start, end),
    prior: priorFits ? priorSlice : zeroOutForNoComparison(priorSlice),
  };
}

/** Return a slice with everything zeroed so variance() returns null (prev=0). Used when prior is out of range. */
function zeroOutForNoComparison(slice: RangeSlice): RangeSlice {
  return {
    ...slice,
    ga4: { users: 0, sessions: 0, pageviews: 0, modules_started: 0, modules_finished: 0 },
    stripe_m: { ...slice.stripe_m, gross_usd: 0, revenue_usd: 0, subscription_usd: 0, non_subscription_usd: 0, daily: [], daily_split: [] },
    mrr_history: [],
    bh: { ...slice.bh, open_rate: 0, click_rate: 0, unsubscribe_rate: 0, unsubscribes: 0, per_campaign: [] },
    new_subs_daily: { total: 0, daily: [], error: null, capped: false },
    cog_sales: { total: 0, daily: [] },
    pdf_sales: { total: 0, daily: [] },
    new_stripe_subs: { total: 0, daily: [], error: null },
    ads: { ...slice.ads, spend_usd: 0, impressions: 0, clicks: 0, conversions: 0, daily: [] },
    kw_pos: { ...slice.kw_pos, avg_position: null, clicks: 0, impressions: 0, daily: [] },
    revenue_cat: { subscriptions: 0, pdf: 0, cognitive: 0, tips: 0, other: 0 },
  };
}
