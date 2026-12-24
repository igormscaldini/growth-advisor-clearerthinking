"""Everything the Google Ads agent is allowed to change, and every limit on it.

The limits live HERE, in code, not in a prompt: the model that reads search terms or writes a
headline only proposes; `validate` decides, and nothing reaches the account without passing it.
Eight kinds of change exist (ACTION_TYPES). Each one is small, undoable with `undo`, and written to
the ledger (encrypted, advisor_memory/ads/) with the reason and the evidence, which is also what the
email report is built from.

Igor's two hard rules (2026-12-24: "apply all the suggestions necessary, without my approval"): never
more than ads_config.TOTAL_DAILY_BUDGET_CAP a day in daily budgets across the whole account, and every
change is emailed to him with its reason. The first is enforced here (`_validate_budget`), the second
in ads_agent (a change stays marked unreported until an email that names it went out).

What the agent can never do, because no action exists for it: create or delete a campaign, change
languages, bidding, conversion goals or audiences, touch a campaign that is not listed in
ads_config.CAMPAIGNS, upload anyone's email address. Countries are its own decision since that day,
inside two lists Igor can edit: a country is only ever added from a campaign's `countries` (the proven
ones) or `candidate_countries` (the ones it may put on test), and the last country is never removed.

    validate(action, state, ledger, today) -> (ok, why)      pure, no network
    apply(action, dry_run) -> {"ok", "resource_name", "error"}  dry_run = Google validates, nothing changes
    undo(entry, dry_run) -> same shape
"""
from __future__ import annotations

import importlib.util
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import ads_cohorts
import ads_config

ROOT = Path(__file__).parent
LEDGER_FILE = ROOT / "advisor_memory" / "ads" / "ledger.json.enc"

NEGATIVE, PLACEMENT, BUDGET, PAUSE_CAMPAIGN, PAUSE_ASSET, TEXT_ASSET, LOCATIONS, TRACKING = (
    "add_negative_keyword", "exclude_placement", "set_budget", "pause_campaign", "pause_asset",
    "add_text_asset", "set_locations", "set_tracking_tag")
ACTION_TYPES = (NEGATIVE, PLACEMENT, BUDGET, PAUSE_CAMPAIGN, PAUSE_ASSET, TEXT_ASSET, LOCATIONS, TRACKING)
LEVER_OF = {NEGATIVE: "negative_keywords", PLACEMENT: "placement_exclusions", BUDGET: "budgets",
            PAUSE_CAMPAIGN: "emergency_pause", PAUSE_ASSET: "pause_assets", TEXT_ASSET: "new_text_assets",
            LOCATIONS: "locations", TRACKING: "tracking_tag"}

# Why a campaign's countries change (params["rule"] of a LOCATIONS change; an entry without one is
# LOC_CONFIG). LOC_CONFIG: the list in ads_config.py, applied once. LOC_RESTRICT: back to that list
# because the subscribers fail the quality floor. LOC_DROP: one country whose own subscribers fail.
# LOC_CROWDED: one country on test that takes too much of the spend before it can be judged.
# LOC_TEST: candidate countries added, to be judged on who opens.
LOC_CONFIG, LOC_RESTRICT, LOC_DROP, LOC_CROWDED, LOC_TEST = "config", "restrict", "drop", "crowded", "test"
LOCATION_RULES = (LOC_CONFIG, LOC_RESTRICT, LOC_DROP, LOC_CROWDED, LOC_TEST)
BUDGET_CAP_RULE = "cap"      # params["rule"] of a budget cut that exists only to respect the daily cap
TAG_REVERT = "revert"        # params["rule"] of a tracking change that puts the old URL back
# What Google fills in for each click, by the part of the tag it becomes (ads_cohorts.TAG_FIELDS).
# All three are on Google's list of ValueTrack parameters Performance Max supports (help answer
# 6305348, read 2026-12-24); {network}, {placement} and {creative} are not, so they are not used.
VALUETRACK = {"geo": "{loc_physical_ms}", "device": "{device}", "asset_group": "{assetgroupid}"}

LIMITS = {
    # negative keywords
    "negatives_per_week": 10,            # new ones per campaign in any 7 days
    "negatives_total": 100,              # per campaign, the agent's own ceiling
    "negative_max_words": 10,
    "negative_max_chars": 80,
    "negative_max_blocked_conversions": 0.02,  # of the campaign's search-term conversions (30 days)
    # placement exclusions (account level)
    "placements_per_week": 25,
    # budgets
    "budget_max_step": 0.20,             # of the current daily budget, up or down
    "budget_min": 5.0,                   # dollars a day
    "budget_days_between_changes": 14,   # per campaign: Google says judge over two weeks
    # campaign pauses
    "campaign_pauses_per_day": 1,
    # countries
    "country_restrict_days": 28,         # between two cuts back to the proven list, per campaign
    "country_changes_per_28_days": 2,    # single countries dropped or tests started, per campaign
    "country_tests_at_once": 2,          # candidate countries added by one test
    # tracking tag
    "tracking_days_between_changes": 90,  # per asset group: the tag is plumbing, not something to tune
    # assets
    "asset_pauses_per_30_days": 4,       # per campaign
    "text_assets_per_30_days": 3,        # per campaign
}
# Fewest enabled assets a pause may leave behind, and the most an addition may reach. Types that are
# not listed (logos, business name, videos, call to action) are never paused by the agent.
ASSET_MIN = {"HEADLINE": 5, "LONG_HEADLINE": 2, "DESCRIPTION": 3, "MARKETING_IMAGE": 3,
             "SQUARE_MARKETING_IMAGE": 3, "PORTRAIT_MARKETING_IMAGE": 1}
