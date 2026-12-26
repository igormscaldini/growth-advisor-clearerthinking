from datetime import datetime, timezone

import pytest

import accountability_pairs as ap


def row(email, optin="1", gender="Woman", project="", started="2026-11-20 10:00:00"):
    return {"signupEmail": email, "accountabilityOptIn": optin, "partnerGenderAnswer": gender,
            "projectToWorkOn": project, "Time Started (UTC)": started}


def ppl(**kw):
    """email -> person, from gender letters: ppl(a="W", b="M:my thesis")"""
    out = {}
    for e, spec in kw.items():
        g, _, proj = spec.partition(":")
        out[e] = {"email": e, "gender": "Woman" if g == "W" else "Man", "project": proj}
    return out


def test_latest_row_decides_and_later_no_removes_earlier_yes():
    rows = [row("a@x.com", "1", started="2026-11-18 10:00:00"), row("a@x.com", "0", gender="", started="2026-11-19"),
            row("b@x.com", "0", gender="", started="2026-11-18"), row("b@x.com", "1", "Man", started="2026-11-24")]
    out = ap.eligible_people(rows, set())
    assert list(out) == ["b@x.com"] and out["b@x.com"]["gender"] == "Man"


def test_uses_raw_gender_answer_and_keeps_newest_nonempty_project():
    rows = [row("a@x.com", project="old idea", started="2026-11-18"), row("A@x.com ", project="", started="2026-11-24")]
    out = ap.eligible_people(rows, set())
    assert out["a@x.com"]["project"] == "old idea" and out["a@x.com"]["gender"] == "Woman"


def test_drops_unfinished_rows_excluded_tests_and_declined_gender():
    rows = [row("u@x.com", optin=""), row("ex@x.com"), row("igormscaldini+qa@gmail.com"),
            row("n@x.com", gender="I'd rather not be paired after all"), row("ok@x.com")]
    assert list(ap.eligible_people(rows, {"ex@x.com"})) == ["ok@x.com"]


def test_keep_pairs_keeps_intact_pairs_and_frees_orphans():
    people = ppl(a="W", b="W", c="W", e="M", f="M")  # d left; e,f new
    reviewed = [{"emails": ["A", "b", ""]}, {"emails": ["c", "d", ""]}]
    kept, left = ap.keep_pairs(reviewed, people)
    assert [p["emails"] for p in kept] == [["a", "b"]] and sorted(left) == ["c", "e", "f"]


def test_keep_pairs_drops_mixed_gender_rows():
    kept, left = ap.keep_pairs([{"emails": ["a", "b"]}], ppl(a="W", b="M"))
    assert kept == [] and sorted(left) == ["a", "b"]


def test_fallback_pairs_by_shared_words_and_makes_trio_for_odd_one():
    people = ppl(a="W:finish my phd thesis", b="W:write a novel", c="W:phd thesis draft", d="W:novel writing",
                 e="W:", k1="W:", k2="W:")
    kept = [{"emails": ["k1", "k2"], "why": ""}]
    new = ap.fallback_pairs(["a", "b", "c", "d", "e"], people, kept)
    groups = sorted(sorted(p["emails"]) for p in kept + new)
    assert ["a", "c"] in groups and ["b", "d"] in groups and ["e", "k1", "k2"] in groups
    ap.validate_plan(kept + new, people)


def test_validate_plan_catches_every_rule():
    people = ppl(a="W", b="W", c="M", d="M")
    ap.validate_plan([{"emails": ["a", "b"]}, {"emails": ["c", "d"]}], people)
    bad = [([{"emails": ["a", "c"]}, {"emails": ["b", "d"]}], "mixes"),
           ([{"emails": ["a", "b"]}], "left out"),
           ([{"emails": ["a", "b"]}, {"emails": ["c", "d"]}, {"emails": ["a", "b"]}], "two groups"),
           ([{"emails": ["a", "b"]}, {"emails": ["c", "d", "z"]}], "not an eligible"),
           ([{"emails": ["a"]}, {"emails": ["b"]}], "group of 1")]
    for plan, msg in bad:
        with pytest.raises(ValueError, match=msg):
            ap.validate_plan(plan, people)
    with pytest.raises(ValueError, match="meet again"):
        ap.validate_plan([{"emails": ["a", "b"]}, {"emails": ["c", "d"]}], people, {frozenset(("a", "b"))})


