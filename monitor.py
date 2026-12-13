#!/usr/bin/env python3
"""
Star Cineplex ticket watcher.
Checks the site for "Avengers: Doomsday" and sends you an email + SMS the moment
it shows up on the Now Showing / Showtimes pages.

All secrets come from environment variables (see README / GitHub Actions setup).
"""
import os
import re
import smtplib
import sys
from email.message import EmailMessage

import requests
from playwright.sync_api import sync_playwright

MOVIE_KEYWORD = os.getenv("MOVIE_KEYWORD", "doomsday").lower()

# Pages where a movie appears once it is actually bookable.
LIVE_PAGES = [
    "https://starcineplex.com/movies?status=now-showing",
    "https://starcineplex.com/showtimes",
]
# Page that only means "announced" (used for an optional heads-up).
SOON_PAGE = "https://starcineplex.com/movies?status=coming-soon"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


BLOCK_MARKERS = ("just a moment", "access denied", "attention required", "403 forbidden")


def check_pages(urls):
    """Open each page in real Chrome. Returns (found, blocked_count)."""
    found, blocked = False, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="en-US",
            viewport={"width": 1366, "height": 800},
        )
        page = ctx.new_page()
        for url in urls:
            try:
                resp = page.goto(url, wait_until="networkidle", timeout=45000)
                page.wait_for_timeout(2000)
                title = (page.title() or "").lower()
                text = re.sub(r"\s+", " ", page.content()).lower()
                status = resp.status if resp else 0
                if status in (401, 403, 429) or any(m in title for m in BLOCK_MARKERS):
                    print(f"[warn] {url} blocked (HTTP {status}, title: {title!r})")
                    blocked += 1
                    continue
                print(f"[ok] loaded {url} (HTTP {status})")
                if MOVIE_KEYWORD in text:
                    found = True
            except Exception as e:
                print(f"[warn] could not load {url}: {e}")
                blocked += 1
        browser.close()
    return found, blocked


def page_mentions_movie(url: str) -> bool:
    return check_pages([url])[0]


def send_email(subject: str, body: str) -> None:
    user = os.environ["SMTP_USER"]          # e.g. yourname@gmail.com
    password = os.environ["SMTP_PASSWORD"]  # Gmail *App Password*
    to = os.getenv("EMAIL_TO", user)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, to, subject
    msg.set_content(body)
    with smtplib.SMTP_SSL(os.getenv("SMTP_HOST", "smtp.gmail.com"), 465) as s:
        s.login(user, password)
        s.send_message(msg)
    print("[ok] email sent")


def send_sms(body: str) -> None:
    sid = os.environ["TWILIO_SID"]
    token = os.environ["TWILIO_TOKEN"]
    r = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        auth=(sid, token),
        data={
            "From": os.environ["TWILIO_FROM"],  # your Twilio number
            "To": os.environ["PHONE_TO"],       # e.g. +8801XXXXXXXXX
            "Body": body,
        },
        timeout=30,
    )
    r.raise_for_status()
    print("[ok] SMS sent")


def notify(subject: str, body: str) -> None:
    for fn, args in ((send_email, (subject, body)), (send_sms, (f"{subject} {body}"[:300],))):
        try:
            fn(*args)
        except Exception as e:  # one channel failing must not block the other
            print(f"[error] {fn.__name__} failed: {e}")


def main() -> int:
    found, blocked = check_pages(LIVE_PAGES)
    if found:
        notify(
            "Avengers: Doomsday tickets are LIVE!",
            "Star Cineplex now lists Avengers: Doomsday. Book now: https://starcineplex.com/showtimes",
        )
        open("notified.flag", "w").close()
        return 0

    if blocked == len(LIVE_PAGES):
        print("ERROR: every page was blocked, so the check could not run.")
        return 1  # shows a red X in the Actions tab so you notice

    print("Not live yet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
