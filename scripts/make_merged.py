"""Build the hard database: data/merged.sqlite.

Two made-up distributors merged, and both of their systems were dumped into
one database. Harlan Supply ran a 1990s system with six-letter table names
(CUSMAS, ORDHED). Brightwater Parts ran a newer one with module prefixes
(AR_CUST, SO_HDR). A few tables were added after the merger (XREF_CUST,
FRT_BILL). 44 tables, no declared foreign keys.

What makes it hard, compared with heldout.sqlite:

- Both companies numbered everything from 1, so a column of customer, vendor,
  item or employee numbers fits several tables. Only the rows tell them apart:
  PO_HDR.VEND fits Brightwater's own vendor table without a single orphan, but
  the vendor names on the orders are the ones in Harlan's.
- Some columns say one thing and hold another (SO_HDR.DEPT is a warehouse
  site), some point at a second unique column instead of the primary key, and
  some mean different things in different rows, so they refer to no one table.
- 16 of the 30 planted problems only show across two or more tables. Several
  sit next to rows that look just as wrong but aren't, and the database itself
  says why (SYSCOD, SY_CODE, MIG_NOTE or a column like PARCUS). Those are the
  [[traps]] in ground_truth/merged.toml.

It was built because one model had scored 1.00 on heldout.sqlite. It was
finished and frozen before any model was run on it, and a test compares its
content with a fingerprint. If a mistake in the answer key ever has to be
corrected, that goes in the commit message and the results are scored again.

The tables are in merged_schema.py, the planted problems in merged_issues.py.
Everything comes from one random seed, so the file is identical every time.
tests/test_merged.py checks it against the answer key.
"""

import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from make_heldout import FIRST, LAST, PARTS, SUFFIX, TRADES
from merged_issues import plant
from merged_schema import INDEXES, MIG_NOTE, SCHEMA, SY_CODE, SYSCOD

DATA = Path(__file__).resolve().parent.parent / "data"

CITIES = [("Toledo", "OH"), ("Akron", "OH"), ("Erie", "PA"), ("Reading", "PA"), ("Flint", "MI"),
          ("Lansing", "MI"), ("Gary", "IN"), ("Muncie", "IN"), ("Peoria", "IL"), ("Joliet", "IL"),
          ("Racine", "WI"), ("Duluth", "MN"), ("Dubuque", "IA"), ("Omaha", "NE"), ("Tulsa", "OK"),
          ("Waco", "TX"), ("Mobile", "AL"), ("Macon", "GA"), ("Durham", "NC"), ("Utica", "NY")]
# which of Harlan's item classes a part belongs in. Everything else is fluid power.
GROUP_OF = {"bearing": "BEAR", "bushing": "BEAR", "bolt set": "FAST", "coupling": "DRIV",
            "sprocket": "DRIV"}
MATERIALS = ["brass", "steel", "nylon", "bronze", "zinc", "rubber"]
UNITS = ["EA", "EA", "EA", "BX", "CS", "PK"]
# the last day with any activity. Payments due to arrive later aren't in yet.
LAST_DAY = date(2024, 12, 31)
DEPTS = ["Executive", "Sales", "Purchasing", "Accounting", "Payroll", "Legal", "IT", "Marketing",
         "Quality", "Facilities", "Logistics", "Customer Service"]


def day(d):
    return d.isoformat()


def fill(conn, table, rows):
    marks = ", ".join("?" * len(rows[0]))
    conn.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)


def random_days(rng, count):
    """Sorted order dates from 2022 to 2024, so document numbers follow time."""
    return sorted(date(2022, 1, 3) + timedelta(days=rng.randrange(1090)) for _ in range(count))


def pick(rng, choices, count):
    """count different values, as a list."""
    return rng.sample(sorted(choices), count)