TEXT_MAX_COUNT = {"HEADLINE": 15, "LONG_HEADLINE": 5, "DESCRIPTION": 5}
TEXT_MAX_CHARS = {"HEADLINE": 30, "LONG_HEADLINE": 90, "DESCRIPTION": 90}
MATCH_TYPES = ("PHRASE", "EXACT")
PLACEMENT_KINDS = {
    "youtube_video": re.compile(r"^[A-Za-z0-9_-]{11}$"),
    "youtube_channel": re.compile(r"^UC[A-Za-z0-9_-]{22}$"),
    "website": re.compile(r"^(?!-)[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$"),
    "mobile_app": re.compile(r"^[12]-[A-Za-z0-9._]+$"),   # 1-<iOS id> or 2-<Android package>
}
# Never excluded: Google's own surfaces and sites whose exclusion would switch off a whole network.
PROTECTED_SITES = ("youtube.com", "google.com", "gmail.com", "mail.google.com", "clearerthinking.org")
BRAND_RE = re.compile(ads_config.BRAND_PATTERN, re.I)

_lint_spec = importlib.util.spec_from_file_location(
    "ct_copy_lint", ROOT / ".claude" / "skills" / "ct-writer" / "scripts" / "copy_lint.py")
copy_lint = importlib.util.module_from_spec(_lint_spec)
import sys as _sys  # noqa: E402  (dataclasses needs the module registered before it is executed)
_sys.modules["ct_copy_lint"] = copy_lint
_lint_spec.loader.exec_module(copy_lint)


# ---------- small pure helpers ----------

def words(text: str) -> list:
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def blocks(negative: str, match_type: str, term: str) -> bool:
    """Would this negative keyword stop this search? Negative EXACT blocks only the same words in the
    same order; negative PHRASE blocks any search that contains them in order, side by side.
    (Google's negatives do not match close variants, so plain word comparison is the real rule.)"""
    neg, t = words(negative), words(term)
    if not neg:
        return False
    if match_type == "EXACT":
        return neg == t
    return any(t[i:i + len(neg)] == neg for i in range(len(t) - len(neg) + 1))


def is_brand(term: str) -> bool:
    return bool(BRAND_RE.search(term or ""))


def blocked_conversion_share(negative: str, match_type: str, terms: list) -> float:
    """Share of the campaign's search-term conversions that came from NON-brand searches this
    negative would have stopped."""
    total = sum(t.get("conversions", 0) for t in terms)
    if total <= 0:
        return 0.0
    hit = sum(t.get("conversions", 0) for t in terms
              if not is_brand(t["term"]) and blocks(negative, match_type, t["term"]))
    return hit / total


def _when(entry: dict) -> date:
    return datetime.fromisoformat(entry["when"]).date()


def recent(ledger: list, kind: str, today: date, days: int, campaign_id: int | None = None) -> list:
    """Applied, not undone ledger entries of one kind in the last `days` days."""
    since = today - timedelta(days=days - 1)
    return [e for e in ledger
            if e["type"] == kind and not e.get("undone") and _when(e) >= since
            and (campaign_id is None or e["params"].get("campaign_id") == campaign_id)]


def enabled_count(assets: list, asset_group_id: int, field_type: str) -> int:
    return sum(1 for a in assets if a["asset_group_id"] == asset_group_id
               and a["field_type"] == field_type and a["status"] == "ENABLED")


def lint_findings(text: str) -> list:
    """House-rule and generic-copy findings for one line of ad text (the ct-writer skill's lint)."""
    return [f"{f.id}: {f.text}" for f in copy_lint.lint(text)]


# ---------- validation ----------

