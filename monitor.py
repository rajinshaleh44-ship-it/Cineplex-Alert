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


def page_mentions_movie(url: str) -> bool:
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
    except requests.RequestException as e:
        print(f"[warn] could not fetch {url}: {e}")
        return False
    if r.status_code != 200:
        print(f"[warn] {url} returned HTTP {r.status_code} (possible bot block)")
        return False
    text = re.sub(r"\s+", " ", r.text).lower()
    return MOVIE_KEYWORD in text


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
    if any(page_mentions_movie(u) for u in LIVE_PAGES):
        notify(
            "Avengers: Doomsday tickets are LIVE!",
            "Star Cineplex now lists Avengers: Doomsday. Book now: https://starcineplex.com/showtimes",
        )
        # Marker file so the workflow can switch itself off after alerting.
        open("notified.flag", "w").close()
        return 0

    print("Not live yet.")
    if os.getenv("HEADS_UP") == "1" and page_mentions_movie(SOON_PAGE):
        print("(listed under Coming Soon)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
