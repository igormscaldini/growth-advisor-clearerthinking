"""The beehiiv segment rules behind the engaged-reader counts (answer.py turns their sizes into the answer).

An engaged reader of a month: on the list for two months or more at the month's end, and opened at least one
of every four regular editions that were sent to them that month (an open rate of 25% or more).

beehiiv can count "opened this post" per post but cannot add posts up, so the count is built from sets:

    opened 2 or more                 = opened any  -  sum over posts of "opened only this one"
    opened exactly 1, sent 4 or less = counted by how many editions the person was sent

Post ids go in as beehiiv gives them (post_<uuid>); the edition lists are in the ignored data/editions.json.
"""
from __future__ import annotations

MAX_CONDITIONS = 20  # beehiiv's limit per segment


def opened(post: str) -> str:
    return f"post_email_event('{post}') = 'opened'"


def sent(post: str) -> str:
    return f"post_email_event('{post}') = 'sent'"


def any_of(conditions: list[str]) -> str:
    return "(" + " OR ".join(conditions) + ")" if len(conditions) > 1 else conditions[0]


def none_of(conditions: list[str]) -> list[str]:
    return [f"NOT {c}" for c in conditions]


def tenure(before: str) -> str:
    return f"signup_date < DATE '{before}'"


def opened_any(posts: list[str], before: str) -> str:
    return " AND ".join([tenure(before), any_of([opened(p) for p in posts])])


def opened_in_each(months: list[list[str]], before: str) -> str:
    """Opened at least one post of EVERY month given (each month is a list of posts)."""
    return " AND ".join([tenure(before)] + [any_of([opened(p) for p in posts]) for posts in months])


def opened_only(post: str, posts: list[str], before: str, extra: list[str] | None = None) -> str:
    rest = [p for p in posts if p != post]
    return " AND ".join([tenure(before), opened(post)] + none_of([opened(p) for p in rest]) + (extra or []))


def conditions(where: str) -> int:
    return where.count(" = '") + where.count("signup_date <") + where.count("unsub_date >=")


def at_least(k: int, posts: list[str]) -> list[str]:
    """"Was sent at least k of these posts", written the only way beehiiv accepts it: as OR groups joined by AND.

    At least k of n sent = at most n-k not sent = every group of n-k+1 posts holds one that was sent.
    """
    from itertools import combinations
    return [any_of([sent(p) for p in group]) for group in combinations(posts, len(posts) - k + 1)]