def build_shared(conn, rng):
    """Names both companies draw on, and the small tables they share.

    No two people, firms or items get the same name by accident, so the only
    duplicates are the planted ones.
    """
    fill(conn, "SYSCOD", SYSCOD)
    fill(conn, "SY_CODE", SY_CODE)
    fill(conn, "MIG_NOTE", [(i + 1, *note) for i, note in enumerate(MIG_NOTE)])
    names = ["Overland Freight", "Tricity Express", "Quaker Lines", "Bluebird Parcel",
             "Northway Haulage", "Sterling Cartage", "Kestrel Air"]
    prefixes = ["OF", "TX", "QL", "BP", "NH", "SC", "KA"]
    fill(conn, "CARRIER", [(i + 1, n, p) for i, (n, p) in enumerate(zip(names, prefixes))])

    abbreviations = pick(rng, {a + b + c for a in "BDFGKLMNPRST" for b in "AEIOU"
                               for c in "BDFGKLMNPRST"}, 190)
    vendor_names = [f"{pair} {rng.choice(SUFFIX)}" for pair in
                    pick(rng, {f"{last} {trade}" for last in LAST for trade in TRADES}, 190)]
    everyone = {f"{f} {name}" for f in FIRST for name in LAST}
    people = pick(rng, everyone, 270)
    return {
        "carriers": prefixes,
        "people": people,  # 120 work for Harlan, 150 for Brightwater
        "contacts": everyone - set(people),
        "vendors": list(zip(vendor_names, abbreviations)),
        "firms": pick(rng, {f"{a} & {b} {trade}" for a in LAST for b in LAST if a != b
                            for trade in TRADES}, 1300),
        "tax": [f"{n // 10**7}-{n % 10**7:07d}" for n in rng.sample(range(10**8, 10**9), 1300)],
        "goods": pick(rng, {f"{part} {size}mm {m}" for part in PARTS for size in range(10, 100)
                            for m in MATERIALS}, 2450),
    }


def tracking(rng, world, carrier, number):
    return f"{world['carriers'][carrier - 1]}{rng.randrange(10**6, 10**7)}{number:05d}"


# ---------------------------------------------------------------- Harlan Supply