TEMPLATE = "﻿Subject: Meet your accountability partner \n\n\nHi there,\n\n\nThis email introduces the two of you. " \
           "You're both on it.\n\n\n* Ask before advising.\n* Keep it short.\n" + "x" * 200 + "\n"


def test_parse_template_subject_bullets_and_blank_lines():
    subject, body = ap.parse_template(TEMPLATE)
    assert subject == "Meet your accountability partner"
    assert "• Ask before advising." in body and "\n\n\n" not in body and body.startswith("Hi there,")


def test_parse_template_rejects_missing_subject():
    with pytest.raises(ValueError):
        ap.parse_template("Hi there,\n" + "x" * 300)


def test_body_for_three_people():
    _, body = ap.parse_template(TEMPLATE)
    assert ap.body_for(body, 2) == body
    three = ap.body_for(body, 3)
    assert "introduces the three of you" in three and "You're all on it" in three


def test_message_goes_only_to_the_pair_from_the_alias():
    msg = ap.build_message("S", "B", ["a@x.com", "b@y.com"], "Dec 1")
    assert msg["To"] == "a@x.com, b@y.com" and msg["From"] == "Igor Scaldini <igor@clearerthinking.org>"
    assert msg["Cc"] is None and msg["Bcc"] is None


def test_send_waits_for_9am_et_on_dec_1():
    assert not ap.send_due("Dec 1", datetime(2026, 12, 1, 13, 59, tzinfo=timezone.utc))
    assert ap.send_due("Dec 1", datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc))


def test_plan_rows_safety_checks():
    head = ap.SEND_HEADERS
    ok = [head, [1, "Women", "a@x.com", "b@x.com", "", "", "", "", "", "", "", "TRUE", ""]]
    assert [r["emails"] for _, r in ap.plan_rows(ok)] == [["a@x.com", "b@x.com"]]
    with pytest.raises(ValueError, match="two rows"):
        ap.plan_rows(ok + [[2, "Women", "a@x.com", "c@x.com", "", "", "", "", "", "", "", "TRUE", ""]])
    with pytest.raises(ValueError, match="two addresses"):
        ap.plan_rows([head, [1, "Women", "a@x.com", "", "", "", "", "", "", "", "", "TRUE", ""]])
    with pytest.raises(ValueError, match="columns"):
        ap.plan_rows([["Pair", "Person A"], [1, "a@x.com"]])


# --- later rounds: nobody meets the same partner twice, Gmail drafts, the send window ----------------------------------

def sent_row(a, b, c="", sent="2026-12-01 17:54 UTC"):
    return {"Person A": a, "Person B": b, "Person C": c, "Sent at": sent}


def test_met_pairs_counts_only_sent_rows_and_every_pair_of_a_trio():
    met = ap.met_pairs([sent_row("A@x.com", "b@x.com"), sent_row("c", "d", "e"), sent_row("f", "g", sent="")])
    assert met == {frozenset(p) for p in (("a@x.com", "b@x.com"), ("c", "d"), ("c", "e"), ("d", "e"))}


def test_keep_pairs_frees_a_provisional_pair_that_already_met():
    # December: a+b and c+d. The provisional January tab has a+b again (stale) and c+e, d+f (new to each other).
    people = ppl(a="W", b="W", c="W", d="W", e="W", f="W")
    previous = ap.met_pairs([sent_row("a", "b"), sent_row("c", "d")])
    kept, left = ap.keep_pairs([{"emails": ["a", "b"]}, {"emails": ["c", "e"]}, {"emails": ["d", "f"]}], people,
                               previous)
    assert [p["emails"] for p in kept] == [["c", "e"], ["d", "f"]] and sorted(left) == ["a", "b"]


