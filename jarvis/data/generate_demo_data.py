#!/usr/bin/env python3
"""Generates the demo vault: invented fixtures shaped like a small Shopify
studio, fixed random seed so the graph is identical every run.

Usage: python3 generate_demo_data.py
Writes into ./demo/ next to this script (clients/, notes/, inbox.json, calendar.json).
"""
import json
import os
import random

SEED = 20240601
random.seed(SEED)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "demo")

CLIENTS = [
    {
        "slug": "north-loom",
        "name": "North Loom",
        "status": "active",
        "value": "£7,200 build + £900/mo retainer",
        "notes": "Wool & textiles brand. Migrated from Squarespace in March. "
                 "Retainer covers seasonal collection launches.",
        "links": ["Shopify Migrations", "Retainer Clients", "Ava Kessler"],
    },
    {
        "slug": "petra-and-finch",
        "name": "Petra & Finch",
        "status": "active",
        "value": "£4,800 build",
        "notes": "Ceramics studio, two-person team. Fixed-price build, no retainer yet. "
                 "Invoice #1042 half-paid — second half due on launch, not a discount.",
        "links": ["Fixed-Price Builds", "Invoice 1042", "Ava Kessler"],
    },
    {
        "slug": "hollow-and-oak",
        "name": "Hollow & Oak",
        "status": "paused",
        "value": "£9,000 build (paused mid-project)",
        "notes": "Furniture maker. Paused in June while they raised a new supplier round. "
                 "Revisit in Q3 per [[Follow-ups]].",
        "links": ["Fixed-Price Builds", "Follow-ups"],
    },
    {
        "slug": "salt-and-arrow",
        "name": "Salt & Arrow",
        "status": "active",
        "value": "£800/mo retainer",
        "notes": "Skincare brand, retainer-only client since the initial build in 2023. "
                 "Runs quarterly promos, see [[Retainer Clients]].",
        "links": ["Retainer Clients"],
    },
]

NOTES = [
    {
        "slug": "shopify-migrations",
        "title": "Shopify Migrations",
        "body": "Playbook for moving a client off Squarespace/Wix onto Shopify. "
                 "Typical scope: theme, product import, redirects, staff training. "
                 "Clients: [[North Loom]].",
        "links": ["North Loom"],
    },
    {
        "slug": "fixed-price-builds",
        "title": "Fixed-Price Builds",
        "body": "Standard build is £4-9k depending on catalogue size and custom sections. "
                 "50% deposit, 50% on launch. Current builds: [[Petra & Finch]], [[Hollow & Oak]].",
        "links": ["Petra & Finch", "Hollow & Oak"],
    },
    {
        "slug": "retainer-clients",
        "title": "Retainer Clients",
        "body": "Monthly retainers, £800-900/mo, cover ongoing section edits, seasonal "
                 "launches and small fixes. Current retainers: [[North Loom]], [[Salt & Arrow]].",
        "links": ["North Loom", "Salt & Arrow"],
    },
    {
        "slug": "invoice-1042",
        "title": "Invoice 1042",
        "body": "Petra & Finch, £2,400 of £4,800 paid on deposit. Remaining £2,400 due on "
                 "launch — the job is mid-build, this is a staged payment, not a discount.",
        "links": ["Petra & Finch"],
    },
    {
        "slug": "follow-ups",
        "title": "Follow-ups",
        "body": "Things to chase: Hollow & Oak revisit in Q3. Ask Salt & Arrow about "
                 "autumn promo brief.",
        "links": ["Hollow & Oak", "Salt & Arrow"],
    },
    {
        "slug": "ava-kessler",
        "title": "Ava Kessler",
        "body": "Studio partner. Handles design + client calls; I handle build + retainers. "
                 "Split roughly 50/50 on new business.",
        "links": ["North Loom", "Petra & Finch"],
    },
    {
        "slug": "pricing-notes",
        "title": "Pricing Notes",
        "body": "Floor for a fixed-price build is £4,000 — below that the deposit doesn't "
                 "cover the design pass. See [[Fixed-Price Builds]].",
        "links": ["Fixed-Price Builds"],
    },
]

INBOX = [
    {
        "from": "Ava Kessler <ava@studio.example>",
        "subject": "North Loom autumn launch — dates",
        "preview": "Can we lock the collection launch for the 14th? Need the section drafts by the 10th.",
        "unread": True,
    },
    {
        "from": "billing@hollowandoak.example",
        "subject": "Re: pausing the build",
        "preview": "Thanks for the patience — hoping to restart end of Q3, will confirm.",
        "unread": True,
    },
    {
        "from": "no-reply@shopify.com",
        "subject": "Your theme update is ready to review",
        "preview": "A new version of Dawn is available for stores on your plan.",
        "unread": False,
    },
    {
        "from": "priya@saltandarrow.example",
        "subject": "Autumn promo — brief attached",
        "preview": "Here's the rough brief for the autumn promo, let us know if the retainer covers it.",
        "unread": True,
    },
]

CALENDAR = [
    {"time": "09:30", "title": "Call: Petra & Finch launch checklist"},
    {"time": "11:00", "title": "North Loom — review autumn section drafts"},
    {"time": "15:00", "title": "Invoice chase: Hollow & Oak"},
]


def write_client(c):
    path = os.path.join(ROOT, "clients", f"{c['slug']}.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    links = " ".join(f"[[{l}]]" for l in c["links"])
    content = (
        f"# {c['name']}\n\n"
        f"Status: {c['status']}\n"
        f"Value: {c['value']}\n\n"
        f"{c['notes']}\n\n"
        f"Related: {links}\n"
    )
    with open(path, "w") as f:
        f.write(content)


def write_note(n):
    path = os.path.join(ROOT, "notes", f"{n['slug']}.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(f"# {n['title']}\n\n{n['body']}\n")


def main():
    os.makedirs(ROOT, exist_ok=True)
    for c in CLIENTS:
        write_client(c)
    for n in NOTES:
        write_note(n)
    with open(os.path.join(ROOT, "inbox.json"), "w") as f:
        json.dump(INBOX, f, indent=2)
    with open(os.path.join(ROOT, "calendar.json"), "w") as f:
        json.dump(CALENDAR, f, indent=2)
    print(f"Wrote {len(CLIENTS)} clients, {len(NOTES)} notes, "
          f"{len(INBOX)} inbox items, {len(CALENDAR)} calendar items to {ROOT}")


if __name__ == "__main__":
    main()
