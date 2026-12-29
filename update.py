#!/usr/bin/env python3
"""Rebuilds one public list for startup founders from the file StartupPerks publishes: README.md, one page per question
people ask, and the same rows as data. Standard library only.

    LIST=credits python3 update.py      startup credits: cloud, AI, databases and software
    LIST=ads python3 update.py          ad credits for new advertisers
    LIST=discounts python3 update.py    startup discounts and promo codes

Which offers are on a list, who can get them, when each was last checked and every address come from that file
(https://startupperks.co/api/feeds/founder-lists). This script only lays them out, and it writes nothing when the file
looks broken, so the last good list stays.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

SOURCE = os.environ.get("SOURCE", "https://startupperks.co/api/feeds/founder-lists")
SITE = "https://startupperks.co"
OWNER = "founden-bot"
ROOT = os.environ.get("ROOT", os.path.dirname(os.path.abspath(__file__)))
README_SIZE = 90_000   # an assistant reads the first 100,000 characters of a page and no more
GROUP_MIN = 4          # a kind of product or a country has its own page from this many offers

LISTS = {
    "credits": {
        "repo": "Startup-Credits-2027", "tag": "utm_source=github&utm_medium=startup-credits-list", "fewest": 100,
        "title": "Startup Credits 2027",
        "description": "Startup credits you can apply for in 2027: AWS, Google Cloud, Azure, AI APIs, databases and software, with who can get them and the day each was last checked.",
    },
    "ads": {
        "repo": "Ad-Credits-2027", "tag": "utm_source=github&utm_medium=ad-credits-list", "fewest": 8,
        "title": "Ad Credits for New Advertisers 2027",
        "description": "Free ad credit for new advertisers in 2027: Google Ads, Microsoft, LinkedIn, Reddit, TikTok, X, Snapchat, Amazon, ChatGPT and more, with what you must spend and who qualifies.",
    },
    "discounts": {
        "repo": "Startup-Discounts-and-Promo-Codes-2027", "tag": "utm_source=github&utm_medium=startup-discounts-list", "fewest": 80,
        "title": "Startup Discounts and Promo Codes 2027",
        "description": "Software discounts and promo codes for startups that hold now, for 2027: CRM, email, AI tools, accounting, company formation and developer tools, each with the day it was checked.",
    },
}
ABOUT = {
    "credits": "startup credits by who can get them", "ads": "ad credits for new advertisers",
    "discounts": "startup discounts and promo codes",
}

# What people call a company when they ask about its credits, where that is not its own name.
CALLED = {"Amazon Web Services": "AWS (Amazon Web Services)", "Microsoft": "Microsoft Azure", "Neon (Databricks)": "Neon"}


def text(value):
    """Words as one plain table cell: no table, link, emphasis or template marks of their own."""
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    value = value.replace("|", "/").replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    value = value.replace("<", "").replace(">", "").replace("`", "'")
    return re.sub(r"([*_~#\\])", r"\\\1", value)


def day(iso, year=True):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.strftime('%b')} {d.day}{', ' + str(d.year) if year else ''}"


def short(value, size):
    """A long cell's first whole sentences or clauses, never cut inside a word."""
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(value) <= size:
        return value
    cut = max(value.rfind(mark, 0, size) for mark in (". ", "; ", ", "))
    return value[:cut].rstrip(" ,;.") + "." if cut > size / 3 else value[:value.rfind(" ", 0, size)].rstrip(" ,;.") + "..."


def sentence(value):
    """The same words closed with a full stop, so what follows starts a new sentence."""
    return value if value[-1:] in ".!?" else value + "."


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def many(n, one, more):
    return f"{n:,} {one if n == 1 else more}"


def names(items, n):
    seen = list(dict.fromkeys(items))
    return seen[0] if len(seen) == 1 else ", ".join(seen[:n]) + (" and others" if len(seen) > n else "")