def test_fallback_gives_a_new_partner_even_when_the_old_one_fits_best():
    # By hand: a and c share the most words but met in December, so a goes with the next best (b), and c with d.
    people = ppl(a="M:finish my phd thesis", b="M:phd applications", c="M:phd thesis draft", d="M:tax return")
    new = ap.fallback_pairs(["a", "b", "c", "d"], people, [], {frozenset(("a", "c"))})
    assert sorted(sorted(p["emails"]) for p in new) == [["a", "b"], ["c", "d"]]
    ap.validate_plan(new, people, {frozenset(("a", "c"))})


def test_fallback_refuses_when_only_the_old_partner_is_left():
    people = ppl(a="W:", b="W:")
    with pytest.raises(RuntimeError, match="new to this person"):
        ap.fallback_pairs(["a", "b"], people, [], {frozenset(("a", "b"))})


def test_odd_one_out_does_not_join_a_pair_that_holds_an_earlier_partner():
    people = ppl(a="W:garden", k1="W:garden", k2="W:garden", k3="W:taxes", k4="W:taxes")
    pairs = [{"emails": ["k1", "k2"], "why": ""}, {"emails": ["k3", "k4"], "why": ""}]
    ap.attach_single("a", people, pairs, {frozenset(("a", "k2"))})  # k1+k2 fits best, but a already met k2
    assert pairs[1]["emails"] == ["k3", "k4", "a"] and pairs[0]["emails"] == ["k1", "k2"]
    with pytest.raises(RuntimeError, match="no pair to join"):
        ap.attach_single("a", people, [{"emails": ["k1", "k2"], "why": ""}], {frozenset(("a", "k2"))})


def test_claude_is_told_who_met_and_its_pairs_are_used(monkeypatch):
    import advisor_memory
    people = ppl(a="W:thesis", b="W:thesis", c="W:novel", d="W:novel")
    asked = {}

    def fake(system, user):
        asked["user"] = user
        return '{"pairs": [{"a": "1", "b": "3", "match": "Loose", "why": "both write"}, {"a": "2", "b": "4"}], ' \
               '"join": null, "possible_minors": []}'

    monkeypatch.setattr(advisor_memory, "claude_text", fake)
    previous = {frozenset(("a", "b")), frozenset(("c", "d"))}
    new = ap.claude_pairs(["a", "b", "c", "d"], people, [], previous)
    assert "must NOT be paired again: 1 and 2; 3 and 4" in asked["user"]
    assert "@" not in asked["user"]  # people go to the model as numbers, never as addresses
    assert sorted(sorted(p["emails"]) for p in new) == [["a", "c"], ["b", "d"]]
    ap.validate_plan(new, people, previous)


def test_january_goes_at_noon_us_eastern_and_stays_open_three_days():
    from zoneinfo import ZoneInfo
    utc = timezone.utc
    assert ap.ROUNDS["Jan 4"]["send_at"] == datetime(2027, 1, 4, 12, 0, tzinfo=ZoneInfo("America/New_York"))
    assert not ap.send_due("Jan 4", datetime(2027, 1, 4, 16, 59, tzinfo=utc))
    assert ap.send_due("Jan 4", datetime(2027, 1, 4, 17, 0, tzinfo=utc))
    assert ap.send_due("Jan 4", datetime(2027, 1, 7, 16, 59, tzinfo=utc))
    assert not ap.send_due("Jan 4", datetime(2027, 1, 7, 17, 0, tzinfo=utc))
    assert not ap.send_due("Jan 4", datetime(2028, 1, 4, 17, 0, tzinfo=utc))  # the yearly cron firing again
    assert not ap.send_due("Dec 1", datetime(2026, 12, 26, tzinfo=utc))


def test_a_run_that_starts_five_minutes_early_waits_for_noon():
    utc = timezone.utc
    assert ap.seconds_to_wait("Jan 4", datetime(2027, 1, 4, 16, 55, tzinfo=utc)) == 300   # the 11:55am ET start
    assert ap.seconds_to_wait("Jan 4", datetime(2027, 1, 4, 16, 49, tzinfo=utc)) is None  # too early: does nothing
    assert ap.seconds_to_wait("Jan 4", datetime(2027, 1, 4, 17, 55, tzinfo=utc)) == 0     # the second start: no wait
    assert ap.seconds_to_wait("Jan 4", datetime(2027, 1, 7, 17, 0, tzinfo=utc)) is None   # closed