def validate(action: dict, state: dict, ledger: list, today: date, levers: dict | None = None,
             managed: dict | None = None, budget_cap: float | None = None) -> tuple:
    """(True, "") when the action is inside every limit, else (False, the reason).

    `state` is what the account looks like now (built by ads_agent.account_state):
      campaigns {id: {status, budget, budget_id, budget_shared}}, negatives {id: [{text, match_type}]},
      search_terms {id: [{term, conversions, ...}]}, exclusions [{type, value}], assets {id: [...]},
      locations {id: [{geo, resource_name}]}.
    """
    levers = ads_config.LEVERS if levers is None else levers
    managed = ads_config.CAMPAIGNS if managed is None else managed
    budget_cap = ads_config.TOTAL_DAILY_BUDGET_CAP if budget_cap is None else budget_cap
    kind, p = action.get("type"), action.get("params") or {}
    if kind not in ACTION_TYPES:
        return False, f"unknown kind of change: {kind}"
    if not levers.get(LEVER_OF[kind]):
        return False, f"{LEVER_OF[kind]} is switched off in ads_config.LEVERS"
    if not (action.get("reason") or "").strip():
        return False, "no reason given"

    if kind == PLACEMENT:
        return _validate_placement(p, state, ledger, today)

    campaign_id = p.get("campaign_id")
    if campaign_id not in managed:
        return False, f"campaign {campaign_id} is not in ads_config.CAMPAIGNS"
    campaign = state["campaigns"].get(campaign_id)
    if not campaign:
        return False, f"campaign {campaign_id} was not found in the account"

    if kind == NEGATIVE:
        return _validate_negative(p, state, ledger, today, campaign_id)
    if kind == BUDGET:
        return _validate_budget(p, state, ledger, today, campaign_id, campaign, managed, budget_cap)
    if kind == PAUSE_CAMPAIGN:
        if campaign["status"] != "ENABLED":
            return False, "the campaign is not enabled"
        if p.get("rule") not in ("no_signups",):
            return False, "a campaign is only paused by the no-sign-ups rule"
        if len(recent(ledger, PAUSE_CAMPAIGN, today, 1)) >= LIMITS["campaign_pauses_per_day"]:
            return False, "a campaign was already paused today"
        return True, ""
    if kind == PAUSE_ASSET:
        return _validate_pause_asset(p, state, ledger, today, campaign_id)
    if kind == LOCATIONS:
        return _validate_locations(p, state, ledger, today, campaign_id, managed, levers)
    if kind == TRACKING:
        return _validate_tracking(p, state, ledger, today, campaign_id, managed)
    return _validate_text_asset(p, state, ledger, today, campaign_id)


def _validate_negative(p, state, ledger, today, campaign_id) -> tuple:
    text, match_type = " ".join((p.get("text") or "").split()), p.get("match_type")
    if match_type not in MATCH_TYPES:
        return False, "negative keywords are PHRASE or EXACT only, never broad"
    toks = words(text)
    if not toks or len(toks) > LIMITS["negative_max_words"] or len(text) > LIMITS["negative_max_chars"]:
        return False, "the negative keyword is empty or too long"
    if re.search(r"[^\w\s'.&-]", text):
        return False, "the negative keyword holds characters Google does not accept"
    if len(toks) == 1 and len(toks[0]) < 3:
        return False, "a one-word negative needs at least three letters"
    existing = state["negatives"].get(campaign_id, [])
    if any(words(n["text"]) == toks and n["match_type"] == match_type for n in existing):
        return False, "that negative keyword is already on the campaign"
    if any(n["match_type"] == "PHRASE" and blocks(n["text"], "PHRASE", text) for n in existing):
        return False, "an existing phrase negative already covers it"
    if len(existing) >= LIMITS["negatives_total"]:
        return False, f"the campaign already has {len(existing)} negative keywords"
    if len(recent(ledger, NEGATIVE, today, 7, campaign_id)) >= LIMITS["negatives_per_week"]:
        return False, f"{LIMITS['negatives_per_week']} negative keywords were already added this week"
    share = blocked_conversion_share(text, match_type, state["search_terms"].get(campaign_id, []))
    if share > LIMITS["negative_max_blocked_conversions"]:
        return False, (f"it would block searches that brought {share:.1%} of the campaign's sign-ups "
                       f"(limit {LIMITS['negative_max_blocked_conversions']:.0%})")
    return True, ""


def _validate_placement(p, state, ledger, today) -> tuple:
    kind, value = p.get("kind"), (p.get("value") or "").strip()
    pattern = PLACEMENT_KINDS.get(kind)
    if not pattern:
        return False, f"unknown placement kind: {kind}"
    if kind == "website":
        value = re.sub(r"^https?://", "", value.lower()).strip("/")
        host = value.split("/")[0]
        if any(host == s or host.endswith("." + s) for s in PROTECTED_SITES):
            return False, f"{host} is never excluded"
    if not pattern.match(value):
        return False, f"{value!r} is not a valid {kind}"
    if any(e["value"] == value for e in state["exclusions"]):
        return False, "that placement is already excluded"
    if len(recent(ledger, PLACEMENT, today, 7)) >= LIMITS["placements_per_week"]:
        return False, f"{LIMITS['placements_per_week']} placements were already excluded this week"
    return True, ""


