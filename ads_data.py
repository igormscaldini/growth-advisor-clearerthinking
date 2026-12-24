"""Read-only view of the Clearer Thinking Google Ads account, as plain Python values.

Every query the Ads agent (ads_agent.py) asks lives here, so the rules (ads_rules.py) and the
tests never touch the API. Nothing in this file changes the account: mutations are in
ads_actions.py.

Google Ads API v24 facts this file depends on (each verified live):
- `campaign_search_term_view` gives cost, clicks and conversions per search term of a Performance
  Max campaign (about 80% of Search spend is visible).
- `performance_max_placement_view` gives impressions only, never cost or conversions.
- `change_event` allows a 30-day window at most and needs a LIMIT.
- Views about one campaign must SELECT `campaign.id`.
- Conversions are booked on the CLICK date and keep arriving for days: recent days read low.
"""
from __future__ import annotations

import json
import logging
import warnings
from collections import defaultdict
from datetime import date, timedelta

EMAIL_ACTION = "Submitted Email"
MICROS = 1_000_000


_CLIENT: list = []


def _client():
    """One client (one gRPC channel) per process: a new channel per query stalls for minutes on a
    network whose IPv6 route is broken, as Igor's Mac's is."""
    if not _CLIENT:
        warnings.filterwarnings("ignore")
        logging.getLogger("google.ads.googleads").setLevel(logging.ERROR)
        from google_ads_client import CUSTOMER_ID, get_client

        if not CUSTOMER_ID:
            raise SystemExit("GOOGLE_ADS_CUSTOMER_ID not set")
        _CLIENT.extend([get_client(), CUSTOMER_ID])
    return _CLIENT[0], _CLIENT[1]


def rows(query: str) -> list:
    """Every row of a GAQL query as nested dicts, enums as names, unset fields left out."""
    client, customer_id = _client()
    svc = client.get_service("GoogleAdsService")
    out = []
    for batch in svc.search_stream(customer_id=customer_id, query=query):
        for r in batch.results:
            out.append(json.loads(type(r).to_json(
                r, preserving_proto_field_name=True, use_integers_for_enums=False,
                including_default_value_fields=False)))
    return out


def _money(micros) -> float:
    return int(micros or 0) / MICROS


def _metrics(m: dict) -> dict:
    return {"cost": _money(m.get("cost_micros")), "impressions": int(m.get("impressions", 0) or 0),
            "clicks": int(m.get("clicks", 0) or 0), "conversions": float(m.get("conversions", 0) or 0)}


def _add(total: dict, m: dict) -> None:
    for k, v in _metrics(m).items():
        total[k] = total.get(k, 0) + v


# ---------- campaigns ----------

def campaigns(include_paused: bool = True) -> list:
    """Every campaign that is not removed, with its budget."""
    where = "campaign.status != 'REMOVED'" if include_paused else "campaign.status = 'ENABLED'"
    out = []
    for r in rows(f"""
        SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
          campaign.bidding_strategy_type, campaign.primary_status, campaign.primary_status_reasons,
          campaign.geo_target_type_setting.positive_geo_target_type,
          campaign_budget.id, campaign_budget.amount_micros, campaign_budget.explicitly_shared
        FROM campaign WHERE {where}"""):
        c, b = r["campaign"], r.get("campaign_budget", {})
        out.append({
            "id": int(c["id"]), "name": c.get("name", ""), "status": c.get("status", ""),
            "channel": c.get("advertising_channel_type", ""), "bidding": c.get("bidding_strategy_type", ""),
            "primary_status": c.get("primary_status", ""),
            "primary_status_reasons": c.get("primary_status_reasons", []),
            "geo_target_type": (c.get("geo_target_type_setting") or {}).get("positive_geo_target_type", ""),
            "budget_id": int(b["id"]) if b.get("id") else None,
            "budget": _money(b.get("amount_micros")),
            "budget_shared": bool(b.get("explicitly_shared")),
        })
    return out


