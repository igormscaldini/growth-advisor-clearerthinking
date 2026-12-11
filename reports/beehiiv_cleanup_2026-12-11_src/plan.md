# beehiiv list cleanup plan

<div class="update" markdown="1">

**Update, December 11, 2026, afternoon: step 1 is done.** Igor acted on groups A and B in beehiiv himself, through one combined segment ("Cleanup A + B: suppressed + never opened 12+ months"). {{done_total}} people left the active list, which now has {{active_after}} subscribers. The workspace is at {{ws_after_done}} of {{ws_limit}}, with {{ws_free_done}} places free.

- **Group B ({{done_b}}) was unsubscribed.** The records are Inactive, keep their history and can be reactivated.
- **Group A ({{done_a}}) was deleted, not unsubscribed.** Those records no longer exist in beehiiv: its API answers "not found" for them and they are missing from the day's unsubscribe count. This plan advised Unsubscribe only. beehiiv emailed Igor two segment exports that afternoon; if one of them holds group A, that file is the only copy.
- **The hold-back was not applied.** The {{priv_in_b}} addresses in group B whose opens beehiiv cannot see and its {{buyers_in_b}} past buyers were unsubscribed with the rest.
- **Groups C to F are untouched.** The six segments "Cleanup A" to "Cleanup F" were deleted from beehiiv at Igor's request (deleting a segment changes no subscriber); their exact rules are kept in `segments.json` for the January step.
- **One correction to point 2 below.** About 1% of the people who had never opened register a first open on each whole-list send, so removing group B gives up roughly 600 opens per whole-list edition. "Will not add a single open" stands; "stay exactly where they are" was slightly too strong.

Everything below is the plan as proposed that morning, unchanged.

</div>

## The short version

**{{now}} subscribers ({{now_pct}} of the list) can be removed now with almost no chance of losing a reader.** They are two groups:

- **A. {{a}} addresses that beehiiv already refuses to send to.** They hard-bounced or were rejected by the mailbox provider, yet they still count as Active.
- **B. {{b}} people who have been on the list for more than a year, were delivered {{b_avg}} emails each on average, and never opened or clicked one.** Their records show no tool use, no purchase, no workshop and no partner sign-up.

**Another {{email_first}} ({{email_first_pct}}) are probably gone as well, but they should get one or two emails first**, in January: {{def}} who have never opened anything but are newer or show some other sign of life, and {{c}} who once read Clearer Thinking and have been silent for at least six months.

**The other {{rest}} ({{rest_pct}}) are not touched.**

"Remove" always means beehiiv's Unsubscribe: the status becomes Inactive, the record and its history stay, and the person can sign up again. Nothing is deleted. Nobody has been removed so far: the six groups sit in beehiiv as segments named "Cleanup A" to "Cleanup F", each marked as a proposal.

Four things you did not ask about and should know before you decide:

1. **The workspace is at {{ws_pct}} of its subscriber limit.** beehiiv's plan article says the limit counts the active subscribers of every publication in a workspace together. Clearer Thinking has {{active}}; the other five publications have {{ws_others}}, of which {{ws_dating}} are the Dating App list created on Nov 18. That makes {{ws_total}} against a limit of {{ws_limit}}, so {{ws_headroom}} places are left. A viral wave like October's (32,000 sign-ups in three days) would use that up in a day. Step 1 alone brings the workspace down to {{ws_after1}}.
2. **Removing these people will not add a single open.** They open nothing today, so unique opens per edition (goal 4: {{goal_now}} now, {{goal_target}} wanted) stay exactly where they are. The open rate rises, but only because the same opens are divided by fewer recipients. What you really get is a cleaner signal to Gmail, room under the limit and a list number you can defend.
3. **Who receives each send still matters more than who is on the list.** {{silent_90}} people ({{silent_90_pct}}) have not opened or clicked in 90 days, and whole-list articles still go to nearly all of them. Recommendation 1 of the [Nov 9 report](large_newsletter_list_management_2026-11-09.html) (send regular editions to engaged readers only) does more for Gmail than this cleanup and takes nobody off the list. The cleanup does not replace it.
4. **{{paying_unreachable}} paying CT+ members cannot receive Clearer Thinking's emails.** {{paying_inactive}} are Inactive in beehiiv and {{paying_invalid}} is marked invalid. I found this while checking the {{paying}} people who pay for a subscription today against the six groups (none of them is in one). It deserves a separate look.