def _validate_budget(p, state, ledger, today, campaign_id, campaign, managed, budget_cap) -> tuple:
    old, new = campaign["budget"], p.get("new")
    if campaign.get("budget_shared") or not campaign.get("budget_id"):
        return False, "the campaign uses a shared budget, which the agent leaves alone"
    if campaign["status"] != "ENABLED":
        return False, "the campaign is not enabled"
    if not isinstance(new, (int, float)) or new <= 0:
        return False, "the new budget is not a positive number"
    if abs(old - (p.get("old") if p.get("old") is not None else old)) > 0.005:
        return False, f"the budget is ${old:.2f} now, not the ${p.get('old'):.2f} the change was planned on"
    if new < LIMITS["budget_min"] - 1e-9:
        return False, f"a budget cannot go under ${LIMITS['budget_min']:.0f} a day"
    if abs(new - old) < 0.005:
        return False, "the budget would not change"
    # The cap is a hard rule and counts every enabled campaign of the account, listed here or not.
    total = sum(c["budget"] for cid, c in state["campaigns"].items()
                if c["status"] == "ENABLED" and cid != campaign_id) + new
    if p.get("rule") == BUDGET_CAP_RULE:   # a cut that exists to respect the cap: no step, no waiting
        if new > old:
            return False, "the cap rule only lowers a budget"
        if total + old - new <= budget_cap + 0.005:
            return False, "the account is inside the cap already"
        return True, ""
    if abs(new - old) / old > LIMITS["budget_max_step"] + 1e-9:
        return False, f"a budget moves by at most {LIMITS['budget_max_step']:.0%} at a time"
    days = LIMITS["budget_days_between_changes"]
    # Changes that belong to the same plan (one campaign gives, another receives) are checked together,
    # so only earlier days count here.
    earlier = [e for e in recent(ledger, BUDGET, today, days, campaign_id) if _when(e) < today]
    if earlier:
        return False, f"its budget was changed less than {days} days ago"
    if new > old and total > budget_cap + 0.005:
        return False, (f"the account's enabled campaigns would be budgeted at ${total:.2f} a day, above "
                       f"the ${budget_cap:.2f} cap in ads_config.py")
    return True, ""


def _validate_pause_asset(p, state, ledger, today, campaign_id) -> tuple:
    assets = state["assets"].get(campaign_id, [])
    match = [a for a in assets if a["asset_group_id"] == p.get("asset_group_id")
             and a["asset_id"] == p.get("asset_id") and a["field_type"] == p.get("field_type")]
    if not match:
        return False, "that asset is not linked to the campaign"
    asset = match[0]
    if asset["status"] != "ENABLED":
        return False, "the asset is not enabled"
    minimum = ASSET_MIN.get(asset["field_type"])
    if minimum is None:
        return False, f"{asset['field_type']} assets are never paused by the agent"
    left = enabled_count(assets, asset["asset_group_id"], asset["field_type"]) - 1
    if left < minimum:
        return False, f"only {left} {asset['field_type']} assets would be left (minimum {minimum})"
    if len(recent(ledger, PAUSE_ASSET, today, 30, campaign_id)) >= LIMITS["asset_pauses_per_30_days"]:
        return False, f"{LIMITS['asset_pauses_per_30_days']} assets were already paused in the last 30 days"
    return True, ""


def _validate_text_asset(p, state, ledger, today, campaign_id) -> tuple:
    field_type, text = p.get("field_type"), " ".join((p.get("text") or "").split())
    if field_type not in TEXT_MAX_CHARS:
        return False, "only headlines, long headlines and descriptions can be added"
    if not text or len(text) > TEXT_MAX_CHARS[field_type]:
        return False, f"{len(text)} characters; a {field_type} holds 1 to {TEXT_MAX_CHARS[field_type]}"
    if "!" in text and field_type != "DESCRIPTION":
        return False, "Google rejects exclamation marks in headlines"
    if re.search(r"\b[A-Z]{5,}\b", text):
        return False, "no words in capitals"
    findings = lint_findings(text)
    if findings:
        return False, "the copy check found: " + "; ".join(findings)
    assets = [a for a in state["assets"].get(campaign_id, []) if a["asset_group_id"] == p.get("asset_group_id")]
    if not assets:
        return False, "that asset group is not an enabled asset group of the campaign"
    same = [a for a in assets if a["field_type"] == field_type]
    if any(" ".join(a["text"].lower().split()) == text.lower() for a in same):
        return False, "the same text is already in the asset group"
    if enabled_count(assets, p["asset_group_id"], field_type) >= TEXT_MAX_COUNT[field_type]:
        return False, f"the asset group already has {TEXT_MAX_COUNT[field_type]} {field_type} assets"
    if len(recent(ledger, TEXT_ASSET, today, 30, campaign_id)) >= LIMITS["text_assets_per_30_days"]:
        return False, f"{LIMITS['text_assets_per_30_days']} text assets were already added in the last 30 days"
    return True, ""


