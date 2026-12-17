from web_admin.pass_copy import prepare_pass


def test_pass_copy_respects_later_edits():
    p = dict(name="Spotify 1m Ready account", description="Spotify - 1 month readymade account 1 week hold warranty")
    for overrides in (dict(description="Updated plan."), dict(warranty="3 days"), dict(plan_details="Local plans only")):
        custom = {**p, **overrides}
        prepare_pass(custom)
        assert custom == {**p, **overrides}
    prepare_pass(p)
    assert p["warranty"] == "1 week"
    assert "separate account" in p["plan_details"]


def test_public_copy_keeps_trial_restrictions():
    item = dict(name="YouTube Premium Lite • 3 Months", description=(
        "✅ Activation Link ⚡ Instant Delivery 🌎 Check Description • Payment method required for activation "
        "• Redeem page: https://www.youtube.com/redeem • Trial — only works on accounts with no previous/active "
        "plans • Full warranty after activation (3 months) • Must be redeemed within 7 days of purchase • List of "
        "allowed countries: • PL; IN; BE; AR; ID; CA; DK; IT; MX; FR; AE; NL; • ZA; BR; TR; US; SE; AU; DE; GB; "
        "ES; CH; HK • Region of gmail should be same as eligible country ⚡️ Delivered automatically after payment."))
    prepare_pass(item)
    assert item["eligibility"] and "seven days" in item["description"]
    assert "ES, CH, HK" in item["plan_details"]
    assert "payment method" in item["plan_details"]


def test_private_session_requests_replaced_before_rendering():
    p = dict(name="Test plan", description="Unsafe /api/auth/session", seo_description="Old activation instructions")
    prepare_pass(p)
    assert p["safety_notice"] and not p["seo_description"]
    assert "/api/auth/session" not in str(p)
    assert "Never share" in p["plan_details"]


def test_defaults_preserve_custom_fields_and_questions():
    from web_admin.product_defaults import apply_defaults
    item = dict(name="SaaS 1m", group="Other Products", term="1 month", seo_title="My title",
                image_alt="Plan logo", description="My own copy", plan_details="Limits", seo_description="Custom snippet")
    before = item.copy()
    faq = [["Which plan?", "One month"]]
    assert apply_defaults(item, faq) == faq
    assert item == before


def test_defaults_are_specific_and_only_use_public_facts():
    from web_admin.product_defaults import apply_defaults, brand_for
    name = "Chat GPT Plus 1M (PIX)"
    item = dict(name=name, group="ChatGPT", term="1 month", brand_name=brand_for(name),
                description="Login steps at https://example.test/private")
    faq = apply_defaults(item)
    assert item["brand_name"] == "ChatGPT" and item["seo_title"] == "ChatGPT Plus 1 month (PIX)"
    assert item["image_alt"] == name and "1 month" in item["plan_details"]
    assert "https" not in item["seo_description"] and len(item["seo_description"]) <= 160
    assert "1 month" in faq[0][1] and all(len(q) <= 140 and len(a) <= 650 for q,a in faq)
    assert "warranty" not in str(faq).lower()


def test_defaults_keep_safety_notice_and_hide_unsafe_steps():
    from web_admin.product_defaults import apply_defaults
    item = dict(name="Test", group="AI Tools", description="Open /api/auth/session")
    faq = apply_defaults(item, [["Activate?", "Open /api/auth/session"]])
    assert "/api/auth/session" not in str((item, faq))
    assert item["safety_notice"] and "Never share" in faq[0][1]


def test_supplier_language_keeps_restrictions_and_is_stable():
    from web_admin.product_copy import format_supplier, quality_flags
    copy = format_supplier("3m • 2 devices • no renew • 7 days warranty • UK only")
    assert "Access lasts 3 months." in copy and "This plan does not renew." in copy
    assert "The warranty lasts 7 days." in copy and "UK only." in copy
    assert format_supplier(copy) == copy
    plan = {"name": "Premium 3m", "term": "3 months", "group": "AI Tools"}
    assert not quality_flags(plan, copy, {})
    assert any("duration" in x for x in quality_flags(plan, copy, {"seo_title":"Premium 1m"}))