def build_harlan(conn, rng, world):
    fill(conn, "TRMMAS", [("01", "Net 30", 30), ("02", "Net 45", 45), ("03", "Net 60", 60),
                          ("04", "Net 30, EDI customers", 30), ("05", "Net 10", 10)])
    days_of = dict(conn.execute("SELECT TRM, TDAYS FROM TRMMAS"))

    # 120 employees. Employee and badge numbers both run from 1 to 120, in
    # different random orders.
    titles = (["President", "Sales Director"] + ["Warehouse Mgr"] * 8 + ["Sales Mgr"] * 3
              + ["Sales Rep"] * 30 + ["Clerk"] * 37 + ["Picker"] * 40)
    emps = rng.sample(range(1, 121), 120)
    badges = rng.sample(range(1, 121), 120)
    by_title = defaultdict(list)
    for emp, title in zip(emps, titles):
        by_title[title].append(emp)
    rows, badge_of, name_of = [], {}, {}
    for i, (emp, badge, title) in enumerate(zip(emps, badges, titles)):
        whs = by_title["Warehouse Mgr"].index(emp) + 1 if title == "Warehouse Mgr" \
            else rng.randint(1, 8)
        boss = {"President": None, "Sales Director": by_title["President"][0],
                "Warehouse Mgr": by_title["President"][0],
                "Sales Mgr": by_title["Sales Director"][0],
                "Sales Rep": rng.choice(by_title["Sales Mgr"])}.get(
                    title, by_title["Warehouse Mgr"][whs - 1])
        hired = date(2005, 1, 1) + timedelta(days=rng.randrange(6000))
        # the last eight pickers have left. Nothing refers to them.
        left = date(2022, 3, 1) + timedelta(days=rng.randrange(900)) if i >= 112 else None
        rows.append((emp, badge, world["people"][i], title, boss, whs, day(hired),
                     day(left) if left else None))
        badge_of[emp], name_of[emp] = badge, world["people"][i]
    fill(conn, "EMPMAS", sorted(rows))
    reps = by_title["Sales Rep"]
    fill(conn, "WHSMAS", [(i + 1, f"{CITIES[i][0]} DC", by_title["Warehouse Mgr"][i])
                          for i in range(8)])

    # 150 vendors. Brightwater buys from the first 110 of them too, and from 40
    # others, so its vendor numbers run from 1 to 150 as well.
    numbers = rng.sample(range(1, 151), 150)
    fill(conn, "VNDMAS", sorted((n, *v) for n, v in zip(numbers, world["vendors"])))
    world["harlan_vendor"] = {name: n for n, (name, _) in zip(numbers, world["vendors"])}

    # 800 customers. Eight of them are head offices with three branches each.
    numbers = rng.sample(range(1, 801), 800)
    customers, heads = {}, []
    for i, cus in enumerate(numbers):
        name, tax, parent = world["firms"][i], world["tax"][i], None
        city, state = rng.choice(CITIES)
        if i < 8:
            heads.append((cus, name, tax))
        elif i < 32:
            parent, name, tax = heads[(i - 8) // 3]
            city, state = CITIES[(i - 8) % 3 + 3 * ((i - 8) // 3 % 6)]
            name = f"{name} - {city}"
        world["firms"][i], world["tax"][i] = name, tax
        created = date(1999, 1, 1) + timedelta(days=rng.randrange(8000))
        customers[cus] = (cus, name, city, state, tax if rng.random() < 0.7 or parent or i < 8
                          else tax.replace("-", ""), rng.choice(sorted(days_of)),
                          rng.choice(reps), parent,
                          "1900-01-01" if rng.random() < 0.06 else day(created))
    fill(conn, "CUSMAS", sorted(customers.values()))
    # Firms 200-359 also buy from Brightwater. brightwater() uses the same ones.
    world["shared_customers"] = numbers[200:360]
    world["rep_names"] = {emp: name_of[emp] for emp in reps}
    world["rep_of"] = {cus: customer[6] for cus, customer in customers.items()}

    groups = [("BEAR", "Bearings"), ("FLUI", "Fluid power"), ("FAST", "Fasteners"),
              ("DRIV", "Drives")]
    classes = [(code, name, None) for code, name in groups]
    classes += [(f"{code[:2]}{n:02d}", f"{name} group {n}", code)
                for code, name in groups for n in range(1, 6)]
    fill(conn, "ITMCLS", classes)

    # 1500 items, each with one to three price periods. Prices are multiples of
    # 0.50 and discounts are 25 or 50 percent, so sums are exact in floating point.
    items, prices, price_rows = {}, {}, []
    starts = ["2021-01-01", "2023-01-01", "2024-01-01"]
    for i in range(1500):
        itm = i + 1
        vendor, abbreviation = rng.choice(world["vendors"][2:150])
        price = rng.randrange(8, 900) * 0.5
        cost = max(1, int(price * 0.6))
        first = rng.choice([0, 0, 0, 1])
        periods = [starts[0]] + starts[1 + first:] if rng.random() < 0.8 else [starts[0]]
        prices[itm] = []
        for j, start in enumerate(periods):
            until = day(date.fromisoformat(periods[j + 1]) - timedelta(days=1)) \
                if j + 1 < len(periods) else None
            prices[itm].append((start, price))
            price_rows.append((itm, start, until, price))
            if until:
                price += rng.randrange(1, 12) * 0.5
        part = world["goods"][i].rsplit(" ", 2)[0]
        group = GROUP_OF.get(part, "FLUI")
        items[itm] = (itm, f"{abbreviation}-{10001 + i}", world["goods"][i],
                      rng.choice([c[0] for c in classes if c[2] == group]), rng.choice(UNITS),
                      cost, price,
                      world["harlan_vendor"][vendor])
    fill(conn, "ITMMAS", list(items.values()))
    fill(conn, "PRCLST", [(i + 1, *row) for i, row in enumerate(price_rows)])
    world["harlan_skus"] = [items[i + 1][1] for i in range(1500)]

    # every item is stocked in three of the eight warehouses
    stocked = {itm: pick(rng, range(1, 9), 3) for itm in items}
    shelves = {w: [itm for itm in items if w in stocked[itm]] for w in range(1, 9)}

    orders, lines, splits, shipments, invoices, receipts, moves = [], [], [], [], [], [], []
    sold = defaultdict(int)
    freight = []
    for n, ordered in enumerate(random_days(rng, 9000)):
        order, odat = n + 1, day(ordered)
        customer = customers[rng.choice(numbers)]
        cus, rep, parent = customer[0], customer[6], customer[7]
        whs = rng.randint(1, 8)
        status = "O" if ordered > date(2024, 12, 1) else "X" if rng.random() < 0.05 else "S"
        mine = []
        for line, itm in enumerate(rng.sample(shelves[whs], rng.randint(1, 4)), 1):
            price = [p for start, p in prices[itm] if start <= odat][-1]
            qty = rng.randint(1, 20)
            kind = "F" if line > 1 and rng.random() < 0.015 else "N"
            discount = rng.choice([0, 0, 0, 0, 25, 50]) if kind == "N" else 0
            amount = 0 if kind == "F" else qty * price * (100 - discount) / 100
            mine.append((order, line, itm, kind, qty, price, discount, amount))
        lines += mine
        total = sum(row[7] for row in mine)
        orders.append((order, cus, badge_of[rep], whs, odat, status,
                       0 if status == "X" else total))
        if rng.random() < 0.3 and status != "X":
            shares = rng.choice([(100,), (60, 40), (50, 50), (50, 30, 20)])
            team = [rep] + pick(rng, set(reps) - {rep}, len(shares) - 1)
            splits += [(order, who, share) for who, share in zip(team, shares)]
        if status != "S":
            continue

        shipped = ordered + timedelta(days=rng.randint(1, 9))
        carrier, shp = rng.randint(1, 7), len(shipments) + 1
        shipments.append((shp, order, carrier, tracking(rng, world, carrier, shp), day(shipped),
                          day(shipped + timedelta(days=rng.randint(1, 6)))))
        freight.append(("H", carrier, shp, shipped))
        for _, _, itm, _, qty, _, _, _ in mine:
            sold[whs, itm] += qty
            moves.append((day(shipped), whs, itm, "S", order, -qty, items[itm][4]))

        inv, due = len(invoices) + 1, shipped + timedelta(days=days_of[customer[5]])
        invoices.append((inv, order, cus, "I", None, customer[5], day(shipped), day(due), total))
        owed = total
        if len(mine) > 2 and mine[0][7] and rng.random() < 0.035:
            # the customer sent the first line back
            owed -= mine[0][7]
            back = shipped + timedelta(days=rng.randint(8, 25))
            invoices.append((inv + 1, order, cus, "C", inv, customer[5], day(back), None,
                             -mine[0][7]))
        if shipped > date(2024, 9, 1) and rng.random() < 0.5:
            continue  # recent and not paid yet
        payer = parent if parent and rng.random() < 0.5 else cus
        if (shipped - ordered).days >= 3 and rng.random() < 0.08:
            early = ordered + timedelta(days=1)
            receipts.append((payer, inv, "D", day(early), owed / 4))
            owed -= owed / 4
        paid = shipped + timedelta(days=rng.randint(26, 60))
        if paid <= LAST_DAY:
            receipts.append((payer, inv, "P", day(paid), owed))
    fill(conn, "ORDHED", orders)
    fill(conn, "ORDLIN", lines)
    fill(conn, "COMSPL", splits)
    fill(conn, "SHPHED", shipments)
    fill(conn, "INVHED", invoices)
    fill(conn, "CSHRCT", [(i + 1, *row) for i, row in enumerate(receipts)])

    # Stock: an opening balance, receipts and count adjustments on top of the
    # sales. The balance is exactly what the movements add up to.
    receiver, balances = 0, []
    for itm in items:
        for whs in stocked[itm]:
            unit = items[itm][4]
            opening = sold[whs, itm] + rng.randint(10, 300)
            on_hand = opening - sold[whs, itm]
            moves.append(("2021-12-31", whs, itm, "B", None, opening, unit))
            for _ in range(rng.choice([0, 1, 1, 2])):
                receiver += 1
                qty = rng.randrange(20, 200)
                on_hand += qty
                moves.append((day(date(2022, 1, 10) + timedelta(days=rng.randrange(1070))),
                              whs, itm, "R", receiver, qty, unit))
            if rng.random() < 0.1:
                qty = rng.choice([-5, -3, -2, -1, 1, 2, 4])
                on_hand += qty
                moves.append((day(date(2022, 6, 30) + timedelta(days=182 * rng.randrange(5))),
                              whs, itm, "A", rng.randint(1, 400), qty, unit))
            balances.append((whs, itm, on_hand))
    fill(conn, "ITMBAL", sorted(balances))
    moves.sort(key=lambda m: (m[0], m[1], m[2]))
    fill(conn, "ITMMOV", [(i + 1, whs, itm, kind, ref, when, qty, unit)
                          for i, (when, whs, itm, kind, ref, qty, unit) in enumerate(moves)])
    return freight


# ------------------------------------------------------------ Brightwater Parts

def build_brightwater(conn, rng, world):
    # 150 people. One head per department, everyone reports to their head.
    pers = rng.sample(range(1, 151), 150)
    people = world["people"][120:]
    jobs = ([("Dept Head", d) for d in range(1, 13)] + [("Account Exec", 2)] * 25
            + [("Buyer", 3)] * 8 + [("Accountant", 4)] * 10
            + [("Associate", 1 + i % 12) for i in range(95)])
    rows = []
    for i, (who, name, (title, dept)) in enumerate(zip(pers, people, jobs)):
        started = date(2008, 1, 1) + timedelta(days=rng.randrange(5000))
        # the last ten associates have left. Nothing refers to them.
        left = date(2022, 2, 1) + timedelta(days=rng.randrange(900)) if i >= 140 else None
        boss = None if who == pers[0] else pers[0] if title == "Dept Head" else pers[dept - 1]
        rows.append((who, name, title, dept, boss, day(started), day(left) if left else None))
    fill(conn, "HR_PERS", sorted(rows))
    fill(conn, "HR_DEPT", [(i + 1, name, pers[i]) for i, name in enumerate(DEPTS)])
    sellers, buyers, accountants = pers[12:37], pers[37:45], pers[45:55]
    world["accountants"] = accountants
    fill(conn, "COST_CTR", [(110 + 10 * i, f"{name} operating", i + 1, pers[55 + i])
                            for i, name in enumerate(DEPTS)])

    fill(conn, "IM_SITE", [(i + 1, f"{CITIES[i + 8][0]} site") for i in range(5)]
         + [(6, "Drop-ship")])
    vendors = [(n, name, abbreviation) for n, (name, abbreviation) in
               zip(rng.sample(range(1, 151), 150), world["vendors"][:110] + world["vendors"][150:])]
    fill(conn, "AP_VEND", sorted(vendors))

    # 600 customers. The first 160 are firms Harlan sells to as well, with the
    # same tax id, city and rep. Harlan's reps took over all of Brightwater's
    # accounts.
    customers, contacts, ids = {}, [], rng.sample(range(1, 601), 600)
    where = dict(conn.execute("SELECT CUS, CCTY || '|' || CST FROM CUSMAS"))
    for i, cust in enumerate(ids):
        firm = 200 + i if i < 160 else 640 + i
        name, tax = world["firms"][firm], world["tax"][firm]
        city, state = where[world["shared_customers"][i]].split("|") if i < 160 \
            else rng.choice(CITIES)
        manager = world["rep_of"][world["shared_customers"][i]] if i < 160 \
            else rng.choice(sorted(world["rep_names"]))
        initials = "".join(word[0] for word in world["rep_names"][manager].split())
        customers[cust] = (cust, f"BW{cust + 1000}", f"{name.upper()} {rng.choice(['INC', 'LLC'])}",
                           city, state, tax, rng.choice([30, 30, 45, 60]), manager, initials)
        domain = name.lower().replace(" & ", "").replace(" ", "")
        for person in pick(rng, world["contacts"], rng.randint(1, 3)):
            contacts.append((cust, person,
                             f"{person.lower().replace(' ', '.')}@{domain}.example"))
    fill(conn, "AR_CUST", sorted(customers.values()))
    fill(conn, "AR_CONT", [(i + 1, *row) for i, row in enumerate(contacts)])
    fill(conn, "XREF_CUST", [(i + 1, a, b) for i, (a, b) in
                             enumerate(sorted(zip(world["shared_customers"], ids)))])

    # 1100 items. The first 150 are goods Harlan stocks too.
    items, by_vendor = {}, defaultdict(list)
    parts = rng.sample(range(1000, 9999), 1100)
    for i, item in enumerate(rng.sample(range(1, 1101), 1100)):
        good = 700 + i if i < 150 else 1350 + i
        vend, vendor, abbreviation = vendors[i % 150]
        price = rng.randrange(8, 900) * 0.5
        items[item] = (item, f"BP{item + 50000}", world["goods"][good].upper(),
                       f"{abbreviation}-{parts[i]}", vend, rng.choice(UNITS),
                       max(1, int(price * 0.6)), price)
        by_vendor[vendor].append(item)
        if i < 150:
            world.setdefault("shared_items", []).append(
                (world["harlan_skus"][good], items[item][1]))
    fill(conn, "IM_ITEM", sorted(items.values()))
    fill(conn, "XREF_ITEM", [(i + 1, a, b) for i, (a, b) in
                             enumerate(sorted(world["shared_items"]))])

    orders, lines, shipments, invoices, receipts, moves, freight = [], [], [], [], [], [], []
    stock = defaultdict(int)
    everything = sorted(items)
    references = rng.sample(range(10000, 99999), 6500)
    for n, ordered in enumerate(random_days(rng, 6500)):
        so, cust = n + 1, rng.choice(ids)
        site = 6 if rng.random() < 0.08 else rng.randint(1, 5)
        status = "OP" if ordered > date(2024, 12, 1) else "CN" if rng.random() < 0.04 else "SH"
        mine = []
        for line, item in enumerate(rng.sample(everything, rng.randint(1, 4)), 1):
            qty = rng.randint(1, 15)
            mine.append((so, line, item, qty, items[item][5], items[item][7],
                         qty * items[item][7]))
        lines += mine
        total = sum(row[6] for row in mine)
        orders.append((so, cust, f"PO {references[n]}", rng.choice(sellers), site, day(ordered),
                       status, total))
        if status != "SH":
            continue
        shipped = ordered + timedelta(days=rng.randint(0, 8))
        carrier, ship = rng.randint(1, 7), len(shipments) + 1
        shipments.append((ship, so, site, carrier, tracking(rng, world, carrier, ship),
                          day(shipped), day(shipped + timedelta(days=rng.randint(1, 6)))))
        freight.append(("B", carrier, ship, shipped))
        for _, _, item, qty, _, _, _ in mine:
            stock[site, item] -= qty
            moves.append((day(shipped), site, item, "SL", -qty, "SO", so))
        inv = len(invoices) + 1
        paid = shipped < date(2024, 10, 1) or (shipped < date(2024, 11, 1) and rng.random() < 0.3)
        invoices.append((inv, so, cust, day(shipped),
                         day(shipped + timedelta(days=customers[cust][6])), total,
                         "P" if paid else "O"))
        parts_paid = [total / 2, total / 2] if rng.random() < 0.1 else [total]
        for k, amount in enumerate(parts_paid if paid else []):
            received = shipped + timedelta(days=rng.randint(20, 40) + 14 * k)
            receipts.append((inv, day(received), amount, rng.choice(["ACH", "CHK", "WIR"])))
    fill(conn, "SO_HDR", orders)
    fill(conn, "SO_LN", lines)
    fill(conn, "SO_SHIP", shipments)
    fill(conn, "AR_INV", invoices)
    fill(conn, "AR_RCPT", [(i + 1, *row) for i, row in enumerate(receipts)])

    # Purchase orders. Since the merger they go to the vendors both companies
    # have, and they carry Harlan's numbers for them.
    pos, po_lines = [], []
    for n, ordered in enumerate(random_days(rng, 1400)):
        po, (_, vendor, _) = n + 1, rng.choice(vendors[:110])
        site, still_open = rng.randint(1, 5), ordered > date(2024, 11, 15)
        total = 0
        for line, item in enumerate(pick(rng, by_vendor[vendor], rng.randint(1, 4)), 1):
            qty, cost = rng.randrange(10, 150), items[item][6]
            total += qty * cost
            po_lines.append((po, line, item, qty, 0 if still_open else qty, cost))
            if not still_open:
                stock[site, item] += qty
                moves.append((day(ordered + timedelta(days=rng.randint(7, 30))), site, item,
                              "RC", qty, "PO", po))
        pos.append((po, world["harlan_vendor"][vendor], vendor.upper(), rng.choice(buyers), site,
                    day(ordered), "OP" if still_open else "CL", total))
    fill(conn, "PO_HDR", pos)
    fill(conn, "PO_LN", po_lines)

    # Transfers between sites, then an opening balance that covers everything
    # that ever left, so stock is never below zero on any day. The drop-ship
    # site gets neither.
    for transfer in range(1, 401):
        item, qty = rng.choice(everything), rng.randint(5, 30)
        source, target = rng.sample(range(1, 6), 2)
        when = day(date(2022, 2, 1) + timedelta(days=rng.randrange(1000)))
        moves.append((when, source, item, "TO", -qty, "TR", transfer))
        moves.append((when, target, item, "TI", qty, "TR", transfer))
        stock[source, item] -= qty
        stock[target, item] += qty
    taken = defaultdict(int)
    for _, site, item, _, qty, _, _ in moves:
        taken[site, item] += max(0, -qty)
    for site in range(1, 6):
        for item in everything:
            opening = taken[site, item] + rng.randint(30, 200)
            stock[site, item] += opening
            moves.append(("2021-12-31", site, item, "OB", opening, None, None))
    fill(conn, "IM_STOCK", [(site, item, qty) for (site, item), qty in sorted(stock.items())])
    moves.sort(key=lambda m: (m[0], m[1], m[2], m[3]))
    fill(conn, "IM_TXN", [(i + 1, site, item, when, kind, qty, ref_type, ref)
                          for i, (when, site, item, kind, qty, ref_type, ref) in enumerate(moves)])
    return freight


# ------------------------------------------------- freight and the general ledger

def build_ledger(conn, rng, world, freight):
    freight.sort(key=lambda f: (f[3], f[0], f[2]))
    pro = rng.sample(range(10**7, 10**8), len(freight))
    fill(conn, "FRT_BILL", [
        (i + 1, co, carrier, f"PRO{pro[i]}", shipment, day(shipped + timedelta(days=5)),
         rng.randrange(60, 2400) * 0.25)
        for i, (co, carrier, shipment, shipped) in enumerate(freight)])

    accounts = [(1000, "Assets", "A"), (2000, "Liabilities", "L"), (3000, "Equity", "Q"),
                (4000, "Revenue", "R"), (6000, "Operating expenses", "E"),
                (9000, "Statistics", "S")]
    names = {1000: ["Cash", "Receivables", "Inventory", "Prepaid", "Equipment"],
             2000: ["Payables", "Accrued wages", "Sales tax", "Loans"],
             3000: ["Common stock", "Retained earnings"],
             4000: ["Product sales", "Freight income", "Service income"],
             6000: ["Wages", "Rent", "Utilities", "Insurance", "Travel", "Software", "Supplies",
                    "Repairs", "Training", "Postage", "Advertising", "Legal fees"],
             9000: ["Headcount", "Floor space sq ft"]}
    rows, detail = [], defaultdict(list)
    for number, name, kind in accounts:
        rows.append((number, name, kind, "N", None))
        for i, sub in enumerate(names[number], 1):
            rows.append((number + 10 * i, sub, kind, "Y", number))
            detail[kind].append(number + 10 * i)
    fill(conn, "GL_ACCT", rows)
    centers = [cc for (cc,) in conn.execute("SELECT CC FROM COST_CTR ORDER BY CC")]

    entries, lines = [], []
    kinds = [None] * 5400 + ["13"] * 36
    days = random_days(rng, 5400) + [date(2022 + i // 12, 12, 31) for i in range(36)]
    for when, special in sorted(zip(days, kinds), key=lambda e: (e[0], e[1] or "")):
        je = len(entries) + 1
        source = "GJ" if special else rng.choices(["GJ", "PR", "AC", "ST"], [60, 20, 18, 2])[0]
        period = f"{when.year}-13" if special else f"{when:%Y-%m}"
        entries.append((je, day(when), period, source, rng.choice(world["accountants"])))
        if source == "ST":
            lines.append((je, 1, rng.choice(detail["S"]), rng.choice(centers),
                          rng.randint(5, 400), 0))
            continue
        # one to four expense lines on the debit side, one credit for their sum
        total = 0
        count = rng.randint(1, 4)
        for ln, account in enumerate(pick(rng, detail["E"], count), 1):
            amount = rng.randrange(40, 20000) * 0.25
            total += amount
            lines.append((je, ln, account, rng.choice(centers), amount, 0))
        lines.append((je, count + 1, rng.choice(detail["A"] + detail["L"]), None, 0, total))
    fill(conn, "GL_JRNL", entries)
    fill(conn, "GL_LINE", lines)

    budget = []
    for account in detail["E"]:
        for cc in centers:
            for year in (2022, 2023, 2024):
                months = [rng.randrange(4, 400) * 25 for _ in range(12)]
                budget.append((account, cc, year, 0, sum(months)))
                budget += [(account, cc, year, m, amount) for m, amount in enumerate(months, 1)]
    fill(conn, "GL_BUDGET", budget)


def main(path=DATA / "merged.sqlite"):
    path = Path(path)
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    rng = random.Random(1987)
    world = build_shared(conn, rng)
    freight = build_harlan(conn, rng, world) + build_brightwater(conn, rng, world)
    build_ledger(conn, rng, world, freight)
    for i, columns in enumerate(INDEXES, 1):
        conn.execute(f"CREATE INDEX IX{i:02d} ON {columns}")
    plant(conn, rng)
    conn.commit()
    conn.close()
    return path


if __name__ == "__main__":
    print(f"wrote {main()}")