def location_change(live: list, wanted: list) -> tuple:
    """(geo ids to add, live targets to remove) that turn a campaign's country targets into `wanted`."""
    have = {x["geo"] for x in live}
    add = sorted(g for g in set(wanted) if g not in have)
    remove = sorted((x for x in live if x["geo"] not in set(wanted)), key=lambda x: x["geo"])
    return add, remove


def location_rule(entry: dict) -> str:
    return entry["params"].get("rule") or LOC_CONFIG


def location_changes(ledger: list, campaign_id: int) -> list:
    """The agent's own country changes on one campaign that still stand, oldest first."""
    return [e for e in ledger if e["type"] == LOCATIONS and not e.get("undone")
            and e["params"].get("campaign_id") == campaign_id]


def _validate_locations(p, state, ledger, today, campaign_id, managed, levers) -> tuple:
    """The limits on a country change. The evidence (who opens, who crowds the budget) is the rule's
    business in ads_rules; here is what no rule may ever do: add a country from outside the two lists
    in ads_config.py, empty the list (which means every country), act on a stale picture of the
    campaign, or move faster than a change can be judged."""
    cfg = managed[campaign_id] or {}
    core, candidates = list(cfg.get("countries") or []), list(cfg.get("candidate_countries") or [])
    rule = p.get("rule") or LOC_CONFIG
    if rule not in LOCATION_RULES:
        return False, f"unknown reason for a country change: {rule}"
    add = sorted(p.get("add") or [])
    remove = sorted(x["geo"] for x in p.get("remove") or [])
    if not add and not remove:
        return False, "the countries would not change"
    live = {x["geo"]: x["resource_name"] for x in state.get("locations", {}).get(campaign_id, [])}
    if (any(g in live for g in add) or any(g not in live for g in remove)
            or any(x.get("resource_name") != live.get(x["geo"]) for x in p.get("remove") or [])):
        return False, "the planned change no longer matches the campaign's current targets"
    if any(g not in core and g not in candidates for g in add):
        return False, "a country is only added from the two lists in ads_config.py (countries, candidate_countries)"
    after = (set(live) | set(add)) - set(remove)
    if not after:
        return False, "the campaign would be left with no country, which Google reads as every country"
    past = location_changes(ledger, campaign_id)
    if rule in (LOC_CONFIG, LOC_RESTRICT):
        if not core:
            return False, "ads_config.py lists no countries for this campaign"
        if after != set(core) and not (rule == LOC_RESTRICT and after < set(core)):
            return False, "this change must leave the countries listed in ads_config.py"
        if rule == LOC_CONFIG and past:
            return False, ("the agent already set this campaign's countries; a difference since then is left "
                           "alone unless the subscribers fail the quality floor")
        since = today - timedelta(days=LIMITS["country_restrict_days"] - 1)
        if rule == LOC_RESTRICT and any(location_rule(e) == LOC_RESTRICT and _when(e) >= since for e in past):
            return False, f"the countries were already cut back in the last {LIMITS['country_restrict_days']} days"
        return True, ""
    single = [e for e in past if location_rule(e) in (LOC_DROP, LOC_TEST) and _when(e) >= today - timedelta(days=27)]
    busy = (f"{LIMITS['country_changes_per_28_days']} single-country changes were already made in the last "
            "28 days, and each needs time to be judged")
    if rule in (LOC_DROP, LOC_CROWDED):
        if add or len(remove) != 1:
            return False, "one country is dropped at a time"
        if rule == LOC_DROP and len(single) >= LIMITS["country_changes_per_28_days"]:
            return False, busy
        return True, ""
    if not levers.get("country_tests"):
        return False, "country_tests is switched off in ads_config.LEVERS"
    if remove or any(g not in candidates for g in add):
        return False, "a test only adds countries from candidate_countries"
    if len(add) > LIMITS["country_tests_at_once"]:
        return False, f"a test adds at most {LIMITS['country_tests_at_once']} countries"
    if len(single) >= LIMITS["country_changes_per_28_days"]:
        return False, busy
    return True, ""


def tracking_tag(tag: str) -> str:
    """The utm_campaign value of a campaign's landing URL: its tag, then what Google fills in for
    each click (the place, the device, the asset group), which ads_cohorts.parse_tag reads back."""
    sep = ads_cohorts.TAG_SEP
    return tag + sep + sep.join(VALUETRACK[field] for field in ads_cohorts.TAG_FIELDS)


def tagged_url(url: str, tag: str) -> str | None:
    """`url` with its utm_campaign completed to the campaign's full tag, everything else untouched.
    None when the URL does not carry this campaign's tag in exactly one utm_campaign: the agent
    completes a tag that is there, it never invents one or moves a landing page."""
    head, mark, rest = (url or "").partition("?")
    query, hash_mark, fragment = rest.partition("#")
    pairs = query.split("&") if mark else []
    hits = [i for i, pair in enumerate(pairs) if pair.partition("=")[0] == "utm_campaign"]
    if len(hits) != 1 or pairs[hits[0]].partition("=")[2].split(ads_cohorts.TAG_SEP)[0] != tag:
        return None
    pairs[hits[0]] = "utm_campaign=" + tracking_tag(tag)
    return head + "?" + "&".join(pairs) + hash_mark + fragment


