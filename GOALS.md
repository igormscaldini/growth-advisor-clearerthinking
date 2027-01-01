# Clearer Thinking growth goals

_Last updated: 2027-01-01_

The growth targets Igor is working toward in 2027, followed by the 2026 targets and how that year ended. Updated by Igor; referenced by the advisor whenever discussing goals, progress or strategy.

The 2027 numbers also live in `goals.py` (weekly letter) and `frontend/lib/goals.ts` (dashboard). `tests/test_goals_in_step.py` fails when the three differ, so change them together.

## 2027 targets

Set by Igor in the 2026 review for the team (2026-12-31). On 2027-01-01 he added engaged subscribers and lowered the opens goal from 200,000 to 150,000. All five are for the end of 2027.

1. **$180,000 total revenue**
   - What counts: Stripe gross volume of 2027 (successful charges, before refunds, without the payments a manual line already counts) plus the non-Stripe revenue of 2027 entered by hand: sponsorships, MailList Accelerator, affiliates, beehiiv ad network (`MANUAL_REVENUE_2027` in `fetch_snapshot.py`). Revenue of 2026 that is invoiced in 2027 stays in 2026.
   - 2026 result: $106,653, so +69%.
   - Tracked on dashboard: *Progress against goals*, counted from January 1 whatever period is selected.

2. **$10,000 MRR**
   - Source: Stripe current MRR snapshot.
   - 2026 result: $5,206 on December 31 (peak $6.0k at the end of November), so +92%.

3. **1,000,000 newsletter subscribers**
   - Source: beehiiv active subscribers.
   - 2026 result: 658,852, so +52%. The plan and its model: `reports/one_million_plan_2026-12-26_src/`.

4. **150,000 average unique opens per campaign**
   - Definition (Igor, 2026-11-13): average `unique_opens` per **regular edition** over the **last 90 days**: One Helpful Idea and the main article newsletter only. No promo emails, tool launches, workshop invitations or reminders, coaching blasts, the Monthly Debrief or test sends.
   - An edition = every send on one US Eastern day summed (segment, A/B and sending-domain splits are one campaign); it counts when it reached 100,000+ readers, opened at 15%+ (re-sends to dormant readers open under 10%) and is at least 3 days old (opens still accruing). Rules in `newsletter_editions.py`.
   - Source: beehiiv posts API (`stats.email.unique_opens` / `recipients`), computed in `beehiiv_avg_unique_opens_per_campaign()` in `data_layer.py`.
   - 2026 result: 103,737 in November (7 regular editions), the month Igor chose for the 2026 review, so +45%. The other readings of the same goal on January 1: December 83,100 (from which 150,000 is +81%), November and December together 93,401, the rolling 90 days above 91,015. November had four editions sent to the whole list, December three.

5. **310,000 engaged subscribers**
   - Definition (Igor, 2027-01-01): an engaged subscriber is active, has been on the list for 60 days or more, and opened **two or more newsletter emails in the past 60 days**. One open is not enough, which is why he chose it over "opened at least one email in 90 days" and over an open-rate threshold (a third of the people passing "20% open rate in 30 days" had opened a single email).
   - Source: the dynamic beehiiv segment "Engaged subscribers: 2+ opens in 60 days" (rule: `status = 'active' AND signup_date <= NOW() - INTERVAL '2 months' AND unique_opens(within: '2 months', sendable_type: 'post') >= 2`), read by `beehiiv_engaged_readers()` in `data_layer.py`. The dashboard finds it by name: do not rename it in beehiiv.
   - Target: the 2026 result plus 50% (Igor's rule): 206,437 x 1.5 = 309,656, rounded to 310,000.
   - The count moves with how many emails people are sent: opens are counted over every newsletter email, so a month with more sends to the whole list lifts it. Read it beside goal 4.
   - How the definition was chosen, and January against December 2026 under each candidate: `reports/engaged_readers_2027-01-01_src/`.

Also a 2027 goal, without a number: **professionalization**. A full CT+ dashboard with a proper workflow, a better internal dashboard and other minor things.

### Followed without a 2027 target

The two 2026 goals that were not carried over still appear in the weekly letter and under the dashboard's goals table:

- Active paying subscribers (Stripe subscriptions with `status = active`): 89 at the end of 2026.
- Google position for "personality test" (Search Console average position; page https://programs.clearerthinking.org/personality-test.html).

## 2026 targets and how the year ended

Closed. The 2026 review deck reads its targets from this section (`reports/year_review_2026_src/analysis.py`), so keep the six numbered lines and their order.

1. **$120,000 gross revenue**
   - Result: $106,653 (89%). Stripe net of refunds plus sponsorships, MailList Accelerator, affiliates and the beehiiv ad network; part of the sponsorship money is an estimate until the invoices go out in January and February 2027.

2. **100 active Stripe subscribers**
   - Result: 89.

3. **#1 Google ranking for the keyword "personality test"**
   - Result: not reached. Average position 4.2 in the US in December.

4. **100,000 average unique opens per campaign**
   - Result: 103,737 (104%), the average of November's 7 regular editions, the month Igor chose for the review; met by that measure. December's 7 regular editions averaged 83,100 (83%), the two months together 93,401 (93%), and the goal's own rolling 90 days read 91,015 on January 1 (91%).
   - This goal replaced "200,000 engaged subscribers" in July 2026 (see 6).

5. **$5,000 MRR**
   - Result: $5,206 (104%). Met.

6. **200,000 engaged subscribers**
   - The goal Igor set at the start of 2026, then measured by the beehiiv segment "Engaged Reades - Open > 40%" (all-time open rate above 40%; now paused in beehiiv). By that rule the count was 113,337 on 2026-05-26 (the first record) and 116,824 on 2027-01-01.
   - Result by the definition chosen on 2027-01-01 (two or more opens in 60 days): 206,437 (103%). Like for like, January 2026 was about 183k to 187k against 219k at the end of December (those figures include people who have since unsubscribed), so +17% to +20% over the year.
