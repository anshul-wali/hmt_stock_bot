"""Alert through ntfy.sh when the HMT Stellar DASS 04 looks buyable."""
import os
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

URLS = {
    "hmtwatches.store": "https://www.hmtwatches.store/product/b8fbabdb-a49d-4e5d-92c6-71eda34c9382",
    "hmtwatches.in": "https://www.hmtwatches.in/product-154-hmt-stellar-dass-04-turquoise-blue",
}
PRODUCT = re.compile(r"DASS\s*-?\s*04", re.I)
SOLD_OUT = re.compile(r"out\s+of\s+stock|sold\s*out|currently\s+unavailable|notify\s+me|coming\s+soon", re.I)
BUY = re.compile(r"add\s+to\s+(cart|bag)|buy\s+now", re.I)


def classify(text, can_buy):
    """Return IN, OUT or UNSURE. Mixed or missing signals are never guessed."""
    if not PRODUCT.search(text):
        return "UNSURE"
    sold_out = bool(SOLD_OUT.search(text))
    if can_buy and not sold_out:
        return "IN"
    if sold_out and not can_buy:
        return "OUT"
    return "UNSURE"


def check(browser, url):
    page = browser.new_page(locale="en-IN", timezone_id="Asia/Kolkata")
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass  # some shops never go quiet
        page.wait_for_timeout(5000)
        text = page.inner_text("body")
        buttons = page.locator("button, a, input[type=submit], input[type=button]")
        can_buy = False
        for i in range(buttons.count()):
            b = buttons.nth(i)
            if not b.is_visible():
                continue
            label = b.inner_text() or b.get_attribute("value") or ""
            if BUY.search(label) and b.is_enabled():
                can_buy = True
                break
        status = response.status if response else None
        print(f"  HTTP {status}, buy button: {can_buy}")
        for line in text.splitlines():
            if PRODUCT.search(line) or SOLD_OUT.search(line) or BUY.search(line):
                print("  >", line.strip()[:120])
        if status and status >= 400:
            return "UNSURE"
        return classify(text, can_buy)
    finally:
        page.close()


def notify(topic, title, message, url=None, priority="default"):
    headers = {"Title": title, "Priority": priority}
    if url:
        headers["Click"] = url
    request = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=message.encode(), headers=headers)
    urllib.request.urlopen(request, timeout=30)


def main():
    topic = os.environ["NTFY_TOPIC"].strip()
    manual = os.environ.get("MANUAL") == "true"
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, url in URLS.items():
            print(name)
            try:
                results[name] = check(browser, url)
            except Exception as error:
                print("  error:", error)
                results[name] = "UNSURE"
            print("  result:", results[name])
            if results[name] == "IN":
                notify(topic, "HMT DASS 04 IN STOCK", f"Buy now on {name}", url, "urgent")
        browser.close()

    if manual:
        summary = "\n".join(f"{n}: {r}" for n, r in results.items())
        notify(topic, "HMT bot test", summary)
    if "UNSURE" in results.values():
        sys.exit(1)  # a failed run makes GitHub email you, so the bot never fails silently


if __name__ == "__main__":
    main()