def daily(campaign_id: int, start: date, end: date) -> dict:
    """{day: {cost, impressions, clicks, conversions}} on the account clock."""
    out = {}
    for r in rows(f"""
        SELECT campaign.id, segments.date, metrics.cost_micros, metrics.impressions, metrics.clicks,
          metrics.conversions
        FROM campaign WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        out[date.fromisoformat(r["segments"]["date"])] = _metrics(r["metrics"])
    return out


def email_conversions_by_day(campaign_id: int, start: date, end: date) -> dict:
    """{day: "Submitted Email" conversions}: the only action that means a sign-up."""
    out = defaultdict(float)
    for r in rows(f"""
        SELECT campaign.id, segments.date, segments.conversion_action_name, metrics.conversions
        FROM campaign WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        if EMAIL_ACTION in r["segments"].get("conversion_action_name", ""):
            out[date.fromisoformat(r["segments"]["date"])] += float(r["metrics"].get("conversions", 0) or 0)
    return dict(out)


def split(campaign_id: int, start: date, end: date, segment: str) -> dict:
    """Totals per value of one segment (`ad_network_type` or `device`)."""
    out = defaultdict(dict)
    for r in rows(f"""
        SELECT campaign.id, segments.{segment}, metrics.cost_micros, metrics.impressions, metrics.clicks,
          metrics.conversions
        FROM campaign WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        _add(out[r["segments"].get(segment, "UNKNOWN")], r["metrics"])
    return dict(out)


_GEO_NAMES: dict = {}


def geo_names(criterion_ids) -> dict:
    """{criterion id: country name} for geo target constants, cached for the run."""
    missing = [int(i) for i in criterion_ids if int(i) not in _GEO_NAMES]
    if missing:
        names = ", ".join(f"'geoTargetConstants/{i}'" for i in missing)
        for r in rows(f"""SELECT geo_target_constant.id, geo_target_constant.name,
                           geo_target_constant.country_code
                           FROM geo_target_constant WHERE geo_target_constant.resource_name IN ({names})"""):
            g = r["geo_target_constant"]
            _GEO_NAMES[int(g["id"])] = g.get("name") or g.get("country_code") or str(g["id"])
    return {int(i): _GEO_NAMES.get(int(i), str(i)) for i in criterion_ids}


_COUNTRY_BY_CODE: dict = {}


def countries_of(place_ids) -> dict:
    """{place id: country id} for the location ids Google writes into a tag ({loc_physical_ms}: a
    city, a region, a postal code or a country). Ids Google does not know are left out."""
    if not _COUNTRY_BY_CODE:
        for r in rows("""SELECT geo_target_constant.id, geo_target_constant.name, geo_target_constant.country_code
                         FROM geo_target_constant WHERE geo_target_constant.target_type = 'Country'"""):
            g = r["geo_target_constant"]
            if g.get("country_code"):
                _COUNTRY_BY_CODE[g["country_code"]] = int(g["id"])
                _GEO_NAMES.setdefault(int(g["id"]), g.get("name") or g["country_code"])
    out, wanted = {}, sorted({int(i) for i in place_ids})
    for i in range(0, len(wanted), 400):
        names = ", ".join(f"'geoTargetConstants/{x}'" for x in wanted[i:i + 400])
        for r in rows(f"""SELECT geo_target_constant.id, geo_target_constant.country_code
                          FROM geo_target_constant WHERE geo_target_constant.resource_name IN ({names})"""):
            g = r["geo_target_constant"]
            if g.get("country_code") in _COUNTRY_BY_CODE:
                out[int(g["id"])] = _COUNTRY_BY_CODE[g["country_code"]]
    return out


def tag_fill(campaign_id: int, start: date, end: date, sep: str = "__") -> dict:
    """How many of the campaign's clicks landed on a URL whose utm_campaign carries a location id
    filled in by Google: {"clicks", "with_place"}. The check that a tag written with {loc_physical_ms}
    is really being filled."""
    clicks = filled = 0
    for r in rows(f"""
        SELECT campaign.id, expanded_landing_page_view.expanded_final_url, metrics.clicks
        FROM expanded_landing_page_view WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        n = int(r["metrics"].get("clicks", 0))
        url = r["expanded_landing_page_view"].get("expanded_final_url", "")
        value = url.split("utm_campaign=")[1].split("&")[0] if "utm_campaign=" in url else ""
        parts = value.split(sep)
        clicks += n
        filled += n if len(parts) > 1 and parts[1].isdigit() else 0
    return {"clicks": clicks, "with_place": filled}


def by_country(campaign_id: int, start: date, end: date) -> list:
    """Spend per country of the viewer, largest first: [{id, name, cost, clicks, conversions}]."""
    totals = defaultdict(dict)
    for r in rows(f"""
        SELECT campaign.id, user_location_view.country_criterion_id, metrics.cost_micros,
          metrics.impressions, metrics.clicks, metrics.conversions
        FROM user_location_view WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        _add(totals[int(r["user_location_view"]["country_criterion_id"])], r["metrics"])
    names = geo_names(totals.keys())
    out = [{"id": k, "name": names[k], **v} for k, v in totals.items()]
    return sorted(out, key=lambda x: -x["cost"])


def criteria(campaign_id: int) -> dict:
    """The campaign's targeting as the agent needs it: location ids (positive and negative), negative
    keywords, excluded audiences."""
    out = {"locations": [], "location_targets": [], "excluded_locations": [], "negative_keywords": [],
           "excluded_user_lists": []}
    for r in rows(f"""
        SELECT campaign.id, campaign_criterion.criterion_id, campaign_criterion.type,
          campaign_criterion.negative, campaign_criterion.status, campaign_criterion.keyword.text,
          campaign_criterion.keyword.match_type, campaign_criterion.location.geo_target_constant,
          campaign_criterion.user_list.user_list, campaign_criterion.resource_name
        FROM campaign_criterion WHERE campaign.id = {campaign_id}
          AND campaign_criterion.status != 'REMOVED'"""):
        c = r["campaign_criterion"]
        kind, negative = c.get("type_") or c.get("type"), bool(c.get("negative"))
        if kind == "LOCATION":
            geo_id = int(c["location"]["geo_target_constant"].split("/")[-1])
            out["excluded_locations" if negative else "locations"].append(geo_id)
            if not negative:
                out["location_targets"].append({"geo": geo_id, "resource_name": c["resource_name"]})
        elif kind == "KEYWORD" and negative:
            out["negative_keywords"].append({
                "text": c["keyword"]["text"], "match_type": c["keyword"].get("match_type", ""),
                "criterion_id": int(c["criterion_id"]), "resource_name": c["resource_name"]})
        elif kind == "USER_LIST" and negative:
            out["excluded_user_lists"].append(c["user_list"]["user_list"])
    return out


# ---------- what the campaign showed on ----------

def search_terms(campaign_id: int, start: date, end: date) -> list:
    """[{term, cost, clicks, impressions, conversions}], costliest first."""
    totals = defaultdict(dict)
    for r in rows(f"""
        SELECT campaign.id, campaign_search_term_view.search_term, metrics.cost_micros, metrics.clicks,
          metrics.impressions, metrics.conversions
        FROM campaign_search_term_view WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        _add(totals[r["campaign_search_term_view"]["search_term"]], r["metrics"])
    return sorted(({"term": t, **m} for t, m in totals.items()), key=lambda x: -x["cost"])


def placements(campaign_id: int, start: date, end: date, limit: int = 200) -> list:
    """[{name, type, url, placement, impressions}], most shown first. Impressions only: the API has
    no cost or conversions per Performance Max placement."""
    out = []
    for r in rows(f"""
        SELECT campaign.id, performance_max_placement_view.display_name,
          performance_max_placement_view.placement, performance_max_placement_view.placement_type,
          performance_max_placement_view.target_url, metrics.impressions
        FROM performance_max_placement_view WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'
        ORDER BY metrics.impressions DESC LIMIT {limit}"""):
        v = r["performance_max_placement_view"]
        out.append({"name": v.get("display_name", ""), "type": v.get("placement_type", ""),
                    "url": v.get("target_url", ""), "placement": v.get("placement", ""),
                    "impressions": int(r["metrics"].get("impressions", 0) or 0)})
    return out


def account_exclusions() -> list:
    """Account-level negative criteria (they apply to Performance Max): [{id, type, value}]."""
    out = []
    for r in rows("""
        SELECT customer_negative_criterion.id, customer_negative_criterion.type,
          customer_negative_criterion.placement.url, customer_negative_criterion.youtube_channel.channel_id,
          customer_negative_criterion.youtube_video.video_id,
          customer_negative_criterion.mobile_application.app_id,
          customer_negative_criterion.resource_name
        FROM customer_negative_criterion"""):
        c = r["customer_negative_criterion"]
        value = ((c.get("placement") or {}).get("url") or (c.get("youtube_channel") or {}).get("channel_id")
                 or (c.get("youtube_video") or {}).get("video_id")
                 or (c.get("mobile_application") or {}).get("app_id") or "")
        out.append({"id": int(c["id"]), "type": c.get("type_") or c.get("type", ""), "value": value,
                    "resource_name": c["resource_name"]})
    return out


# ---------- assets ----------

def asset_groups(campaign_id: int) -> list:
    out = []
    for r in rows(f"""
        SELECT campaign.id, asset_group.id, asset_group.name, asset_group.status,
          asset_group.primary_status, asset_group.primary_status_reasons, asset_group.ad_strength,
          asset_group.final_urls
        FROM asset_group WHERE campaign.id = {campaign_id} AND asset_group.status = 'ENABLED'"""):
        g = r["asset_group"]
        out.append({"id": int(g["id"]), "name": g.get("name", ""), "ad_strength": g.get("ad_strength", ""),
                    "primary_status": g.get("primary_status", ""),
                    "primary_status_reasons": g.get("primary_status_reasons", []),
                    "final_urls": g.get("final_urls", [])})
    return out


def assets(campaign_id: int, start: date, end: date) -> list:
    """Every linked asset of the campaign's enabled asset groups with its numbers over [start, end]:
    [{asset_group_id, asset_id, field_type, status, text, approval, impressions, clicks, cost,
    conversions, resource_name}]."""
    table = {}
    for r in rows(f"""
        SELECT campaign.id, asset_group.id, asset.id, asset.text_asset.text, asset.name,
          asset_group_asset.field_type, asset_group_asset.status, asset_group_asset.source,
          asset_group_asset.policy_summary.approval_status, asset_group_asset.resource_name
        FROM asset_group_asset WHERE campaign.id = {campaign_id}
          AND asset_group.status = 'ENABLED' AND asset_group_asset.status != 'REMOVED'"""):
        link, a = r["asset_group_asset"], r["asset"]
        key = (int(r["asset_group"]["id"]), int(a["id"]), link.get("field_type", ""))
        table[key] = {
            "asset_group_id": key[0], "asset_id": key[1], "field_type": key[2],
            "status": link.get("status", ""), "source": link.get("source", ""),
            "text": (a.get("text_asset") or {}).get("text") or "", "name": a.get("name", ""),
            "approval": (link.get("policy_summary") or {}).get("approval_status", ""),
            "resource_name": link["resource_name"],
            "impressions": 0, "clicks": 0, "cost": 0.0, "conversions": 0.0}
    for r in rows(f"""
        SELECT campaign.id, asset_group.id, asset.id, asset_group_asset.field_type, metrics.impressions,
          metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM asset_group_asset WHERE campaign.id = {campaign_id}
          AND segments.date BETWEEN '{start}' AND '{end}'"""):
        key = (int(r["asset_group"]["id"]), int(r["asset"]["id"]), r["asset_group_asset"].get("field_type", ""))
        if key in table:
            _add(table[key], r["metrics"])
    return list(table.values())


# ---------- who changed what ----------

def change_events(start: date, end: date, limit: int = 500) -> list:
    """Account changes, newest first: [{when, client, resource_type, operation, fields, campaign,
    user}]. `client` tells the Google Ads website from the API; the window is capped at 30 days."""
    start = max(start, end - timedelta(days=29))
    out = []
    for r in rows(f"""
        SELECT change_event.change_date_time, change_event.user_email, change_event.client_type,
          change_event.change_resource_type, change_event.resource_change_operation,
          change_event.changed_fields, change_event.change_resource_name, campaign.id, campaign.name
        FROM change_event
        WHERE change_event.change_date_time >= '{start} 00:00:00'
          AND change_event.change_date_time <= '{end} 23:59:59'
        ORDER BY change_event.change_date_time DESC LIMIT {limit}"""):
        e = r["change_event"]
        out.append({
            "when": e.get("change_date_time", "")[:19], "client": e.get("client_type", ""),
            "resource_type": e.get("change_resource_type", ""),
            "operation": e.get("resource_change_operation", ""),
            "fields": e.get("changed_fields", ""), "resource_name": e.get("change_resource_name", ""),
            "campaign_id": int(r["campaign"]["id"]) if r.get("campaign", {}).get("id") else None,
            "campaign": r.get("campaign", {}).get("name", ""), "user": e.get("user_email", "")})
    return out
