"""Run only against the disposable Compose database."""
import os
import secrets
from playwright.sync_api import expect, sync_playwright

origin = "http://127.0.0.1:18080"
username = "qa_" + secrets.token_hex(5)
password = secrets.token_urlsafe(24)
title = "Check delivery " + username

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page(base_url=origin, viewport={"width": 1440, "height": 1000})
    page.set_default_timeout(10000)
    page.on("console", lambda msg: print(msg.text[:180]) if msg.type == "error" else None)
    assert page.request.get("/api/health").json()["database"] == "connected"
    assert page.request.get("/api/tasks").status == 401
    page.goto("/dashboard")
    expect(page).to_have_url(origin + "/login")
    print("PASS anonymous access rejected")
    page.goto("/signup")
    page.fill("#username", username)
    page.fill("#password", password)
    page.fill("#confirmPassword", password)
    page.check("#terms")
    page.click("button[type=submit]")
    expect(page).to_have_url(origin + "/dashboard", timeout=6000)
    page.get_by_role("button", name="Logout").click()
    expect(page).to_have_url(origin + "/")
    page.goto("/dashboard")
    expect(page).to_have_url(origin + "/login")
    print("PASS signup and logout")
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("button[type=submit]")
    expect(page).to_have_url(origin + "/dashboard")
    print("PASS login")
    page.get_by_role("button", name="New Task").click()
    page.fill("#title", title)
    page.fill("#description", "Check database persistence")
    with page.expect_response(lambda r: r.url == origin + "/api/tasks" and r.request.method == "POST") as created:
        page.get_by_role("button", name="Create Task", exact=True).click()
    assert created.value.status == 201
    task = created.value.json()
    endpoint = "/api/tasks/" + str(task["id"])
    card = page.locator("[draggable=true]").filter(has_text=title)
    expect(card).to_be_visible()
    page.reload()
    expect(card).to_be_visible()
    print("PASS create and reload")
    done = page.get_by_role("heading", name="Done", exact=True).locator("../../..").locator(":scope > div:last-child")
    with page.expect_response(lambda r: r.url == origin + endpoint and r.request.method == "PUT") as moved:
        card.drag_to(done)
    assert moved.value.status == 200 and moved.value.json()["status"] == "done"
    page.reload()
    expect(done.get_by_text(title, exact=True)).to_be_visible()
    print("PASS drag to Done and reload")
    # The board exposes status changes only. Exercise title edits via the API.
    token = page.evaluate("localStorage.getItem('auth_token')")
    headers = {"Authorization": "Bearer " + token}
    edited = title + " revised"
    response = page.request.put(endpoint, headers=headers, data={"title": edited})
    assert response.status == 200 and response.json()["title"] == edited
    page.reload()
    revised = done.locator("[draggable=true]").filter(has_text=edited)
    expect(revised).to_be_visible()
    print("PASS API title edit visible on board")
    page.once("dialog", lambda dialog: dialog.accept() if dialog.type == "confirm" else dialog.dismiss())
    with page.expect_response(lambda r: r.url == origin + endpoint and r.request.method == "DELETE") as deleted:
        revised.get_by_role("button", name="Delete task").click()
    assert deleted.value.status == 200
    page.reload()
    expect(done).to_be_visible()
    expect(page.get_by_text(edited, exact=True)).to_have_count(0)
    tasks = page.request.get("/api/tasks", headers=headers)
    assert tasks.status == 200 and all(t["id"] != task["id"] for t in tasks.json())
    print("PASS delete confirmed by reload and API")
    browser.close()
