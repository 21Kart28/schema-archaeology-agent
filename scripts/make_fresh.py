"""Build the second hard database: data/fresh.sqlite.

The back office of a made-up town, Hollis Ferry, after twenty years and two
software vendors. The land, permit and finance system from 2003 has short
lower-case names (parcl, pmts, vchr). The counter system from 2014 does water
bills, citations, bookings and receipts and has names like tAcct and tBkg.
28 tables, no declared foreign keys.

It is as hard as merged.sqlite for the same kinds of reasons, with other content:

- Both systems number people, places and staff from 1, so most references fit
  several tables. parcl.own fits tCust as well as it fits names.
- Some names mislead. pmts holds permits, not payments. tCite.LocNo is a parcel,
  not a service location. tRead.MtrRef is the number of the meter's radio, not
  the meter's key.
- 11 of the 20 planted problems only show across two or more tables. Many sit
  next to rows that look just as wrong but aren't, and the database's own notes
  (memo) and code table (cds) say why. Those are the [[traps]] in
  ground_truth/fresh.toml.

It was built after everything else had been measured, apart from the work on the
agent and without knowledge of what would be tested on it. No model had been run
on it when it was frozen, and a test compares its content with a fingerprint.

The tables are in fresh_schema.py, the planted problems in fresh_issues.py.
Everything comes from one random seed, so the file is identical every time.
tests/test_fresh.py checks it against ground_truth/fresh.toml.
"""

import random
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from fresh_issues import plant
from fresh_schema import (CDS, FIRST, INDEXES, LAST, MEMO, SCHEMA, STREETS, SUPPLIES, TOWNS,
                          TRADES)

DATA = Path(__file__).resolve().parent.parent / "data"

LAST_DAY = date(2024, 12, 31)
# meters are read and billed every other month
CYCLES = [date(year, month, 1) for year in (2022, 2023, 2024) for month in (2, 4, 6, 8, 10, 12)]
# base charge and price per unit. All money is in steps of 0.25, so sums are exact.
RATES = {"RES": [("2021-07-01", 18.0, 0.5), ("2023-07-01", 21.0, 0.75), ("2024-07-01", 22.5, 1.0)],
         "COM": [("2021-07-01", 45.0, 0.75), ("2023-07-01", 52.5, 1.0), ("2024-07-01", 55.0, 1.25)]}


def workday(d):
    """Saturdays and Sundays become Monday."""
    return d + timedelta(days=max(0, 7 - d.weekday()) if d.weekday() > 4 else 0)


def some_day(rng, first, last):
    return workday(first + timedelta(days=rng.randrange((last - first).days)))


def fill(conn, table, rows):
    marks = ", ".join("?" * len(rows[0]))
    conn.executemany(f"INSERT INTO {table} VALUES ({marks})",
                     [[v.isoformat() if isinstance(v, date) else v for v in row] for row in rows])


def numbered(rng, rows, start=1):
    """Give each row a document number. Some numbers are skipped, like in any
    real system (spoiled forms). Planted rows can use the free ones."""
    number, out = start, []
    for row in rows:
        out.append((number, *row))
        number += 2 if rng.random() < 0.015 else 1
    return out


def file_name(name):
    """The old system writes people as LAST, FIRST."""
    first, last = name.split(" ")
    return f"{last}, {first}".upper()


# --------------------------------------------------------------- staff and books