def test_send_decision_covers_the_four_cases():
    pair = ["a@x.com", "b@x.com"]
    assert ap.send_decision(pair, None, False, set()) == "send"                      # no draft: built from the text
    assert ap.send_decision(pair, ["B@x.com", "a@x.com"], True, set()) == "send"     # its draft, same two people
    assert ap.send_decision(pair, None, True, set()) == "gone"                       # draft deleted = held
    assert ap.send_decision(pair, ["a@x.com", "c@x.com"], True, set()) == "changed"
    assert ap.send_decision(pair, ["a@x.com", "b@x.com", "c@x.com"], True, set()) == "changed"
    assert ap.send_decision(pair, ["a@x.com", "b@x.com"], True, {"b@x.com"}) == "blocked"
    assert ap.send_decision(pair, None, False, {"a@x.com"}) == "blocked"


def test_to_send_skips_held_and_sent_rows():
    rows = [(2, {"Send": "TRUE", "Sent at": ""}), (3, {"Send": "FALSE", "Sent at": ""}),
            (4, {"Send": "TRUE", "Sent at": "2027-01-04 14:02 UTC"})]
    assert [n for n, _ in ap.to_send(rows)] == [2]


def test_plan_rows_reads_the_draft_id_column_and_the_old_tab_without_it():
    head = ap.SEND_HEADERS + [ap.DRAFT_HEADER]
    with_draft = [head, [1, "Men", "a@x.com", "b@x.com", "", "", "", "", "", "", "", "TRUE", "", "r123"]]
    assert ap.draft_id_of(ap.plan_rows(with_draft)[0][1]) == "r123"
    old = [ap.SEND_HEADERS, [1, "Men", "a@x.com", "b@x.com", "", "", "", "", "", "", "", "TRUE", ""]]
    assert ap.draft_id_of(ap.plan_rows(old)[0][1]) == ""


def test_every_round_has_a_usable_intro_text():
    for name, cfg in ap.ROUNDS.items():
        path = cfg["template"] or ap.FALLBACK_TEMPLATE
        subject, body = ap.parse_template(path.read_text())
        assert subject and "\u2014" not in subject + body, name
        three = ap.body_for(body, 3)
        assert "three of you" in three and "both" not in three.lower(), name
        assert all(set(ap.ROUNDS[earlier]) for earlier in cfg["after"]), name


def test_the_january_text_differs_from_december_only_in_subject_and_one_sentence():
    dec_subject, dec = ap.parse_template(ap.FALLBACK_TEMPLATE.read_text())
    jan_subject, jan = ap.parse_template(ap.ROUNDS["Jan 4"]["template"].read_text())
    assert jan_subject == "Meet your accountability partner for January" != dec_subject
    added = [ln for ln in jan.splitlines() if ln and ln not in dec.splitlines()]
    assert added == ["If we introduced you to someone in December, this is a new introduction for January, as promised."]
    assert [ln for ln in dec.splitlines() if ln and ln not in jan.splitlines()] == []


def test_due_round_names_the_round_whose_window_is_open():
    utc = timezone.utc
    assert ap.due_round(datetime(2026, 12, 26, tzinfo=utc)) is None
    assert ap.due_round(datetime(2027, 1, 4, 14, 0, tzinfo=utc)) is None
    assert ap.due_round(datetime(2027, 1, 4, 16, 55, tzinfo=utc)) == "Jan 4"  # five minutes early: it will wait
    assert ap.due_round(datetime(2027, 1, 4, 17, 0, tzinfo=utc)) == "Jan 4"
    assert ap.due_round(datetime(2027, 1, 5, 3, 0, tzinfo=utc)) == "Jan 4"  # the evening fallback runs
    assert ap.due_round(datetime(2027, 1, 8, tzinfo=utc)) is None