def main():
    kind = os.environ.get("LIST")
    if kind not in LISTS:
        sys.exit(f"LIST must be one of {', '.join(LISTS)}")
    me = LISTS[kind]
    if SOURCE.startswith("http"):
        req = urllib.request.Request(SOURCE, headers={"User-Agent": "startupperks-public-list/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            doc = json.load(r)
    else:
        with open(SOURCE) as f:
            doc = json.load(f)

    today = doc["read"][:10]
    live = lambda r: not r.get("ends_on") or r["ends_on"] >= today
    main_rows = [r for r in (doc["discounts"] + doc["savings"] if kind == "discounts" else doc[kind]) if live(r)]
    data_file = os.path.join(ROOT, "data", "offers.json")
    before = 0
    if os.path.exists(data_file):
        with open(data_file) as f:
            before = len(json.load(f)["offers"])
    if len(main_rows) < me["fewest"] or len(main_rows) < before / 2:
        sys.exit(f"{len(main_rows)} offers read, {before} on the last list: keeping the last list")
    updated = day(today)

    def link(url):
        base, _, section = (url if url.startswith("http") else SITE + url).partition("#")
        return f"{base}{'&' if '?' in base else '?'}{me['tag']}{'#' + section if section else ''}"

    written = {}

    def page(path, title, description, lines):
        head = ["---", f"title: {json.dumps(title)}", f"description: {json.dumps(description)}", "---", "", f"# {title}", ""]
        written[path] = "\n".join(head + lines + [""])

    def note(r):
        return f"<br>{text(r['same_owner'])}" if r.get("same_owner") else ""

    # An answer opens with its question, so a reader (or an assistant) who came for one offer finds it by name.
    def questions(rows, level="##", limit=3):
        out = []
        for r in rows:
            for x in (r.get("answers") or [])[:limit]:
                out += [f"{level} {text(x['q'])}", "", f"{text(x['a'])} [{text(r['company'])}: how to get it]({link(r['url'])}) (checked {day(r['checked'])}).", ""]
        return out

    others = [f"- [{LISTS[k]['title']}](https://github.com/{OWNER}/{LISTS[k]['repo']}): {ABOUT[k]}" for k in LISTS if k != kind]
    foot = ["Some of the links are from our partners. We might earn a commission if you click one.", "", "## More lists", ""] + others + ["", "## Is something wrong or missing?", "",
            "Write to hello@startupperks.co with the company and what its page says now. We read it again and correct the list.", "",
            "Free to reuse with a link to StartupPerks (CC BY 4.0). The same rows as data: [data/offers.json](data/offers.json).", ""]
    how = (f"[StartupPerks]({link('/')}) reads the companies' own pages and keeps the day of each reading. This list is written again from it "
           "twice a day: an offer that ends leaves the list.")

    if kind == "credits":
        ENDED = [r for r in doc["closed"]]
        rows_of = lambda some, self_funded=False: ["| Company | Program | What you get | Who can get it | Checked |", "|---|---|---|---|---|"] + [
            f"| {text(r['company'])} | [{text(r['program'])}]({link(r['url'])}) | "
            f"{text(short(r['offer_self_funded'] if self_funded and r['offer_self_funded'] else r['offer'], 150))}"
            f"{'<br>Without investors: ' + text(r['offer_self_funded']) if not self_funded and r['offer_self_funded'] else ''}{note(r)} | "
            f"{text(short(r['who'], 110))}{'<br>Ends ' + day(r['ends_on']) if r['ends_on'] else ''} | {day(r['checked'])} |" for r in some]
        worth = lambda r: (r["usd_self_funded"] if r["offer_self_funded"] else r["usd"]) or 0
        startups = [r for r in main_rows if r["who"] != "Any new customer"]
        anyone = [r for r in main_rows if r["who"] == "Any new customer"]
        free_of = sorted([r for r in startups if not r["needs_backing"]], key=lambda r: (-worth(r), r["company"].lower()))
        backed = [r for r in startups if r["needs_backing"]]
        by_kind = {}
        for r in main_rows:
            by_kind.setdefault(r["category"], []).append(r)
        kinds = [(k, v) for k, v in sorted(by_kind.items(), key=lambda x: (-len(x[1]), x[0])) if len(v) >= GROUP_MIN]
        KIND = {"AI & ML": "AI and machine learning", "Cloud & Infrastructure": "cloud and hosting", "Developer Tools": "developer tools",
                "Marketing & Sales": "marketing and sales software", "Databases & Data": "databases and data", "Productivity & SaaS": "business software",
                "Security, Legal & HR": "security, legal and HR", "Banking & Fintech": "banking and payments", "Finance & Ops": "finance"}
        back = f"[All startup credits]({'../'}README.md)"
        opener = f"Updated {updated}. Every program here was open when we last read its page, on the day in the last column."
        page("who/no-investors-needed.md", "Startup credits without investors, 2027",
             f"{len(free_of)} startup credit programs a bootstrapped startup can apply to in 2027, at what it gets without investors.",
             [f"**{many(len(free_of), 'program', 'programs')} that need no investor and no accelerator, at the amount a self-funded startup gets. {opener}**", "",
              f"{back} · [Which of these fit your startup, in two taps]({link('/segments/bootstrapped')})", ""] + rows_of(free_of, True))
        page("who/with-an-investor-or-accelerator.md", "Startup credits for startups with investors or an accelerator, 2027",
             f"{len(backed)} startup credit programs that ask for an investor, an accelerator or a partner's referral.",
             [f"**{many(len(backed), 'program', 'programs')} that ask for an investor, an accelerator or a partner's referral. {opener}**", "",
              f"{back} · [Programs that need no investor](no-investors-needed.md)", ""] + rows_of(backed))
        page("who/any-new-customer.md", "Free credit for any new account, 2027",
             f"{len(anyone)} companies that give every new account free credit, startup or not.",
             [f"**{many(len(anyone), 'offer', 'offers')} for any new account. You do not have to be a startup. {opener}**", "", back, ""] + rows_of(anyone))
        for k, some in kinds:
            label = KIND.get(k, k)
            free = [r for r in some if not r["needs_backing"]]
            page(f"for/{slug(label)}.md", f"Startup credits for {label}, 2027",
                 f"{len(some)} credit offers for {label} in 2027, from {names([r['company'] for r in some], 4)}.",
                 [f"**{many(len(some), 'offer', 'offers')}, {len(free)} of them without an investor. {opener}**", "", back, ""] + rows_of(some)
                 + ([""] + questions([r for r in some if r['answers']][:12], limit=1)))
        told = {}
        for r in main_rows:
            told.setdefault((r["company_slug"], r["company"]), []).append(r)
        companies = [(s, c, v) for (s, c), v in told.items() if any(len(r["answers"]) >= 2 for r in v) and any(r["who"] != "Any new customer" for r in v)]
        for s, company, some in companies:
            page(f"companies/{s}.md", f"{CALLED.get(company, company)} startup credits, 2027",
                 f"{text(CALLED.get(company, company))} for startups in 2027: {sentence(short(some[0]['offer'], 90))} Who can get it and how to apply.",
                 [f"**Checked {day(max(r['checked'] for r in some))}.**", "", back, ""] + rows_of(some) + [""] + questions(some))
        page("closed.md", "Startup programs that are paused, closed or gone, 2027",
             "Startup programs people still ask for that take nobody now, with what each company's own page says.",
             [f"**Programs people still ask for that you cannot join today. Updated {updated}.**", "", "[All startup credits](README.md)", "",
              "## Paused or closed to new applications", "", "| Company | Program | What it gave | Now | Checked |", "|---|---|---|---|---|"]
             + [f"| {text(r['company'])} | [{text(r['program'])}]({link(r['url'])}) | {text(short(r['offer'], 110))} | {'Paused' if r['state'] == 'paused' else 'Closed'} | {day(r['checked']) if r['checked'] else ''} |" for r in ENDED]
             + ["", "## Ended, or never offered", "", "| Asked | Answer |", "|---|---|"]
             + [f"| [{text(r['question'])}]({link(r['url'])}) | {text(short(r['answer'], 260))} |" for r in doc["asked"] if not r["about_ads"]])
        big = [r for r in startups if (r["usd"] or 0) >= 100_000]
        intro = ["Startup credits are money off a company's own product: cloud, AI models, databases, software. You apply once, the credit pays your bills until it "
                 "runs out or expires, and nobody takes equity.", "",
                 f"**{many(len(main_rows), 'offer', 'offers')} open now: {len(free_of)} startup programs that need no investor, {len(backed)} that do, and {len(anyone)} for any new account. Updated {updated}.**", "",
                 how, "",
                 "The largest figure in an advert is rarely what a startup without investors gets, so both are here: \"Without investors\" is the amount a self-funded startup can count on.", "",
                 f"- [Startup credits without investors](who/no-investors-needed.md) ({len(free_of)})",
                 f"- [Credits for startups with an investor or accelerator](who/with-an-investor-or-accelerator.md) ({len(backed)})",
                 f"- [Free credit for any new account](who/any-new-customer.md) ({len(anyone)})",
                 "- [Paused, closed or gone](closed.md): Claude for Startups, DigitalOcean Hatch and others people still ask for",
                 f"- [See which ones fit your startup]({link('/stack')}), free, from one sentence about it", "",
                 "## By what you need", "", ", ".join(f"[{KIND.get(k, k)[0].upper() + KIND.get(k, k)[1:]}](for/{slug(KIND.get(k, k))}.md) ({len(v)})" for k, v in kinds), "",
                 "## By company", "", ", ".join(f"[{text(CALLED.get(c, c))}](companies/{s}.md)" for s, c, _ in sorted(companies, key=lambda x: CALLED.get(x[1], x[1]).lower())), ""]
        sections = [("## Startup credits without investors", free_of, True), ("## Startup credits of $100,000 and more", big, False),
                    ("## Credits for startups with an investor or accelerator", backed, False), ("## Free credit for any new account", anyone, False)]
        guides = [("Startup credits a bootstrapped founder can get", "/segments/bootstrapped"), ("AWS credits for startups", "/blog/aws-credits-for-startups-2026"),
                  ("Google for Startups, every tier", "/blog/google-for-startups-complete-guide-2026"), ("Microsoft for Startups and Azure credits", "/blog/microsoft-for-startups-azure-credits-2026"),
                  ("AI credits for startups", "/blog/best-ai-credits-for-startups-2026"), ("Remember when your credits run out", "/my-credits")]
        readme = [f"# {me['title']}", ""] + intro
        tail = ["## Guides", ""] + [f"- [{label}]({link(path)})" for label, path in guides] + [""] + foot
        room = README_SIZE - len("\n".join(readme + tail))
        for title, some, mode in sections:
            table = rows_of(some, mode)
            body = [title, ""]
            room -= len(title) + 200
            fits = 2
            while fits < len(table) and (room := room - len(table[fits]) - 1) > 0:
                fits += 1
            if fits > 2:
                body += table[:fits] + ([""] if fits == len(table) else ["", f"{len(table) - fits} more are on the pages above.", ""])
                readme += body
        written["README.md"] = "\n".join(readme + tail)

    if kind == "ads":
        ENDED = [r for r in doc["asked"] if r["about_ads"]]
        where = lambda r: "Any country the platform sells ads in" if not r["countries"] else ", ".join(text(c) for c in r["countries"][:4]) + (f" and {len(r['countries']) - 4} more" if len(r["countries"]) > 4 else "")
        rows = ["| Platform | What you get | Where | How long it lasts | Checked |", "|---|---|---|---|---|"] + [
            f"| [{text(r['company'])}]({link(r['url'])}) | {text(r['offer'])} | {where(r)} | {text(short(r['lasts'], 170))}{'<br>Last day: ' + day(r['ends_on']) if r['ends_on'] else ''} | {day(r['checked'])} |" for r in main_rows]
        seen = {}
        for r in main_rows:
            seen.setdefault((r["company_slug"], r["company"]), []).append(r)
        for (s, company), some in seen.items():
            page(f"platforms/{s}.md", f"{company} credit for new advertisers, 2027",
                 f"{company}: {sentence(short(some[0]['offer'], 90))} Who qualifies, how long it lasts and how to claim it.",
                 [f"**Checked {day(max(r['checked'] for r in some))}.**", "", "[All ad credits](../README.md)", ""]
                 + [line for r in some for line in [f"- **{text(r['program'])}:** {text(r['offer'])}", f"- **Who:** {text(r['conditions'])}" if r["conditions"] else "", f"- **Where:** {where(r)}",
                    f"- **How long:** {text(r['lasts'])}" if r["lasts"] else "", f"- [How to claim it]({link(r['url'])})", ""]]
                 + questions(some))
        readme = [f"# {me['title']}", "",
                  "Ad platforms give new advertisers credit to start with, nearly always after you spend some money of your own first. This is what each of them offers now, "
                  "who qualifies and when the credit runs out.", "",
                  f"**{many(len(main_rows), 'offer', 'offers')} from {len(seen)} platforms open now. Updated {updated}.**", "", how, "",
                  "Two things to know first. A credit usually lands on the account after the spend, so plan for the full first bill. And it is for accounts that never advertised there: "
                  "an old account under the same business often does not count as new.", "",
                  "By platform: " + ", ".join(f"[{text(c)}](platforms/{s}.md)" for s, c in seen), "",
                  "## Ad credits for new advertisers", ""] + rows + [""]
        readme += ["## Platforms without an ad credit now", "", "| Asked | Answer |", "|---|---|"]
        readme += [f"| [{text(r['question'])}]({link(r['url'])}) | {text(r['answer'])} |" for r in ENDED] + [""]
        readme += ["## Questions people ask", ""] + questions(main_rows, level="###", limit=2)
        readme += ["## Guides", "", f"- [Every ad credit for startups compared]({link('/blog/ad-credits-for-startups-2026')})",
                   f"- [Other startup perks that fit your company]({link('/stack')})", ""] + foot
        written["README.md"] = "\n".join(readme)

    if kind == "discounts":
        codes = [r for r in doc["savings"] if live(r)]
        rates = [r for r in doc["discounts"] if live(r)]
        ends = lambda r: day(r["ends_on"]) if r.get("ends_on") else "No end date stated"
        first = lambda s: short(s, 130)
        code_rows = lambda some: ["| Tool | You pay less | What it is | Until | Checked |", "|---|---|---|---|---|"] + [
            f"| [{text(r['tool'])}]({link(r['url'])}) | {text(r['saving'][0].upper() + r['saving'][1:])}{'<br>With a code: it is on the page' if r['has_code'] else ''}{note(r)} | {text(first(r['what']))} | {ends(r)} | {day(r['checked'])} |" for r in some]
        rate_rows = lambda some: ["| Company | You pay less | Who can get it | Checked |", "|---|---|---|---|"] + [
            f"| [{text(r['company'])}]({link(r['url'])}) | {text(short(r['offer'], 150))}{note(r)}{'<br>Ends ' + day(r['ends_on']) if r['ends_on'] else ''} | {text(short(r['who'], 110))} | {day(r['checked'])} |" for r in some]
        by_kind = {}
        for r in codes:
            by_kind.setdefault(r["category"], ([], []))[0].append(r)
        for r in rates:
            by_kind.setdefault(r["category"], ([], []))[1].append(r)
        KIND = {"AI & ML": "AI tools", "Cloud & Infrastructure": "cloud and hosting", "Developer Tools": "developer tools", "Marketing & Sales": "marketing, sales and CRM software",
                "Databases & Data": "databases and data tools", "Productivity & SaaS": "business software", "Security, Legal & HR": "security, legal, payroll and HR",
                "Banking & Fintech": "banking and payments", "Finance & Ops": "accounting and finance"}
        kinds = [(KIND.get(k, k), a, b) for k, (a, b) in sorted(by_kind.items(), key=lambda x: (-len(x[1][0]) - len(x[1][1]), x[0])) if len(a) + len(b) >= GROUP_MIN]
        rates_az = sorted(rates, key=lambda r: r["company"].lower())
        no_investor = [r for r in rates_az if not r["needs_backing"]]
        for label, a, b in kinds:
            page(f"for/{slug(label)}.md", f"Discounts and promo codes for {label}, 2027",
                 f"{len(a) + len(b)} discounts on {label} for startups in 2027, from {names([r['tool'] for r in a] + [r['company'] for r in b], 4)}.",
                 [f"**{many(len(a) + len(b), 'discount', 'discounts')} that hold now. Updated {updated}.**", "", "[All discounts and codes](../README.md)", ""]
                 + (["## Codes, discounts and sales", ""] + code_rows(a) + [""] if a else []) + (["## Startup rates", ""] + rate_rows(sorted(b, key=lambda r: r['company'].lower())) + [""] if b else []))
        ending = sorted([r for r in codes + rates if r.get("ends_on")], key=lambda r: r["ends_on"])
        readme = [f"# {me['title']}", "",
                  "What startups pay less for, right now: codes and discounts anyone starting out can use, and the lower prices software companies keep for young companies.", "",
                  f"**{many(len(codes), 'code or discount', 'codes and discounts')} and {many(len(rates), 'startup rate', 'startup rates')} that hold now. Updated {updated}.**", "", how, "",
                  "A code is on the page its row links to, with the plan it works on. Most discounts are for new customers and for a set time: look at the price after it before you choose.", "",
                  "By what you need: " + ", ".join(f"[{label[0].upper() + label[1:]}](for/{slug(label)}.md) ({len(a) + len(b)})" for label, a, b in kinds), ""]
        if ending:
            readme += ["## Ending soon", "", "| Tool | You pay less | Last day |", "|---|---|---|"] + [
                f"| [{text(r.get('tool') or r['company'])}]({link(r['url'])}) | {text(short(r.get('saving') or r['offer'], 120))} | {day(r['ends_on'])} |" for r in ending[:20]] + [""]
        readme += ["## Codes, discounts and sales that hold now", ""] + code_rows(codes) + [""]
        readme += [f"## Startup rates that need no investor ({len(no_investor)})", ""] + rate_rows(no_investor) + [""]
        backed = [r for r in rates_az if r["needs_backing"]]
        readme += [f"## Startup rates for companies with an investor, an accelerator or a referral ({len(backed)})", ""] + rate_rows(backed) + [""]
        asked = [x for r in rates_az for x in [r] if r["answers"] and r["company"] in ("HubSpot", "Notion", "Slack", "Intercom", "QuickBooks (Intuit)", "Xero", "Apollo.io", "Typeform", "Framer", "Linear", "Attio", "DocuSign", "JetBrains", "Zoom")]
        if asked:
            readme += ["## Questions people ask", ""] + questions(asked, level="###", limit=1)
        readme += ["## Guides", "", f"- [Every code and discount, by tool]({link('/promo-codes')})", f"- [New Year deals on startup software]({link('/new-year-deals')})",
                   f"- [What your whole stack costs, and what you can take off it]({link('/stack-calculator')})", f"- [New discounts by email, free]({link('/newsletter')})", ""] + foot
        written["README.md"] = "\n".join(readme)

    if len(written["README.md"]) > 100_000:
        sys.exit("the front page is longer than an assistant reads: keeping the last list")

    def plain(r):
        keep = {k: r[k] for k in ("company", "program", "tool", "offer", "saving", "offer_self_funded", "who", "needs_backing", "category", "countries", "conditions", "lasts", "has_code", "ends_on", "checked") if k in r}
        return {**keep, "url": link(r["url"])}
    written["data/offers.json"] = json.dumps({"source": f"StartupPerks ({SITE})", "license": "CC BY 4.0", "updated": today, "offers": [plain(r) for r in main_rows]}, indent=1, ensure_ascii=False) + "\n"
    pages = f"https://{OWNER}.github.io/{me['repo']}/"
    written["data/pages.txt"] = "\n".join([pages] + [pages + p[:-3] + ".html" for p in written if p.endswith(".md") and p != "README.md"]) + "\n"

    for path, body in written.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(body)
    # A page whose offers are gone goes too: an old one would show closed offers as open.
    for folder in ("who", "for", "companies", "platforms"):
        full = os.path.join(ROOT, folder)
        for name in os.listdir(full) if os.path.isdir(full) else []:
            if name.endswith(".md") and f"{folder}/{name}" not in written:
                os.remove(os.path.join(full, name))
    print(f"{me['title']}: {len(main_rows)} offers, {len([p for p in written if p.endswith('.md')])} pages, front page {len(written['README.md']):,} characters")


if __name__ == "__main__":
    main()