def build_staff(conn, rng, people):
    """90 employees and 90 logins. Both are numbered from 1, in different orders."""
    names = ["Administration", "Finance", "Permits & Inspection", "Public Works", "Water",
             "Parks & Recreation", "Code Enforcement", "Clerk's Office", "Fire"]
    staff = {"Finance": ["Cashier"] * 5 + ["Accountant"] * 4,
             "Permits & Inspection": ["Permit Tech"] * 4 + ["Inspector"] * 7,
             "Public Works": ["Crew"] * 8, "Water": ["Field Tech"] * 6,
             "Parks & Recreation": ["Parks Supervisor"] * 3 + ["Parks Clerk"] * 4 + ["Crew"] * 8,
             "Code Enforcement": ["Code Officer"] * 5, "Fire": ["Firefighter"] * 6}
    dno = dict(zip(names, rng.sample(range(1, 10), 9)))
    enos = iter(rng.sample(range(1, 91), 90))
    rows, head, by_title, initials = [], {}, defaultdict(list), set()

    def hire(title, dept, boss, limit=None):
        eno, name = next(enos), people.pop()
        # a login is the first letter and the last name, and no two are the same
        while (name.split(", ")[0], name.split(", ")[1][0]) in initials:
            name = people.pop()
        initials.add((name.split(", ")[0], name.split(", ")[1][0]))
        hired = date(1995, 3, 1) + timedelta(days=rng.randrange(9400))
        rows.append([eno, name, title, dno[dept], boss, workday(hired), None, limit])
        by_title[title].append(eno)
        return eno

    top = None
    for dept in names:
        head[dept] = hire("Director", dept, top, 250000 if dept == "Administration" else None)
        top = top or head[dept]
    limits = [25000, 100000, 10000, 50000, 25000, 10000, 5000, 2500, 25000]
    managers = {dept: hire("Manager", dept, head[dept], limit)
                for dept, limit in zip(names, limits)}
    for dept, titles in staff.items():
        for title in titles:
            hire(title, dept, managers[dept])
    # clerks fill the remaining places. The last five have left, nothing refers to them.
    for i in range(90 - len(rows)):
        hire("Clerk", names[i % 9], managers[names[i % 9]])
        if len(rows) > 85:
            rows[-1][6] = some_day(rng, date(2022, 2, 1), date(2024, 10, 1))
    fill(conn, "pers", sorted(rows))
    fill(conn, "dept", sorted((dno[d], d, head[d]) for d in names))

    # ten logins belong to no person, ten people have none: five of the crew and
    # the five who left
    keys = iter(rng.sample(range(1, 91), 90))
    without = {row[0] for row in rows if row[6]} | set(by_title["Crew"][:5])
    users, login_of = [], {}
    for row in rows:
        if row[0] not in without:
            first, last = row[1].split(", ")[::-1]
            login_of[row[0]] = next(keys)
            users.append((login_of[row[0]], (first[0] + last).lower(), row[0]))
    kiosks = [next(keys) for _ in range(10)]
    users += [(key, f"svc_{name}", None) for key, name in zip(kiosks, [
        "web", "kiosk1", "kiosk2", "phone", "train1", "train2", "report", "backup", "import",
        "admin"])]
    fill(conn, "tUser", sorted(users))
    return {"dno": dno, "title": by_title, "login": login_of, "svc": kiosks[:4],
            "limit": {row[0]: row[7] for row in rows if row[7]}}


def build_accounts(conn):
    groups = {10000: ("Assets", "A", ["Cash", "Receivables", "Land", "Vehicles"]),
              41000: ("Taxes", "R", ["Property tax", "Hotel tax"]),
              42000: ("Permits and fees", "R",
                      ["Building permits", "Plan review", "Trade permits"]),
              43000: ("Fines", "R", ["Parking fines", "Property fines"]),
              44000: ("Parks", "R", ["Hall rental", "Field rental"]),
              45000: ("Water", "R", ["Water sales"]),
              51000: ("Supplies", "E", ["Office supplies", "Fuel", "Chemicals", "Uniforms"]),
              52000: ("Services", "E", ["Contract services", "Software", "Legal", "Printing"]),
              53000: ("Capital", "E", ["Street works", "Water mains", "Buildings"])}
    rows, expense = [], []
    for number, (name, kind, subs) in groups.items():
        rows.append((number, name, kind, None))
        for i, sub in enumerate(subs, 1):
            rows.append((number + 100 * i, sub, kind, number))
            if kind == "E" and number < 53000:
                expense.append(number + 100 * i)
    fill(conn, "glac", rows)
    return expense


# ------------------------------------------------------------- people and places