## What good practice says

beehiiv's own pages were re-read today. The other sources come from the research done for the Nov 9 report.

<div class="practice" markdown="1">

| Who | What they do or advise | Source |
|---|---|---|
| Google, rules for bulk senders | "Consider unsubscribing recipients who don't open or read your messages." Keep spam complaints under 0.10%, never above 0.30%. | [Google](https://support.google.com/a/answer/81126) |
| Yahoo | "Consider sending a reconfirmation email to inactive subscribers periodically." | [Yahoo](https://senders.yahooinc.com/best-practices/) |
| beehiiv, Gmail guide (updated 2026-11-19) | "Send only to Gmail addresses that have opened or clicked recently (generally within the last 3-6 months, shorter if you're a daily sender)." Dead accounts accept mail that nobody sees: "Pruning these addresses is critical, even without bounce signals." A fix takes 7 to 14 days to show at Gmail. A dormant list should be mailed again gradually, never in one blast. | [beehiiv](https://www.beehiiv.com/support/article/33800492064663-gmail-specific-best-practices-for-email-delivery) |
| beehiiv, managing subscribers (updated 2026-11-30) | Build a segment of the inactive (its own example is an open rate of 0%), then Unsubscribe in bulk "if you want to stop sending to a group of subscribers without permanently removing their data". Deleting "is a permanent action and cannot be undone". | [beehiiv](https://www.beehiiv.com/support/article/12428610562327-managing-your-subscribers-on-beehiiv) |
| beehiiv, re-engagement automation (updated 2026-11-30) | The stock template starts at 90 days without opens or clicks, sends check-in emails, then sets the status to Inactive. It skips anyone who signed up inside the window. | [beehiiv](https://www.beehiiv.com/support/article/16666074781975-how-to-create-an-automation-for-re-engaging-subscribers) |
| beehiiv blog | Clean every 1 to 3 months, and at once if bounces pass 2% or spam flags reach 0.1%. A win-back is three emails (days 0, 4 and 7); more than four "typically hurts more than it helps". | [list hygiene](https://www.beehiiv.com/blog/list-hygiene-the-most-underrated-way-to-increase-your-open-rates), [win-back](https://www.beehiiv.com/blog/re-engagement-email-campaign) |
| Morning Brew (2019) | 60 days without an open, one email, removal after 48 hours. Tyler Denk says he "churned nearly 100,000 un-engaged subscribers". | [Digiday](https://digiday.com/media/publishers-reengage-dormant-email-subscribers), [Denk](https://www.linkedin.com/posts/tyler-denk_when-i-joined-morning-brew8-months-ago-activity-6359020374172200960-86-f) |
| 1440 (2020) | A new subscriber has "14 days (10 messages) to open an email before they become automatically removed from the list". | [Campaign Monitor](https://www.campaignmonitor.com/blog/email-marketing/1440-media-high-open-rates/) |
| HubSpot, owner of The Hustle | Stops mailing someone who never engaged after 11 emails, and a former reader after 16. The record is kept. | [HubSpot](https://knowledge.hubspot.com/marketing-email/what-is-graymail-and-how-can-i-avoid-sending-my-email-to-unengaged-contacts) |
| Matt McGarry, newsletter consultant | "I recommend unsubscribing them and excluding them from future newsletter sends." Win-back of two emails, four at most. | [Newsletter Operator](https://www.newsletteroperator.com/p/winback-and-clean-email-list) |
| Dan Oshinsky, ex BuzzFeed and The New Yorker | A weekly sender should act after 4 to 6 months of silence, with at least three emails over two weeks. Expect 2% to 5% back on a first campaign. | [Inbox Collective](https://inboxcollective.com/how-to-set-up-a-reactivation-campaign-to-win-back-inactive-email-subscribers/) |
| The Wall Street Journal (2019) | Fewer than 1% of the readers it tried to win back started reading again. | [Digiday](https://digiday.com/media/publishers-reengage-dormant-email-subscribers) |

</div>

**What they agree on**

1. An address that bounces goes at once.
2. Someone who has never engaged gets less patience than someone who once read: 10 to 16 unopened emails, not a year of them. Group B has had {{b_avg}}.
3. One to three emails before removal, then act. Very few people come back.
4. Unsubscribe or exclude; do not delete. beehiiv's automation article is the exception: it suggests deleting whoever the automation marks Inactive. I would not. beehiiv defines an active subscriber as one "who hasn't unsubscribed or been marked inactive", and the plan limit counts active subscribers only, so deleting gains nothing and erases the tool and purchase history on every record.
5. Cleaning is a standing rule, not a yearly event.

**Where this plan is deliberately slower than the textbook**

beehiiv's stock rule (90 days without an open or click) would put {{silent_90}} people, {{silent_90_pct}} of the list, into a removal flow today. I do not recommend starting there, for three reasons. CT's Gmail opens broke in August ([open-rate report, Nov 6](ohi_open_rate_drop_2026-11-06.html)), which points to mail landing where people do not look, so part of that silence is not disinterest. {{never_too_new}} of the people who have never opened are too new, or have had too few emails, to be judged. And a win-back blast to 300,000 silent addresses from a domain in that state is exactly the kind of send beehiiv's Gmail guide warns against. So the plan takes the certain cases now, the six-month cases in January, and moves toward 90 days only after that.

## The list today

{{active}} active subscribers on 2026-12-11. The six groups cannot overlap: each rule excludes the others.

<div class="groups" markdown="1">

| Group | People | Share | Who they are | Proposed action |
|---|---|---|---|---|
| **A. Undeliverable** | {{a}} | {{a_pct}} | On beehiiv's permanent suppression list. beehiiv drops them from every send. {{a_opened_once}} opened at least one email before the address died. | Unsubscribe now |
| **B. Never opened, 12+ months** | {{b}} | {{b_pct}} | On the list over a year, 20 or more emails delivered ({{b_delivered}} in total), no open and no click, no sign of life on the record. | Unsubscribe now |
| **D. Never opened, 12+ months, but a sign of life** | {{d}} | {{d_pct}} | Same as B, except the record shows a tool used, a purchase, a CT+ tier, a workshop or challenge, or a partner tag. {{d_avg}} emails each on average. | One email, then unsubscribe |
| **E. Never opened, 6 to 12 months** | {{e}} | {{e_pct}} | 20 or more emails delivered ({{e_avg}} on average), nothing opened. | One email, then unsubscribe |
| **F. Never opened, 2 to 6 months** | {{f}} | {{f_pct}} | 15 or more emails delivered ({{f_avg}} on average), nothing opened. | One email, then unsubscribe |
| **C. Lapsed readers** | {{c}} | {{c_pct}} | Opened or clicked at some point (lifetime open rate {{c_open_rate}}), then nothing for 180 days or more, with at least 8 emails delivered in that time. | Two emails, then unsubscribe |
| **Everyone else** | {{rest}} | {{rest_pct}} | Readers, recent sign-ups, and people silent for less than six months. | Keep |

</div>

How to read this:

- **"Never opened" means no trace at all.** beehiiv records an open when an email's images load, and also whenever a link is clicked. These people did neither, on any email.
- **Group B is almost entirely the 2025 migration.** At least {{b_import_floor}}% of it arrived through an import (about 339,000 records were imported in September and October 2025). "12+ months" is counted from the day a record entered beehiiv, and beehiiv knows nothing of what happened before that.
- **Together the groups cover the six-month silent.** Of the {{silent_180}} people with no open or click in 180 days, all but about {{silent180_outside}} are in one of the six groups. Those few have had too few emails to judge.
- **What the plan leaves alone on purpose.** {{silent_90_180}} people have been silent for 90 to 180 days; apart from those who are also in A or F, they stay. So do {{never_too_new}} who have never opened but joined less than 60 days ago or have had fewer than 15 to 20 emails (for example, {{f_window_never}} never-openers joined 2 to 6 months ago and only {{f}} of them have had 15 emails). Both are work for the standing rules in step 3.
- **The whole picture.** {{never}} active subscribers ({{never_pct}}) have never opened or clicked anything. Only {{verified_clickers}} ({{verified_clickers_pct}}) have ever made a click that beehiiv counts as human, which is why this plan judges people on opens and clicks together and never on clicks alone.

## The plan

### Ground rules

1. **Unsubscribe, never Delete.** Inactive subscribers get no email and do not count toward the plan limit, and their history stays.
2. **Export before every action.** The CSV holds email addresses, so it is stored privately and never in the project folder, which is public on GitHub.
3. **Recount right before acting.** Segments are recalculated and compared with today's numbers. A change of more than 2% stops the step until it is explained.
4. **A hold for the two known blind spots.** Before anything is removed, a tag goes on up to {{tag_max}} records. First, the {{buyers_b_to_f}} past Stripe buyers found in groups B to F ({{buyers_in_b}} of them in B): customers are left alone by every rule in this plan. Second, up to {{priv_core}} people in B with addresses at Proton, Tuta, Hey or Duck, who move to the email-first track. Those services block or strip tracking images, so their readers look dead when they are not: only {{priv_engaged_pct}} of CT's {{priv_active}} subscribers there show any open or click, against {{ever_pct}} for the list.
5. **Anything that sends email goes out in batches**, and nothing goes out between Dec 20 and Jan 3 (beehiiv itself warns that holiday open rates run low).
6. **Paying members are never removed by a rule.** None of the {{paying}} is in a group today; the standing rules in step 3 get the same exemption.

### Step 1: unsubscribe A and B (no email involved)

- **What.** {{a}} + {{b}} = {{now}} people. The list goes from {{active}} to {{after1}}.
- **When.** Any day after you approve. The week of Dec 14 is best: before the next whole-list article and before the year-end appeal.
- **Why no last-chance email for B.** They have ignored {{b_avg}} emails each. One more is not new information, and it is one more low-open send from a domain that cannot afford them. When CT last tried a last-chance flow, in June 2026, its two emails went to {{s1_sent}} and {{s2_sent}} disengaged subscribers and were opened by {{s1_rate}} and {{s2_rate}}. This narrows what I recommended on Nov 9 (one last-chance email for every never-opener): the strict core skips it, everyone else still gets it.
- **Effort.** About ten minutes of clicks for you, after my checks. The exact steps are at the end.

### Step 2: email first, then unsubscribe (from the week of Jan 4, 2027)

- **Who.** D, E and F ({{def}} people) get one last-chance email with a single "keep me subscribed" button. C ({{c}} people) gets two emails five to seven days apart. Anyone who opens or clicks stays. Everyone else is set to Inactive seven days after their last email.
- **How.** Two beehiiv automations (email, wait, check, set Inactive), with each batch enrolled from its segment. Batches of 20,000 to 30,000 a week: D and E first, F the week after, then C in two or three parts. Finished in the second half of February.
- **Stop rule.** A batch that draws more than 1 spam report per 1,000 delivered (beehiiv's count leaves out Gmail), or a visible drop in Gmail opens on the next regular edition, pauses the rest.
- **What to expect.** Little. The Wall Street Journal got under 1% back, Oshinsky sees 2% to 5%, CT's June test was opened by under 2%. At 1% to 5%, between {{stay_low}} and {{stay_high}} people stay and the list ends between {{after2_low}} and {{after2_high}}, before new sign-ups.
- **Copy.** The three emails are written by the email writer and checked against the CT voice guide before anything is loaded. They are not drafted here.

### Step 3: standing rules, so the pile does not grow back

- **Lapsed readers.** An automation on beehiiv's unengaged trigger at 180 days without an open or click: two emails, then Inactive. Tighten toward 120 and then 90 days only once Google Postmaster Tools shows where the domain stands.
- **New sign-ups who never open.** Segment F stays on as the rule (60 days on the list, 15 emails delivered, nothing opened): one email, then Inactive.
- **Undeliverable addresses.** Segment A stays on: whoever lands in it is set Inactive, with no email. Monthly by hand or by automation.
- **A quarterly look** at the six counts, and a named owner. The June 2026 sunset flow was switched off after 8 days and nobody wrote down why.

## What will change in the numbers

<div class="numbers" markdown="1">

| | Today | After step 1 | After step 2 |
|---|---|---|---|
| Clearer Thinking active subscribers | {{active}} | {{after1}} | {{after2_low}} to {{after2_high}} |
| Workspace total, against the {{ws_limit}} limit | {{ws_total}} | {{ws_after1}} | about {{ws_after2}} |
| Open rate of a whole-list article (the {{last_date}} edition: {{last_opens}} opens) | {{last_rate}} | about {{rate_without_b}} | about {{rate_without_all}} |
| Unique opens per edition (goal 4) | {{goal_now}} | no change from this | no change from this |

</div>

- **The open-rate rise is arithmetic.** The same {{last_opens}} opens are divided by fewer recipients. Any real gain would have to come from Gmail placing CT's mail better, which no one can promise or put a number on. beehiiv says such changes take 7 to 14 days to show.
- **The dashboard and the Friday letter will show a drop of about {{now}} in one week**, and beehiiv will log it as unsubscribes. I will annotate both so it is not read as churn.
- **Sponsors.** The price sheet sells opens, so it does not change. Anything that quotes list size should be checked first. beehiiv's public description said "Join over 300,000 subscribers" on Nov 6, which stays true.

## The options, scored

### 1. Unsubscribe the addresses beehiiv already refuses to mail (group A)

- **What it is.** {{a}} Active subscribers are on beehiiv's permanent suppression list. beehiiv drops them from every send at send time but keeps counting them as subscribers.
- **In plain terms.** These mailboxes bounced hard or were rejected by the mailbox provider. They get nothing from CT today.
- **For.** No reach is lost, because nothing reaches them now. It makes the subscriber number honest and frees {{a}} places under the workspace limit.
- **Against.** It does nothing for deliverability, since they are already not mailed. {{a_opened_once}} of them were real readers once (lifetime open rate {{a_open_rate}}); if such an address comes back to life, nothing re-adds it.
- **Score: 9/10.**

### 2. Unsubscribe the never-opened core (group B)

- **What it is.** {{b}} people: 12 months or more on the list, 20 or more emails delivered, no open, no click, none of 14 signs of life on the record, not suppressed. No email first.
- **For.** It is the strongest evidence the account can give: {{b_delivered}} emails delivered to this group and not one opened. Google tells bulk senders to consider unsubscribing exactly these people, and beehiiv calls pruning them "critical, even without bounce signals". They are also the addresses most likely to be abandoned mailboxes.
- **Against.** An open is only recorded when images load, so a reader whose mail service blocks images looks the same as a dead address. The plan holds back the up to {{priv_core}} it can identify, but company mail filters that do the same cannot be listed. Skipping the last-chance email departs from my Nov 9 advice. The headline list number falls by {{b_pct}} in one click.
- **Score: 9/10.**

### 3. Standing rules so the pile does not grow back (step 3)

- **What it is.** Three automations: lapsed readers at 180 days (two emails, then Inactive), new sign-ups who open none of their first 15 emails in 60 days (one email, then Inactive), and undeliverable addresses (Inactive, no email).
- **In plain terms.** A one-off cleanup lasts a few months. The {{never_too_new}} never-openers who are too new to judge today are next year's group B unless a rule catches them as they cross the line.
- **For.** Every newsletter in the research that describes its practice removes continuously, and beehiiv's own advice is to clean every 1 to 3 months. Once built it costs nothing.
- **Against.** It sends a trickle of low-open email every week from a domain whose Gmail standing is already damaged. Someone has to own it. beehiiv's trigger cannot tell an automatic Apple Mail open from a human one, so some dead Apple addresses will pass forever.
- **Score: 8/10.**

### 4. Keep the email-first groups out of regular sends until their email goes out

- **What it is.** From the next send until January, add segments C, D, E and F as exclusions on every regular edition. After step 1 that makes each whole-list send about {{send_cut_pct}} smaller.
- **In plain terms.** They stay subscribed and nothing on their record changes. They just stop receiving newsletters they have not opened in six months, or ever, until the January email asks whether they want to stay.
- **For.** By definition none of these {{email_first}} people has opened or clicked anything in 180 days (C) or ever (D, E, F), so the opens given up are close to zero. It matches beehiiv's Gmail guidance (mail only people who engaged in the last 3 to 6 months), it covers the year-end appeal, and removing the exclusion undoes it.
- **Against.** It must be remembered on every post, and none of the 23 posts audited on Nov 6 used an exclusion segment. Whoever moved articles back to the whole list on Oct 16 had a reason I have not seen. Excluded people cannot drift back by themselves, so this only makes sense if the January emails really go out.
- **Score: 8/10.**

### 5. Win back, then unsubscribe, the lapsed readers (group C)

- **What it is.** Two emails, five to seven days apart, to the {{c}} people who once opened and have been silent for 180 days or more. Whoever opens or clicks stays; the rest become Inactive.
- **For.** These are the only people in the plan who ever read CT, so they have earned a question before removal. Six months is the patient end of the ranges beehiiv (3 to 6 months) and Oshinsky (4 to 6 months for a weekly sender) give. Winning one back costs nothing, against about $3 to buy a new subscriber with ads.
- **Against.** Expect 1% to 5% to return. It means up to {{c_two}} emails that almost nobody opens, sent from a domain Gmail already distrusts, which is why they go out in batches with a stop rule. If Gmail has been hiding CT's mail from some of them, the win-back email will be hidden too.
- **Score: 7/10.**

### 6. One last-chance email for the newer and "sign of life" never-openers (groups D, E and F)

- **What it is.** One email with a single "keep me subscribed" button to {{def}} people, then Inactive after seven days without an open or click.
- **For.** D has a reason to exist on the list (a tool used, a purchase), E and F have had less time than B, and all three may include readers whose opens are invisible. One email settles it cheaply, and a click is counted even when images are blocked.
- **Against.** The honest forecast is that almost all of them are removed anyway, so for E in particular (6 to 12 months, {{e_avg}} unopened emails) the email mostly buys a clear conscience. It delays their removal by a month.
- **Score: 7/10.**

### 7. Finish the disposable-address cleanup beehiiv flagged in February

- **What it is.** On Feb 19 beehiiv itself created a segment of 772 "Subscribers using disposable/throwaway domains" with the note "We recommend using the segment actions below to unsubscribe them from your list". By the Nov 6 audit nothing had been done; those addresses had received 9,121 emails and produced 12 opens. The audit also found eight look-alike domains (about 900 to 1,600 addresses) with zero opens.
- **For.** beehiiv asked for it, the evidence is clear, and it is one click.
- **Against.** It is small, the figures are five weeks old and not rechecked, and the eight domains need a human look before anyone acts on them. Many of these addresses will already be inside group B.
- **Score: 6/10.**

### 8. Run the rest of the list through a verification service

- **What it is.** Upload the addresses to a checker such as NeverBounce or ZeroBounce, which tests whether each mailbox exists and flags known bad ones.
- **In plain terms.** A service knocks on every mailbox door and reports which ones do not answer.
- **For.** It finds dead mailboxes before they bounce, and beehiiv suggests a cleaning service before a large list is migrated.
- **Against.** It means handing the whole subscriber list to an outside company, which is a privacy decision for Spencer. It costs money (I have no verified price). beehiiv already suppresses whatever bounces. And it cannot see the commonest problem here, mailboxes that still accept mail nobody reads, which only engagement rules catch.
- **Score: 4/10.**

### 9. Apply beehiiv's stock 90-day rule to the whole list now

- **What it is.** Switch on the stock re-engagement template for everyone with no open or click in 90 days: {{silent_90}} people.
- **For.** It is the platform's default and one setup.
- **Against.** It puts {{silent_90_pct}} of the list in a removal flow at once, including people Gmail may be hiding CT's mail from and newer sign-ups with a handful of emails. It is a 300,000-address win-back blast from a damaged domain. Step 3 gets to the same rule in stages.
- **Score: 3/10.**

### 10. Delete instead of unsubscribe

- **What it is.** Use Delete on the same segments, as beehiiv's automation article suggests.
- **For.** The cleanest end state if a platform bills for every stored record.
- **Against.** beehiiv does not: the limit counts active subscribers only. Delete is the one step that cannot be undone, it erases tool and purchase history, and a deleted address can be imported again by accident, while an Inactive one is skipped by imports.
- **Score: 2/10.**

## Decisions I need from you

1. **Step 1.** Unsubscribe A and B? I recommend yes, in the week of Dec 14.
2. **The hold tag.** May I add a tag to up to {{tag_max}} records before step 1 (past buyers, and the addresses that hide opens)? It changes nothing they receive.
3. **Option 4.** Exclude C, D, E and F from regular sends until January? It partly reverses the Oct 16 move to whole-list sends, so it is probably Spencer's or Travis's call too.
4. **Step 2.** Shall I have the three emails written for a start in the week of Jan 4? And should E get the email (my recommendation) or go with B now?
5. **Step 3.** Are 180 days, and 60 days with 15 emails, the standing rules you want?
6. **Sign-off.** Who else must agree? The number Spencer and sponsors see will fall by {{now_pct}} overnight.
7. **Billing.** Someone with access to the contract should ask beehiiv how the {{ws_limit}} limit is counted and what each tier costs. The limit was {{ws_limit_nov}} on Nov 6. After step 1 the workspace stands at {{ws_after1}}; removing E as well would bring it to {{ws_after1_e}}.

## How step 1 is done, once you say yes

**My part first**

1. Recalculate segments A and B and compare with today's counts. If either moved by more than 2%, I stop and tell you why.
2. Add the hold tag (testing on one record first), change the rules of B to F to skip tagged people, and read the new counts.
3. Send you the two final numbers.

**Your part (about ten minutes)**

1. Open [app.beehiiv.com/segments](https://app.beehiiv.com/segments) and search for `Cleanup A`.
2. Open it. On the **Overview** tab, check that the subscriber count is the number I sent.
3. Click **Quick Export** and keep the file somewhere private. It contains email addresses.
4. Click the **down arrow next to Quick Export**, choose **Unsubscribe** (not Delete), and confirm.
5. Do steps 1 to 4 again for `Cleanup B`.
6. Tell me it is done.

**My part after**

1. Confirm that the active count fell by the expected amount and that both segments emptied. beehiiv says bulk deletions on very large segments can take time to process, and I expect the same of Unsubscribe.
2. Annotate the dashboard and the advisor's memory.
3. Watch the next two whole-list sends by mailbox provider: opens, bounces, unsubscribes, spam reports.

**If something goes wrong.** A plain re-import will not bring anyone back, because beehiiv's importer skips Inactive addresses. beehiiv's API can reactivate a subscription (`reactivate_existing`, which its reference says "should be used only if the subscriber is knowingly resubscribing"). With the export I could restore a wrongly removed group that way. I have not tested it.

## What I checked and what I did not

**Checked**

- Every count comes from beehiiv's own segment engine, through about 30 temporary segments created and deleted today. Only the six "Cleanup" segments remain.
- The six rules exclude each other, and the totals reconcile: B plus D equals the group they were split from (72,312 against 72,313, counted minutes apart), the never-engaged and lapsed halves of the 365-day group add up exactly (77,518 + 11,192 = 88,710), and the member lists pulled through a different beehiiv endpoint matched the engine's count for every one of the six segments.
- All {{buyers}} Stripe buyer addresses were looked up in beehiiv one by one: {{buyers_in_beehiiv}} are there and {{buyers_active}} are active. Past buyers per group: {{buyers_in_a}} in A, {{buyers_in_b}} in B, {{buyers_in_c}} in C, {{buyers_in_d}} in D, {{buyers_in_e}} in E, {{buyers_in_f}} in F. Of the {{paying}} people paying for a subscription today, {{paying_in_six}} are in any of the six groups: {{paying_engaged}} are active readers, {{paying_never_new}} are active but have not opened yet and fall outside every rule, {{paying_inactive}} are Inactive and {{paying_invalid}} is invalid. Addresses stayed in memory and were not written anywhere.
- beehiiv's rules were read today in five help articles updated between Nov 19 and Nov 30, 2026, and in its developer reference.

**Not checked**

- There is no independent recount of the engagement data itself. The subscriber-by-subscriber walk was stopped at your request because it took too long. The recount and the export in step 1 are the safeguard.
- The click path for Unsubscribe comes from beehiiv's article (updated 2026-11-30). I have not clicked it.
- Whether the Enterprise contract counts all publications toward the limit, what a tier costs, and why the limit rose from {{ws_limit_nov}} to {{ws_limit}}. The timing fits the Dating App publication created on Nov 18, but that is my inference. Its subscribers are probably also on the CT list and so may count twice; not checked.
- The quotes from Google, Yahoo and the newsletter operators come from the Nov 6 research notes and were not fetched again today.
- The figures in option 7 are from the Nov 6 audit.
- Company mail filters that block images cannot be sized.
- Whether beehiiv sends any notice to people who are unsubscribed in bulk. Its article mentions none.

## Sources

- beehiiv help: [Managing your subscribers](https://www.beehiiv.com/support/article/12428610562327-managing-your-subscribers-on-beehiiv), [Re-engagement automation](https://www.beehiiv.com/support/article/16666074781975-how-to-create-an-automation-for-re-engaging-subscribers), [Gmail-specific best practices](https://www.beehiiv.com/support/article/33800492064663-gmail-specific-best-practices-for-email-delivery), [Understanding your Suppression list](https://www.beehiiv.com/support/article/39295580451095-understanding-your-suppression-list), [Plan types and subscriber tiers](https://www.beehiiv.com/support/article/23874462928663-plan-types-and-subscriber-plan-tier-pricing), [Understanding unexpected subscriber count changes](https://www.beehiiv.com/support/article/42699429776279-understanding-unexpected-subscriber-count-changes). Developer reference: [Create subscription](https://developers.beehiiv.com/api-reference/subscriptions/create).
- Earlier CT work: [How big newsletters manage their lists, and 17 recommendations](large_newsletter_list_management_2026-11-09.html) (Nov 9), [Why One Helpful Idea opens fell](ohi_open_rate_drop_2026-11-06.html) (Nov 6), [Why net growth goes negative](net_growth_diagnosis_2026-11-27.html) (Nov 29). Research notes and the Nov 6 account audit: `research_notes/Large newsletter list management/`.
- Numbers: `reports/beehiiv_cleanup_2026-12-11_src/segments.json` (every count and the rule behind it). The Stripe check is `fetch_overlap.py` in the same folder.