def tracking_changes(ledger: list, asset_group_id: int) -> list:
    return [e for e in ledger if e["type"] == TRACKING and not e.get("undone")
            and e["params"].get("asset_group_id") == asset_group_id]


def _validate_tracking(p, state, ledger, today, campaign_id, managed) -> tuple:
    tag = (managed[campaign_id] or {}).get("tag")
    groups = [g for g in state.get("asset_groups", {}).get(campaign_id, []) if g["id"] == p.get("asset_group_id")]
    if not groups:
        return False, "that asset group is not an enabled asset group of the campaign"
    old, new = p.get("old_url"), p.get("new_url")
    if list(groups[0].get("final_urls") or []) != [old]:
        return False, "the asset group's landing URL is not the one the change was planned on"
    past = tracking_changes(ledger, p["asset_group_id"])
    if p.get("rule") == TAG_REVERT:
        last = past[-1] if past else None
        if (not last or last["params"].get("rule") == TAG_REVERT
                or (last["params"]["new_url"], last["params"]["old_url"]) != (old, new)):
            return False, "there is no tag change of the agent's to take back"
        return True, ""
    if not tag or not new or new == old or new != tagged_url(old, tag):
        return False, "the new URL is not the campaign's own landing URL with its tag completed"
    since = today - timedelta(days=LIMITS["tracking_days_between_changes"] - 1)
    if any(_when(e) >= since for e in past):
        return False, f"this asset group's tag was changed in the last {LIMITS['tracking_days_between_changes']} days"
    return True, ""


# ---------- describing a change (the email is built from these) ----------

def describe(action: dict, managed: dict | None = None) -> str:
    managed = ads_config.CAMPAIGNS if managed is None else managed
    kind, p = action["type"], action["params"]
    name = (managed.get(p.get("campaign_id")) or {}).get("name", str(p.get("campaign_id", "")))
    if kind == NEGATIVE:
        shape = f'"{p["text"]}"' if p["match_type"] == "PHRASE" else f'[{p["text"]}]'
        return f"Blocked the search {shape} ({p['match_type'].lower()} match) on {name}"
    if kind == PLACEMENT:
        label = p.get("label") or p["value"]
        return f"Excluded the {p['kind'].replace('_', ' ')} \"{label}\" for the whole account"
    if kind == BUDGET:
        return f"Daily budget of {name}: ${p['old']:.2f} to ${p['new']:.2f}"
    if kind == PAUSE_CAMPAIGN:
        return f"Paused the campaign {name}"
    if kind == PAUSE_ASSET:
        label = p.get("label") or f"asset {p['asset_id']}"
        return f"Paused the {p['field_type'].replace('_', ' ').lower()} \"{label}\" on {name}"
    if kind == LOCATIONS:
        names = p.get("names") or {}
        said = lambda ids: ", ".join(names.get(str(g), str(g)) for g in ids)  # noqa: E731
        parts = []
        if p.get("add"):
            parts.append(f"now targets {said(p['add'])}")
        if p.get("remove"):
            parts.append(f"no longer targets {said(x['geo'] for x in p['remove'])}")
        return f"Countries of {name}: " + "; ".join(parts)
    if kind == TRACKING:
        if p.get("rule") == TAG_REVERT:
            return f"Tracking tag of {name}: put back as it was"
        return (f"Tracking tag of {name}: each sign-up now records where the click came from, the device "
                "and the asset group")
    return f"Added the {p['field_type'].replace('_', ' ').lower()} \"{p['text']}\" to {name}"


# ---------- the account calls ----------

def _client():
    import ads_data

    return ads_data._client()


def _mask(client, target, paths: list) -> None:
    """Field mask listed by hand: protobuf's helper drops fields set to 0 or False, which turns an
    update into a silent no-op (found 2026-11-12)."""
    from google.protobuf import field_mask_pb2

    client.copy_from(target, field_mask_pb2.FieldMask(paths=paths))


def _run(call) -> dict:
    from google.ads.googleads.errors import GoogleAdsException

    try:
        return {"ok": True, "resource_name": call() or "", "error": ""}
    except GoogleAdsException as e:
        return {"ok": False, "resource_name": "",
                "error": "; ".join(err.message for err in e.failure.errors)[:500]}
    except Exception as e:  # noqa: BLE001 - a failed change is reported, it must not stop the run
        return {"ok": False, "resource_name": "", "error": f"{type(e).__name__}: {e}"[:500]}


def _first_resource(response) -> str:
    return response.results[0].resource_name if response.results else ""