def build_land(conn, rng, people):
    """Names (owners, contractors, others), parcels, and the counter system's
    own customer file, in which many of the same people exist under other numbers."""
    nids, keys = iter(rng.sample(range(1, 2201), 2200)), iter(rng.sample(range(1, 2201), 2200))
    names, cust_rows, cust_of = {}, [], {}
    phones = iter(rng.sample(range(10**4), 2200))

    def add_name(name, kind, addr):
        nid = next(nids)
        names[nid] = (nid, name, kind, addr)
        return nid

    def customer(nid=None):
        """The customer for a name on file, or a new person who isn't on file."""
        if nid in cust_of:
            return cust_of[nid]
        key = next(keys)
        if nid:
            last, first = names[nid][1].title().split(", ")
            cust_of[nid] = key
        name = f"{first} {last}" if nid else plain.pop()
        cust_rows.append((key, name, f"555-{next(phones):04d}", nid))
        return key

    # everybody is either in the name file or not, never in both by accident
    plain = [p.title().split(", ")[1] + " " + p.title().split(", ")[0] for p in people[:1700]]
    filed = people[1700:]
    firms = rng.sample([f"{last} {trade}".upper() for last in LAST for trade in TRADES], 130)
    contractors = [add_name(firm, "C", f"PO Box {100 + i}") for i, firm in enumerate(firms)]
    town = add_name("TOWN OF HOLLIS FERRY", "O", "1 Main St")

    addresses = [f"{n} {street}" for street in STREETS for n in range(2, 120, 3)]
    addresses = iter(rng.sample(addresses, 1100))
    apns = iter(f"{a:02d}-{b:03d}-{c:03d}" for a, b, c in sorted(
        {(rng.randint(1, 40), rng.randint(1, 60), rng.randint(1, 50)) for _ in range(1300)}))
    numbers = iter(rng.sample(range(1, 1021), 1020))
    owners, parcels = [], {}

    def add_parcel(own, built, since=None, split=None, apn=None, acres=None, situs=None):
        pid = next(numbers)
        parcels[pid] = [pid, apn or next(apns), situs or next(addresses), own, names[own][1][:4],
                        acres or rng.randint(1, 12) * 0.25, built, "A",
                        since or some_day(rng, date(1960, 1, 1), date(2003, 1, 1)), split]
        return pid

    for i in range(980):
        if i < 12:
            add_parcel(town, rng.randint(1930, 2003), acres=rng.randint(4, 60) * 0.25)
            continue
        if i < 860 or not owners:
            owners.append(add_name(filed.pop(), "O", None))
        own = owners[-1] if i < 860 else rng.choice(owners)
        pid = add_parcel(own, 0 if i >= 850 else rng.randint(1890, 2003))
        if i < 860:
            # half of the owners live there, the others somewhere else
            home = parcels[pid][2] if rng.random() < 0.5 else f"{rng.randint(1, 9999)} Oxbow Pike"
            names[own] = (*names[own][:3], home)
    # 14 empty parcels were split into two or three new ones
    everything = list(parcels)
    retired = {}
    for pid in everything[-14:]:
        parts = [rng.randint(2, 6) * 0.25 for _ in range(rng.randint(2, 3))]
        when = some_day(rng, date(2022, 9, 1), date(2023, 10, 1))
        parcels[pid][5], parcels[pid][7], parcels[pid][8] = sum(parts), "R", when
        retired[pid] = when
        for i, acres in enumerate(parts, 1):
            lot = 901 + len(parcels) - len(everything)
            add_parcel(parcels[pid][3], 0, when, pid, f"{parcels[pid][1][:7]}{lot}", acres,
                       f"{int(parcels[pid][2].split()[0]) * 100 + i} "
                       + parcels[pid][2].split(" ", 1)[1])
    while filed and len(names) < 2200:
        add_name(filed.pop(), "X", f"{rng.randint(1, 999)} {rng.choice(STREETS)}")
    fill(conn, "names", sorted(names.values()))
    fill(conn, "parcl", sorted(parcels.values()))
    return {"names": names, "customer": customer, "cust_rows": cust_rows, "town": town,
            "contractors": contractors, "parcels": parcels, "retired": retired,
            "built": everything[12:850], "public": everything[:12]}


# ----------------------------------------------------------------------- permits

