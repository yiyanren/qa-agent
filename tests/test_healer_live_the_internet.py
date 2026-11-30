"""Healer live test, the-internet — real Chromium, broken #id primaries.

Runs on ren's machine or in CI (where Chromium is installed), not in
this VM. All three `#id` primaries are skipped on purpose; the Healer
must recover each element through its name / text fallback and the
login must still succeed — the cross-site deliberately-broken proof.
The expected `healed_with` values are the plan's prediction; if CI
shows a different fallback matched first, adjust to the real result.
"""

from playwright.sync_api import Page, expect

from qa_agent.agents.healer import heal_login, heal_rate


def test_healed_login_the_internet(page: Page):
    records = heal_login(
        page,
        broken=("username", "password", "login-button"),
        site="the-internet",
    )
    assert heal_rate(records) == 1.0, records
    assert [r["healed_with"] for r in records] == [
        'input[name="username"]',
        'input[name="password"]',
        "text=Login",
    ]

    by_element = {r["element"]: r["locator"] for r in records}
    by_element["username"].fill("tomsmith")
    by_element["password"].fill("SuperSecretPassword!")
    by_element["login-button"].click()
    expect(page).to_have_url("https://the-internet.herokuapp.com/secure")
    expect(page.locator("#flash")).to_contain_text("You logged into a secure area!")