def _campaign_criterion(client, customer_id, *, create=None, remove=None, dry_run) -> str:
    op = client.get_type("CampaignCriterionOperation")
    if remove:
        op.remove = remove
    else:
        c = op.create
        c.campaign = f"customers/{customer_id}/campaigns/{create['campaign_id']}"
        c.negative = True
        c.keyword.text = create["text"]
        c.keyword.match_type = getattr(client.enums.KeywordMatchTypeEnum, create["match_type"])
    request = client.get_type("MutateCampaignCriteriaRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(client.get_service("CampaignCriterionService").mutate_campaign_criteria(request=request))


def _locations(client, customer_id, campaign_id: int, *, add=(), remove=(), dry_run) -> str:
    """Add and remove country targets in ONE request (all or nothing). Returns the resource names of
    the targets it created, joined with ';' (what `undo` needs)."""
    request = client.get_type("MutateCampaignCriteriaRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    for geo in add:
        op = client.get_type("CampaignCriterionOperation")
        op.create.campaign = f"customers/{customer_id}/campaigns/{campaign_id}"
        op.create.location.geo_target_constant = f"geoTargetConstants/{geo}"
        request.operations.append(op)
    for resource_name in remove:
        op = client.get_type("CampaignCriterionOperation")
        op.remove = resource_name
        request.operations.append(op)
    response = client.get_service("CampaignCriterionService").mutate_campaign_criteria(request=request)
    return ";".join(r.resource_name for r in list(response.results)[:len(add)])


def _account_exclusion(client, customer_id, *, create=None, remove=None, dry_run) -> str:
    op = client.get_type("CustomerNegativeCriterionOperation")
    if remove:
        op.remove = remove
    else:
        c, kind, value = op.create, create["kind"], create["value"]
        if kind == "youtube_video":
            c.youtube_video.video_id = value
        elif kind == "youtube_channel":
            c.youtube_channel.channel_id = value
        elif kind == "mobile_app":
            c.mobile_application.app_id = value
        else:
            c.placement.url = value
    request = client.get_type("MutateCustomerNegativeCriteriaRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(
        client.get_service("CustomerNegativeCriterionService").mutate_customer_negative_criteria(request=request))


def _set_budget(client, customer_id, budget_id: int, dollars: float, dry_run) -> str:
    op = client.get_type("CampaignBudgetOperation")
    op.update.resource_name = f"customers/{customer_id}/campaignBudgets/{budget_id}"
    op.update.amount_micros = int(round(dollars * 100)) * 10_000   # whole cents
    _mask(client, op.update_mask, ["amount_micros"])
    request = client.get_type("MutateCampaignBudgetsRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(client.get_service("CampaignBudgetService").mutate_campaign_budgets(request=request))


def _set_campaign_status(client, customer_id, campaign_id: int, status: str, dry_run) -> str:
    op = client.get_type("CampaignOperation")
    op.update.resource_name = f"customers/{customer_id}/campaigns/{campaign_id}"
    op.update.status = getattr(client.enums.CampaignStatusEnum, status)
    _mask(client, op.update_mask, ["status"])
    request = client.get_type("MutateCampaignsRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(client.get_service("CampaignService").mutate_campaigns(request=request))


def _set_final_url(client, customer_id, asset_group_id: int, url: str, dry_run) -> str:
    op = client.get_type("AssetGroupOperation")
    op.update.resource_name = f"customers/{customer_id}/assetGroups/{asset_group_id}"
    op.update.final_urls.append(url)
    _mask(client, op.update_mask, ["final_urls"])
    request = client.get_type("MutateAssetGroupsRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(client.get_service("AssetGroupService").mutate_asset_groups(request=request))


def _asset_link_name(customer_id, asset_group_id, asset_id, field_type) -> str:
    return f"customers/{customer_id}/assetGroupAssets/{asset_group_id}~{asset_id}~{field_type}"


def _asset_link(client, customer_id, resource_name: str, *, status=None, remove=False, dry_run) -> str:
    op = client.get_type("AssetGroupAssetOperation")
    if remove:
        op.remove = resource_name
    else:
        op.update.resource_name = resource_name
        op.update.status = getattr(client.enums.AssetLinkStatusEnum, status)
        _mask(client, op.update_mask, ["status"])
    request = client.get_type("MutateAssetGroupAssetsRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.operations.append(op)
    return _first_resource(
        client.get_service("AssetGroupAssetService").mutate_asset_group_assets(request=request))


def _add_text_asset(client, customer_id, asset_group_id: int, field_type: str, text: str, dry_run) -> str:
    """Create the text asset and link it to the asset group in ONE request, so a failed link never
    leaves an orphan asset behind. Returns the link's resource name."""
    temp = f"customers/{customer_id}/assets/-1"
    make = client.get_type("MutateOperation")
    make.asset_operation.create.resource_name = temp
    make.asset_operation.create.text_asset.text = text
    link = client.get_type("MutateOperation")
    created = link.asset_group_asset_operation.create
    created.asset = temp
    created.asset_group = f"customers/{customer_id}/assetGroups/{asset_group_id}"
    created.field_type = getattr(client.enums.AssetFieldTypeEnum, field_type)
    request = client.get_type("MutateGoogleAdsRequest")
    request.customer_id, request.validate_only = customer_id, dry_run
    request.mutate_operations.extend([make, link])
    response = client.get_service("GoogleAdsService").mutate(request=request)
    for r in response.mutate_operation_responses:
        if r.asset_group_asset_result.resource_name:
            return r.asset_group_asset_result.resource_name
    return ""


def apply(action: dict, dry_run: bool = True) -> dict:
    """Make the change (or, with dry_run, have Google check it and change nothing)."""
    kind, p = action["type"], action["params"]

    def call():
        client, customer_id = _client()
        if kind == NEGATIVE:
            return _campaign_criterion(client, customer_id, create=p, dry_run=dry_run)
        if kind == PLACEMENT:
            return _account_exclusion(client, customer_id, create=p, dry_run=dry_run)
        if kind == BUDGET:
            return _set_budget(client, customer_id, p["budget_id"], p["new"], dry_run)
        if kind == PAUSE_CAMPAIGN:
            return _set_campaign_status(client, customer_id, p["campaign_id"], "PAUSED", dry_run)
        if kind == PAUSE_ASSET:
            name = _asset_link_name(customer_id, p["asset_group_id"], p["asset_id"], p["field_type"])
            return _asset_link(client, customer_id, name, status="PAUSED", dry_run=dry_run)
        if kind == LOCATIONS:
            return _locations(client, customer_id, p["campaign_id"], add=p.get("add") or [],
                              remove=[x["resource_name"] for x in p.get("remove") or []], dry_run=dry_run)
        if kind == TRACKING:
            return _set_final_url(client, customer_id, p["asset_group_id"], p["new_url"], dry_run)
        return _add_text_asset(client, customer_id, p["asset_group_id"], p["field_type"], p["text"], dry_run)

    return _run(call)


def undo(entry: dict, dry_run: bool = True) -> dict:
    """Reverse one ledger entry: remove what it added, restore what it changed."""
    kind, p, made = entry["type"], entry["params"], (entry.get("result") or {}).get("resource_name", "")

    def call():
        client, customer_id = _client()
        if kind == NEGATIVE:
            return _campaign_criterion(client, customer_id, remove=made, dry_run=dry_run)
        if kind == PLACEMENT:
            return _account_exclusion(client, customer_id, remove=made, dry_run=dry_run)
        if kind == BUDGET:
            return _set_budget(client, customer_id, p["budget_id"], p["old"], dry_run)
        if kind == PAUSE_CAMPAIGN:
            return _set_campaign_status(client, customer_id, p["campaign_id"], "ENABLED", dry_run)
        if kind == PAUSE_ASSET:
            name = _asset_link_name(customer_id, p["asset_group_id"], p["asset_id"], p["field_type"])
            return _asset_link(client, customer_id, name, status="ENABLED", dry_run=dry_run)
        if kind == LOCATIONS:   # take away what it added, put back what it removed
            return _locations(client, customer_id, p["campaign_id"], add=[x["geo"] for x in p.get("remove") or []],
                              remove=[r for r in made.split(";") if r], dry_run=dry_run)
        if kind == TRACKING:
            return _set_final_url(client, customer_id, p["asset_group_id"], p["old_url"], dry_run)
        return _asset_link(client, customer_id, made, remove=True, dry_run=dry_run)

    if kind == LOCATIONS and p.get("add") and not made:
        return {"ok": False, "resource_name": "", "error": "the ledger entry has no resource names to remove"}
    if kind in (NEGATIVE, PLACEMENT, TEXT_ASSET) and not made:
        return {"ok": False, "resource_name": "", "error": "the ledger entry has no resource name to remove"}
    return _run(call)


# ---------- the ledger ----------

def load_ledger(path: Path = LEDGER_FILE):
    """What is stored in the encrypted file (ads_agent keeps a book there: every change the agent ever
    made, oldest first, and its runs). Encrypted at rest: the repository is public."""
    import advisor_memory

    if not path.exists():
        return []
    return json.loads(advisor_memory.read_encrypted(path))


def save_ledger(ledger, path: Path = LEDGER_FILE) -> None:
    import advisor_memory

    path.parent.mkdir(parents=True, exist_ok=True)
    advisor_memory.write_encrypted(path, json.dumps(ledger, indent=1))


def new_entry(ledger: list, action: dict, result: dict, run: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    return {"id": (max((e["id"] for e in ledger), default=0) + 1), "when": now.isoformat(timespec="seconds"),
            "run": run, "type": action["type"], "params": action["params"], "reason": action["reason"],
            "evidence": action.get("evidence", ""), "result": {"resource_name": result.get("resource_name", "")},
            "undone": None}