def build_permits(conn, rng, land, staff):
    accounts = {"BLD": 42100, "PLN": 42200, "ISS": 42100, "ELP": 42300, "RFP": 42300, "FNP": 42300}
    permits, tech = staff["dno"]["Permits & Inspection"], staff["title"]["Permit Tech"]
    fill(conn, "feesch", [
        (code, name, basis, rate, accounts[code], permits) for code, name, basis, rate in [
            ("BLD", "Building fee", "V", 8), ("PLN", "Plan review", "P", 75),
            ("ISS", "Issuance", "F", 35), ("ELP", "Electrical permit", "F", 65),
            ("RFP", "Roofing permit", "F", 90), ("FNP", "Fence permit", "F", 40)]])
    inspections = {"AC": ["FTG", "FRM", "FIN"], "AL": ["FRM", "WIR", "FIN"], "RF": ["FIN"],
                   "EL": ["WIR", "FIN"], "GR": ["FTG", "FIN"], "FN": []}
    fixed = {"RF": ("RFP", 90), "EL": ("ELP", 65), "FN": ("FNP", 40)}
    built = land["built"] + land["public"]
    empty = [pid for pid, row in land["parcels"].items() if row[6] == 0]
    days = sorted(some_day(rng, date(2022, 1, 3), LAST_DAY) for _ in range(3000))
    rows, fees, visits, receipts = [], [], [], []
    for pno, applied in enumerate(days, 1):
        kind = rng.choice(["AC", "AL", "AL", "RF", "RF", "EL", "EL", "FN"])
        pid = rng.choice(built)
        if rng.random() < 0.11:
            # empty land. Retired parcels only before the split, new ones only after it.
            pid = rng.choice(empty if rng.random() < 0.6 else list(land["retired"]))
            kind = rng.choice(["GR", "FN"])
            row = land["parcels"][pid]
            too_late = row[7] == "R" and applied > row[8] - timedelta(days=60)
            too_early = row[9] and applied < row[8]
            if too_late or too_early:
                pid, kind = rng.choice(built), "RF"
        contractor = rng.choice(land["contractors"]) if kind != "FN" or rng.random() < 0.4 else None
        applicant = contractor if contractor and rng.random() < 0.4 else land["parcels"][pid][3]
        value = rng.randint(2, {"FN": 12, "EL": 15, "RF": 30}.get(kind, 90)) * 1000
        amounts = [("BLD", value // 1000 * 8), ("PLN", value // 1000 * 6), ("ISS", 35)] \
            if kind in ("AC", "AL", "GR") else [fixed[kind], ("ISS", 35)]
        fees += [(pno, seq, code, amount) for seq, (code, amount) in enumerate(amounts, 1)]
        total = sum(amount for _, amount in amounts)
        issued = workday(applied + timedelta(days=rng.randint(2, 30)))
        if issued > LAST_DAY or rng.random() < 0.04:
            status = "A" if issued > LAST_DAY else "W"
            rows.append((pno, kind, pid, applicant, contractor, None, applied, None, None, value,
                         total, status))
            continue
        receipts.append((issued, "P", pno, total))
        day, stopped = issued, rng.random() < 0.1
        for step in inspections[kind]:
            previous = None
            while True:
                day = workday(day + timedelta(days=rng.randint(5, 40)))
                if day > LAST_DAY or stopped and step == "FIN":
                    stopped = True
                    break
                failed = rng.random() < 0.15
                visits.append([day, pno, step, rng.choice(staff["title"]["Inspector"]),
                               "F" if failed else "P", previous])
                previous = visits[-1]
                if not failed:
                    break
            if stopped:
                break
        if kind == "FN":
            day = workday(issued + timedelta(days=rng.randint(10, 60)))
            stopped = day > LAST_DAY
        rows.append((pno, kind, pid, applicant, contractor, rng.choice(tech), applied, issued,
                     None if stopped else day, value, total, "I" if stopped else "F"))
    fill(conn, "pmts", rows)
    fill(conn, "pmtfee", fees)
    visits.sort(key=lambda v: (v[0], v[1]))
    number = {id(v): i for i, v in enumerate(visits, 1)}
    fill(conn, "insp", [(number[id(v)], v[1], v[2], v[0], v[3], v[4],
                         number[id(v[5])] if v[5] else None) for v in visits])
    return receipts


# --------------------------------------------------------------- vendors and checks

def build_payables(conn, rng, staff, expense):
    vendors = rng.sample([f"{last} {trade}" for last in LAST for trade in SUPPLIES], 240)
    fill(conn, "vend", [(i + 1, name, rng.choice(TOWNS)) for i, name in enumerate(vendors)])
    limit = staff["limit"]
    # what is bought, before it gets a number: (date, vendor, invoice, kind, amount, held back)
    bought, invoice = [], rng.sample(range(10000, 99999), 3200)
    for i, vno in enumerate(rng.choices(range(1, 201), k=2700)):
        when = some_day(rng, date(2022, 1, 3), LAST_DAY)
        bought.append((when, vno, f"{when:%y}-{invoice[i]}", "R",
                       rng.randrange(150, 30000) * 0.25, 0))
    for vno in range(201, 213):
        # rent, cleaning, software: the same contract and amount every month
        amount = rng.randrange(400, 6000) * 0.25
        bought += [(workday(date(y, m, 3)), vno, f"K-{2000 + vno}", "S", amount, 0)
                   for y in (2022, 2023, 2024) for m in range(1, 13)]
    for i in range(330):
        when, amount = some_day(rng, date(2022, 1, 3), LAST_DAY), rng.randrange(40, 900) * 100
        bought.append((when, rng.randint(213, 240), f"PE-{invoice[2700 + i]}", "C", amount,
                       amount / 10))
    # no vendor sends two different invoices for the same amount by accident
    amounts = {(b[1], b[4]): b for b in bought if b[3] != "S"}
    bought = [b for b in bought if b[3] == "S"] + list(amounts.values())
    bought.sort(key=lambda b: (b[0], b[1], b[2]))
    rows, lines, checks = [], [], []
    for vch, when, vno, number, kind, amount, held in numbered(rng, bought):
        signer = rng.choice([e for e in limit if limit[e] >= amount])
        paid = when < date(2024, 12, 1)
        rows.append((vch, vno, number, kind, when, amount, held, signer, "P" if paid else "O"))
        accounts = [rng.choice([53100, 53200, 53300])] if kind == "C" else \
            rng.sample(expense, 1 if amount < 40 else rng.randint(1, 3))
        rest = amount
        for ln, gl in enumerate(accounts, 1):
            part = rest if ln == len(accounts) else int(rest / 2 * 4) / 4
            rest -= part
            lines.append((vch, ln, gl, rng.randint(1, 9), part))
        if not paid:
            continue
        written = workday(when + timedelta(days=rng.randint(7, 28)))
        if rng.random() < 0.02:
            checks.append((written, vch, amount - held, "V", None))
            written = workday(written + timedelta(days=rng.randint(5, 20)))
        cleared = workday(written + timedelta(days=rng.randint(2, 25)))
        still_out = cleared > LAST_DAY
        checks.append((written, vch, amount - held, "O" if still_out else "C",
                       None if still_out else cleared))
    fill(conn, "vchr", rows)
    fill(conn, "vchrln", lines)
    checks.sort(key=lambda c: (c[0], c[1]))
    fill(conn, "chk", [(ckno, vch, when, amount, status, cleared) for
                       ckno, when, vch, amount, status, cleared in numbered(rng, checks, 70001)])


# ----------------------------------------------------------------- water billing

def charge(rate, when, used):
    base, unit = [(b, u) for start, b, u in RATES[rate] if start <= when.isoformat()][-1]
    return base + used * unit


def build_water(conn, rng, land):
    fill(conn, "tRate", [(code, *row) for code, rows in RATES.items() for row in rows])
    # one to four units per building. A location is a unit with its own meter.
    units = []
    for pid in land["built"] + land["public"]:
        count = rng.choice([2, 2, 3, 4]) if rng.random() < 0.14 else 1
        apn, situs = land["parcels"][pid][1:3]
        units += [(pid, apn, f"{situs} Unit {n}" if count > 1 else situs, count)
                  for n in range(1, count + 1)]
    locations = rng.sample(range(1, len(units) + 1), len(units))
    fill(conn, "tSvcLoc", sorted((loc, apn, address) for loc, (_, apn, address, _)
                                 in zip(locations, units)))
    radios = iter(rng.sample(range(1, len(units) + 71), len(units) + 70))
    keys = iter(rng.sample(range(1, len(units) + 71), len(units) + 70))
    meters, accounts, reads, state = [], [], [], []
    numbers = iter(rng.sample(range(1, 1601), 1600))

    def new_meter(loc, installed):
        meters.append([next(keys), next(radios), loc, installed, None])
        return meters[-1]

    def open_account(loc, pid, count, since):
        """The owner's own account, or a tenant's. For some tenants the bill
        goes to the landlord."""
        own = land["parcels"][pid][3]
        lives_here = land["names"][own][3] == land["parcels"][pid][2]
        landlord = None
        if own == land["town"]:
            customer, landlord = land["customer"](), own
        elif lives_here and count == 1 and since.year < 2022:
            customer = land["customer"](own)
        else:
            customer = land["customer"]()
            landlord = own if count > 1 or rng.random() < 0.3 else None
        accounts.append([next(numbers), customer, loc, "COM" if pid % 9 == 0 else "RES", since,
                         None, landlord])
        return accounts[-1]

    replaced = set(rng.sample(range(40, len(units)), 58))
    moved = set(rng.sample(range(40, len(units)), 230)) - replaced
    for i, (loc, (pid, _, _, count)) in enumerate(zip(locations, units)):
        since = some_day(rng, date(2005, 1, 1), date(2021, 11, 1))
        dial = rng.randint(98000, 99800) if rng.random() < 0.03 else rng.randint(200, 88000)
        # twelve locations are empty. Their meters are read all the same.
        account = None if 20 <= i < 32 else open_account(loc, pid, count, since)
        state.append({"loc": loc, "pid": pid, "count": count, "account": account, "dial": dial,
                      "meter": new_meter(loc, since), "moves": rng.randrange(3, 15) if i in moved
                      else None, "swap": rng.randrange(3, 15) if i in replaced else None})
    bills = []
    for c, first in enumerate(CYCLES):
        billed = workday(first + timedelta(days=5))
        for s in state:
            read_on = workday(first + timedelta(days=rng.randrange(3)))
            account, meter, before = s["account"], s["meter"], s["dial"]
            used = 0 if not account else rng.randint(100, 500) if account[3] == "COM" \
                else rng.randint(15, 110)
            now = (before + used) % 100000
            reads.append((read_on, meter[1], now, "O" if now < before else
                          "E" if rng.random() < 0.02 else "A"))
            s["dial"] = now
            if not account:
                continue
            code = "R"
            if s["moves"] == c:
                code, account[5] = "F", first - timedelta(days=rng.randint(4, 25))
            bill = [account[0], meter[0], code, billed, before, now, used,
                    charge(account[3], billed, used), "O", None]
            if code == "R" and used and now > before and rng.random() < 0.006:
                # the first bill was based on a wrong reading and was replaced
                off = rng.randint(20, 90)
                wrong = [*bill[:5], now + off, used + off,
                         charge(account[3], billed, used + off), "X", None]
                bills.append(wrong)
                bill[2], bill[3], bill[9] = "A", workday(billed + timedelta(days=9)), wrong
            bills.append(bill)
            if s["moves"] == c:
                s["account"] = open_account(s["loc"], s["pid"], s["count"],
                                            account[5] + timedelta(days=1))
            if s["swap"] == c:
                meter[4] = read_on + timedelta(days=1)
                s["meter"], s["dial"] = new_meter(s["loc"], meter[4]), 0
    # the bills of a cycle are numbered by account, reissued ones at the end
    bills.sort(key=lambda b: (b[3], b[0]))
    bill_rows = numbered(rng, bills)
    number = {id(b): row[0] for b, row in zip(bills, bill_rows)}

    # Who pays: the landlord if there is one. A landlord with several units
    # often settles them with a single card payment.
    receipts, together = [], defaultdict(list)
    payer = {a[0]: (a[6], a[1]) for a in accounts}
    for bill in bills:
        if bill[8] == "X" or bill[3] > date(2024, 12, 1) and rng.random() < 0.6 \
                or rng.random() < 0.008:
            continue
        together[bill[3], payer[bill[0]][0] or -payer[bill[0]][1]].append(bill)
    for (billed, _), group in together.items():
        card = object() if len(group) > 1 and rng.random() < 0.7 else None
        when = billed + timedelta(days=rng.randint(3, 24))
        for bill in group if when <= LAST_DAY else []:
            bill[8] = "P"
            if len(group) == 1 and rng.random() < 0.03 and bill[7] >= 40:
                part = int(bill[7] / 3)
                receipts += [(when - timedelta(days=2), "U", number[id(bill)], part),
                             (when, "U", number[id(bill)], bill[7] - part)]
            else:
                receipts.append((when, "U", number[id(bill)], bill[7], card))
    fill(conn, "tAcct", sorted(accounts))
    fill(conn, "tMtr", sorted(meters))
    reads.sort(key=lambda r: (r[0], r[1]))
    fill(conn, "tRead", [(i, radio, when, value, code) for i, (when, radio, value, code)
                         in enumerate(reads, 1)])
    fill(conn, "tBill", [(number[id(b)], *b[:9], number[id(b[9])] if b[9] else None)
                         for b in bills])
    return receipts


# ---------------------------------------------------------- citations and bookings

def build_citations(conn, rng, land, staff):
    offences = [("P101", "Expired meter", 25, 43100), ("P102", "No parking zone", 40, 43100),
                ("P103", "Blocking a driveway", 60, 43100), ("P104", "Fire hydrant", 100, 43100),
                ("N201", "Tall grass and weeds", 75, 43200), ("N202", "Trash left out", 50, 43200),
                ("N203", "Noise after 10 pm", 120, 43200), ("N204", "Dog off leash", 45, 43200),
                ("N205", "Snow not cleared", 35, 43200), ("N206", "Junk vehicle", 150, 43200)]
    fill(conn, "tOffense", offences)
    fine = {code: amount for code, _, amount, _ in offences}
    known = [row[0] for row in land["cust_rows"]]
    offenders = rng.sample(known, 270) + [land["customer"]() for _ in range(150)]
    names = {row[0]: row[1] for row in land["cust_rows"]}
    days = sorted(date(2022, 1, 3) + timedelta(days=rng.randrange(1080)) for _ in range(1700))
    rows, receipts, last = [], [], {}
    for number, when in enumerate(days, 1):
        code, who = rng.choice(offences)[0], rng.choice(offenders)
        again = (who, code) in last and (when - last[who, code]).days <= 365
        last[who, code] = when
        pid = rng.choice(land["built"])
        amount = fine[code] * (2 if again else 1)
        status = "D" if rng.random() < 0.05 else "O" if rng.random() < 0.15 else "P"
        paid = when + timedelta(days=rng.randint(1, 45))
        if status == "P" and paid > LAST_DAY:
            status = "O"
        if status == "P":
            receipts.append((paid, "C", number, amount))
        rows.append((number, when, code, pid, land["parcels"][pid][2].upper(), who,
                     names[who].upper(),
                     rng.choice(staff["title"]["Code Officer"]), "Y" if again else "N", amount,
                     status))
    fill(conn, "tCite", rows)
    return receipts


def build_bookings(conn, rng, land, staff):
    sites = [("Riverside Center", ["Main Hall", "Room A", "Room B", "Kitchen"], "N", 40),
             ("Grange Hall", ["Ballroom", "Studio"], "N", 55),
             ("Veterans Park", ["Pavilion", "Field 1", "Field 2"], "Y", 15),
             ("Old Mill Pool", ["Lap Lanes", "Shallow End"], "Y", 20)]
    single = [("Depot Meeting Room", "N", 25), ("Library Annex", "N", 30), ("Skate Park", "Y", 10)]
    keys, managers = iter(rng.sample(range(1, 21), 20)), staff["title"]["Parks Supervisor"]
    apn = iter(land["parcels"][pid][1] for pid in land["public"])
    rows, spaces = [], []

    def add(name, parent, parcel, shared, rate):
        key = next(keys)
        account = 44200 if shared == "Y" else 44100
        rows.append((key, name, parent, parcel, shared, rate, account,
                     staff["login"][rng.choice(managers)]))
        return key

    for site, parts, shared, rate in sites:
        parcel = next(apn)
        # a site with parts is never booked as a whole
        parent = add(site, None, parcel, shared, None)
        spaces += [(add(f"{site} {part}", parent, parcel, shared, rate), shared, rate)
                   for part in parts]
    spaces += [(add(name, None, next(apn), shared, rate), shared, rate)
               for name, shared, rate in single]
    fill(conn, "tFac", sorted(rows))

    # Three blocks a day. A space that isn't shared is booked once per block, and
    # nobody books two places at the same time.
    known = [row[0] for row in land["cust_rows"]]
    clients = rng.sample(known, 200) + [land["customer"]() for _ in range(100)]
    clerks = [staff["login"][e] for e in staff["title"]["Parks Clerk"]]
    blocks, taken, bookings = [(9, 12), (13, 16), (17, 21)], set(), []
    days = (LAST_DAY - date(2022, 1, 3)).days

    def book(space, day, block, who, first):
        fac, shared, rate = space
        if day > LAST_DAY or (who, day, block) in taken \
                or shared == "N" and (fac, day, block) in taken:
            return None
        start = datetime(day.year, day.month, day.day, block[0]) + timedelta(
            minutes=30 * rng.randrange(2))
        end = datetime(day.year, day.month, day.day, block[1]) - timedelta(
            minutes=30 * rng.randrange(2))
        status = "X" if rng.random() < 0.06 else "C"
        if status == "C":
            taken.update({(fac, day, block), (who, day, block)})
        bookings.append([start, fac, who, end, (end - start).seconds / 3600 * rate,
                         status, rng.choice(clerks), first,
                         first[8] if first else start - timedelta(days=rng.randint(1, 60))])
        return bookings[-1]

    while len(bookings) < 3000:
        space, block, who = rng.choice(spaces), rng.choice(blocks), rng.choice(clients)
        day = date(2022, 1, 3) + timedelta(days=rng.randrange(days))
        first = book(space, day, block, who, None)
        if first and rng.random() < 0.05:
            # the same group every week
            for week in range(1, rng.randint(4, 12)):
                book(space, day + timedelta(days=7 * week), block, who, first)
    # numbered in the order in which they were made, a series all at once
    bookings.sort(key=lambda b: (b[8], b[0], b[1]))
    numbers = numbered(rng, bookings)
    number = {id(b): row[0] for b, row in zip(bookings, numbers)}
    receipts = []
    rows = []
    for b in bookings:
        start, fac, who, end, fee, status, clerk, first, _ = b
        rows.append((number[id(b)], fac, who, f"{start:%Y-%m-%d %H:%M}", f"{end:%Y-%m-%d %H:%M}",
                     fee, status, clerk, number[id(first)] if first else None))
        if status == "C":
            receipts.append((start.date() - timedelta(days=rng.randint(0, 20)), "R", rows[-1][0],
                             fee))
    fill(conn, "tBkg", rows)
    return receipts


def build_receipts(conn, rng, staff, receipts):
    """Everything the counter took in, in the order of the days."""
    receipts = sorted(receipts, key=lambda r: r[:3])
    cashiers = [staff["login"][e] for e in staff["title"]["Cashier"]]
    codes = iter(rng.sample(range(10**6, 10**7), len(receipts)))
    cards, rows = {}, []
    for when, source, ref, amount, *card in receipts:
        shared = card[0] if card else None
        tender = "CC" if shared else rng.choice(["CA", "CK", "CK", "CC", "CC", "CC"])
        auth = str(next(codes)) if tender == "CC" else None
        # the website and the kiosks only take cards
        cashier = rng.choice(cashiers + staff["svc"] if tender == "CC" else cashiers)
        if shared:
            auth, cashier = cards.setdefault(shared, (auth, cashier))
        rows.append((when, source, ref, amount, tender, auth, cashier))
    fill(conn, "tRcpt", numbered(rng, rows))


def main(path=DATA / "fresh.sqlite"):
    path = Path(path)
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    fill(conn, "cds", CDS)
    fill(conn, "memo", [(i, *note) for i, note in enumerate(MEMO, 1)])
    rng = random.Random(2003)
    # no two people get the same name by accident
    people = [file_name(n) for n in rng.sample([f"{first} {last}" for first in FIRST for last in LAST], 3900)]
    staff = build_staff(conn, rng, people)
    expense = build_accounts(conn)
    land = build_land(conn, rng, people)
    receipts = build_permits(conn, rng, land, staff)
    build_payables(conn, rng, staff, expense)
    receipts += build_water(conn, rng, land)
    receipts += build_citations(conn, rng, land, staff)
    receipts += build_bookings(conn, rng, land, staff)
    # The rest of the customer file: people from the name file who bought a
    # permit or a pool pass at some point.
    others = [nid for nid, row in land["names"].items() if row[2] == "X"]
    for nid in others[:2200 - len(land["cust_rows"])]:
        land["customer"](nid)
    fill(conn, "tCust", sorted(land["cust_rows"]))
    build_receipts(conn, rng, staff, receipts)
    for i, columns in enumerate(INDEXES, 1):
        conn.execute(f"CREATE INDEX x{i:02d} ON {columns}")
    plant(conn, rng)
    conn.commit()
    conn.close()
    return path


if __name__ == "__main__":
    print(f"wrote {main()}")
