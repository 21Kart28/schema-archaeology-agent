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
- Most of the 30 planted problems need two or more tables, or the code tables,
  to see. Several sit next to rows that look just as wrong but aren't, and the
  database itself says why (SYSCOD, SY_CODE, MIG_NOTE or a column like
  PARCUS). Those are the [[traps]] in ground_truth/merged.toml.

The design was fixed before any model had been run on it, and nothing here was
changed after seeing what a model did. If a mistake in the answer key ever has
to be corrected, that goes in the commit message and the results are scored
again.

Everything comes from one random seed, so the file is identical every time.
tests/test_merged.py checks it against the answer key.
"""

import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from make_heldout import FIRST, LAST, PARTS, SUFFIX, TRADES

DATA = Path(__file__).resolve().parent.parent / "data"

SCHEMA = """
CREATE TABLE SYSCOD (CTYP CHAR(4), CCOD CHAR(2), CDSC VARCHAR(60), PRIMARY KEY (CTYP, CCOD));
CREATE TABLE TRMMAS (TRM CHAR(2) PRIMARY KEY, TDSC VARCHAR(30), TDAYS INTEGER);
CREATE TABLE WHSMAS (WHS INTEGER PRIMARY KEY, WNAM VARCHAR(30), WMGR INTEGER);
CREATE TABLE EMPMAS (EMP INTEGER PRIMARY KEY, BDGNO INTEGER UNIQUE, ENAM VARCHAR(40),
                     ETTL VARCHAR(20), SPVR INTEGER, EWHS INTEGER, HIRDT DATE, TRMDT DATE);
CREATE TABLE VNDMAS (VND INTEGER PRIMARY KEY, VNAM VARCHAR(50), VABR CHAR(3));
CREATE TABLE CUSMAS (CUS INTEGER PRIMARY KEY, CNAM VARCHAR(60), CCTY VARCHAR(20), CST CHAR(2),
                     CTAX VARCHAR(10), CTRM CHAR(2), CREP INTEGER, PARCUS INTEGER, CRTDT DATE);
CREATE TABLE ITMCLS (CLS CHAR(4) PRIMARY KEY, CLDSC VARCHAR(30), CLPAR CHAR(4));
CREATE TABLE ITMMAS (ITM INTEGER PRIMARY KEY, SKU VARCHAR(10) UNIQUE, IDSC VARCHAR(40),
                     ICLS CHAR(4), IUOM CHAR(2), ICST DECIMAL(10,2), IPRC DECIMAL(10,2),
                     IVND INTEGER);
CREATE TABLE PRCLST (PRCID INTEGER PRIMARY KEY, PITM INTEGER, PFRDT DATE, PTODT DATE,
                     PAMT DECIMAL(10,2));
CREATE TABLE ORDHED (ORD INTEGER PRIMARY KEY, OCUS INTEGER, OREP INTEGER, OWHS INTEGER,
                     ODAT DATE, OSTS CHAR(1), OTOT DECIMAL(12,2));
CREATE TABLE ORDLIN (ORD INTEGER, LIN INTEGER, LITM INTEGER, LTYP CHAR(1), LQTY INTEGER,
                     LPRC DECIMAL(10,2), LDSC INTEGER, LEXT DECIMAL(12,2),
                     PRIMARY KEY (ORD, LIN));
CREATE TABLE COMSPL (SORD INTEGER, SREP INTEGER, SPCT INTEGER, PRIMARY KEY (SORD, SREP));
CREATE TABLE SHPHED (SHP INTEGER PRIMARY KEY, SORD INTEGER, SCAR INTEGER, STRK VARCHAR(16),
                     SDAT DATE, SDLV DATE);
CREATE TABLE INVHED (INV INTEGER PRIMARY KEY, IORD INTEGER, ICUS INTEGER, ITYP CHAR(1),
                     IAPL INTEGER, ITRM CHAR(2), IDAT DATE, IDUE DATE, IAMT DECIMAL(12,2));
CREATE TABLE CSHRCT (RCT INTEGER PRIMARY KEY, RCUS INTEGER, RINV INTEGER, RTYP CHAR(1),
                     RDAT DATE, RAMT DECIMAL(12,2));
CREATE TABLE ITMBAL (BWHS INTEGER, BITM INTEGER, BQOH INTEGER, PRIMARY KEY (BWHS, BITM));
CREATE TABLE ITMMOV (MOV INTEGER PRIMARY KEY, MWHS INTEGER, MITM INTEGER, MTYP CHAR(1),
                     MREF INTEGER, MDAT DATE, MQTY INTEGER, MUOM CHAR(2));

CREATE TABLE SY_CODE (DOMAIN VARCHAR(12), VAL VARCHAR(4), MEANING VARCHAR(80),
                      PRIMARY KEY (DOMAIN, VAL));
CREATE TABLE HR_DEPT (DEPT_ID INTEGER PRIMARY KEY, DEPT_NAME VARCHAR(30), HEAD_ID INTEGER);
CREATE TABLE HR_PERS (PERS_ID INTEGER PRIMARY KEY, FULL_NAME VARCHAR(40), TITLE VARCHAR(20),
                      DEPT_ID INTEGER, MGR_ID INTEGER, START_DT DATE, END_DT DATE);
CREATE TABLE IM_SITE (SITE_ID INTEGER PRIMARY KEY, SITE_NAME VARCHAR(30));
CREATE TABLE AP_VEND (VEND_ID INTEGER PRIMARY KEY, VEND_NAME VARCHAR(50), VEND_ABBR CHAR(3));
CREATE TABLE AR_CUST (CUST_ID INTEGER PRIMARY KEY, CUST_CODE VARCHAR(8) UNIQUE,
                      CUST_NAME VARCHAR(60), CITY VARCHAR(20), STATE CHAR(2),
                      TAX_NO VARCHAR(10), NET_DAYS INTEGER, ACCT_MGR INTEGER, MGR_INIT CHAR(2));
CREATE TABLE AR_CONT (CONT_ID INTEGER PRIMARY KEY, CUST INTEGER, CONT_NAME VARCHAR(40),
                      EMAIL VARCHAR(80));
CREATE TABLE IM_ITEM (ITEM_ID INTEGER PRIMARY KEY, ITEM_CODE VARCHAR(8) UNIQUE,
                      DESCR VARCHAR(40), MFR_PART VARCHAR(12), VEND_ID INTEGER, UOM CHAR(2),
                      STD_COST DECIMAL(10,2), LIST_PRICE DECIMAL(10,2));
CREATE TABLE SO_HDR (SO_ID INTEGER PRIMARY KEY, CUST INTEGER, CUST_REF VARCHAR(10),
                     SALES_ID INTEGER, DEPT INTEGER, ORDER_DT DATE, STATUS CHAR(2),
                     TOTAL DECIMAL(12,2));
CREATE TABLE SO_LN (SO_ID INTEGER, LN INTEGER, ITEM INTEGER, QTY INTEGER, UOM CHAR(2),
                    PRICE DECIMAL(10,2), AMOUNT DECIMAL(12,2), PRIMARY KEY (SO_ID, LN));
CREATE TABLE SO_SHIP (SHIP_ID INTEGER PRIMARY KEY, SO_ID INTEGER, SITE_ID INTEGER,
                      CARR INTEGER, TRACK_NO VARCHAR(16), SHIP_DT DATE, DELIV_DT DATE);
CREATE TABLE AR_INV (INV_ID INTEGER PRIMARY KEY, SO_ID INTEGER, CUST INTEGER, INV_DT DATE,
                     DUE_DT DATE, AMOUNT DECIMAL(12,2), STATUS CHAR(1));
CREATE TABLE AR_RCPT (RCPT_ID INTEGER PRIMARY KEY, INV_ID INTEGER, RCPT_DT DATE,
                      AMOUNT DECIMAL(12,2), METHOD CHAR(3));
CREATE TABLE PO_HDR (PO_ID INTEGER PRIMARY KEY, VEND INTEGER, VEND_NAME VARCHAR(50),
                     BUYER INTEGER, SITE_ID INTEGER, PO_DT DATE, STATUS CHAR(2),
                     TOTAL DECIMAL(12,2));
CREATE TABLE PO_LN (PO_ID INTEGER, LN INTEGER, ITEM INTEGER, QTY_ORD INTEGER, QTY_RCV INTEGER,
                    UNIT_COST DECIMAL(10,2), PRIMARY KEY (PO_ID, LN));
CREATE TABLE IM_STOCK (SITE_ID INTEGER, ITEM_ID INTEGER, ON_HAND INTEGER,
                       PRIMARY KEY (SITE_ID, ITEM_ID));
CREATE TABLE IM_TXN (TXN_ID INTEGER PRIMARY KEY, SITE_ID INTEGER, ITEM_ID INTEGER,
                     TXN_DT DATE, TXN_TYPE CHAR(2), QTY INTEGER, REF_TYPE CHAR(2),
                     REF_ID INTEGER);

CREATE TABLE CARRIER (CARR INTEGER PRIMARY KEY, CARR_NAME VARCHAR(20), TRK_PFX CHAR(2));
CREATE TABLE XREF_CUST (XID INTEGER PRIMARY KEY, KEY_1 INTEGER, KEY_2 INTEGER);
CREATE TABLE XREF_ITEM (XID INTEGER PRIMARY KEY, KEY_1 VARCHAR(10), KEY_2 VARCHAR(8));
CREATE TABLE FRT_BILL (BILL_ID INTEGER PRIMARY KEY, CO CHAR(1), CARR INTEGER,
                       PRO_NO VARCHAR(12), SHIP_REF INTEGER, BILL_DT DATE, AMT DECIMAL(10,2));
CREATE TABLE GL_ACCT (ACCT INTEGER PRIMARY KEY, ACCT_NAME VARCHAR(40), KIND CHAR(1),
                      POSTING CHAR(1), ROLLUP INTEGER);
CREATE TABLE COST_CTR (CC INTEGER PRIMARY KEY, CC_NAME VARCHAR(40), DEPT INTEGER, OWNER INTEGER);
CREATE TABLE GL_JRNL (JE_ID INTEGER PRIMARY KEY, JE_DT DATE, PERIOD CHAR(7), SOURCE CHAR(2),
                      POSTED_BY INTEGER);
CREATE TABLE GL_LINE (JE_ID INTEGER, LN INTEGER, ACCT INTEGER, CC INTEGER, DR DECIMAL(12,2),
                      CR DECIMAL(12,2), PRIMARY KEY (JE_ID, LN));
CREATE TABLE GL_BUDGET (ACCT INTEGER, CC INTEGER, YR INTEGER, MTH INTEGER, AMT DECIMAL(12,2),
                        PRIMARY KEY (ACCT, CC, YR, MTH));
CREATE TABLE MIG_NOTE (NOTE_ID INTEGER PRIMARY KEY, TBL VARCHAR(10), COL VARCHAR(10),
                       NOTE VARCHAR(200));
"""

# Real systems index the columns they join on. Without these a NOT EXISTS over
# two big tables would run into the 5 second timeout.
INDEXES = [
    "CUSMAS (CTAX)", "PRCLST (PITM)", "ORDHED (OCUS)", "ORDLIN (LITM)", "SHPHED (SORD)",
    "INVHED (IORD)", "INVHED (IAPL)", "CSHRCT (RINV)", "ITMMOV (MWHS, MITM)", "ITMMOV (MITM)",
    "ITMMOV (MREF)", "AR_CUST (TAX_NO)", "AR_CONT (CUST)", "SO_HDR (CUST)", "SO_LN (ITEM)",
    "SO_SHIP (SO_ID)", "AR_INV (SO_ID)", "AR_RCPT (INV_ID)", "PO_LN (ITEM)",
    "IM_TXN (SITE_ID, ITEM_ID)", "IM_TXN (ITEM_ID)", "IM_TXN (REF_ID)", "FRT_BILL (SHIP_REF)",
    "FRT_BILL (PRO_NO)", "GL_LINE (ACCT)",
]

CITIES = [("Toledo", "OH"), ("Akron", "OH"), ("Erie", "PA"), ("Reading", "PA"), ("Flint", "MI"),
          ("Lansing", "MI"), ("Gary", "IN"), ("Muncie", "IN"), ("Peoria", "IL"), ("Joliet", "IL"),
          ("Racine", "WI"), ("Duluth", "MN"), ("Dubuque", "IA"), ("Omaha", "NE"), ("Tulsa", "OK"),
          ("Waco", "TX"), ("Mobile", "AL"), ("Macon", "GA"), ("Durham", "NC"), ("Utica", "NY")]
MATERIALS = ["brass", "steel", "nylon", "bronze", "zinc", "rubber"]
UNITS = ["EA", "EA", "EA", "BX", "CS", "PK"]
# the last day with any activity. Payments due to arrive later aren't in yet.
LAST_DAY = date(2024, 12, 31)
DEPTS = ["Executive", "Sales", "Purchasing", "Accounting", "Payroll", "Legal", "IT", "Marketing",
         "Quality", "Facilities", "Logistics", "Customer Service"]

SYSCOD = [
    ("OSTS", "O", "Open, not shipped yet"), ("OSTS", "S", "Shipped and invoiced"),
    ("OSTS", "X", "Cancelled before shipping. Total set to zero, lines kept"),
    ("LTYP", "N", "Normal line"), ("LTYP", "F", "Free goods, extended amount is zero"),
    ("ITYP", "I", "Invoice"), ("ITYP", "C", "Credit memo, negative, IAPL = invoice credited"),
    ("RTYP", "P", "Payment"), ("RTYP", "D", "Deposit, taken before the order is invoiced"),
    ("MTYP", "B", "Opening balance"), ("MTYP", "R", "Received, MREF = receiver number"),
    ("MTYP", "S", "Shipped, negative, MREF = order number"),
    ("MTYP", "A", "Count adjustment, plus or minus, MREF = count sheet"),
    ("UOM", "EA", "Each"), ("UOM", "BX", "Box"), ("UOM", "CS", "Case"), ("UOM", "PK", "Pack"),
]
SY_CODE = [
    ("SO_STATUS", "OP", "Open"), ("SO_STATUS", "SH", "Shipped and invoiced"),
    ("SO_STATUS", "CN", "Cancelled"),
    ("PO_STATUS", "OP", "Open, nothing received yet"), ("PO_STATUS", "CL", "Received in full"),
    ("INV_STATUS", "P", "Paid in full"), ("INV_STATUS", "O", "Open"),
    ("TXN_TYPE", "OB", "Opening balance"), ("TXN_TYPE", "RC", "Receipt from a vendor"),
    ("TXN_TYPE", "SL", "Sale, negative"), ("TXN_TYPE", "TO", "Transfer out, negative"),
    ("TXN_TYPE", "TI", "Transfer in, books the same transfer at the receiving site"),
    ("REF_TYPE", "SO", "REF_ID is a sales order"), ("REF_TYPE", "PO", "REF_ID is a purchase order"),
    ("REF_TYPE", "TR", "REF_ID is a transfer number"),
    ("JE_SOURCE", "GJ", "General journal"), ("JE_SOURCE", "PR", "Payroll"),
    ("JE_SOURCE", "AC", "Accrual"),
    ("JE_SOURCE", "ST", "Statistical (headcount, floor space). One-sided, never balances"),
    ("ACCT_KIND", "A", "Asset"), ("ACCT_KIND", "L", "Liability"), ("ACCT_KIND", "Q", "Equity"),
    ("ACCT_KIND", "R", "Revenue"), ("ACCT_KIND", "E", "Expense"), ("ACCT_KIND", "S", "Statistical"),
    ("POSTING", "Y", "Journal lines are posted here"),
    ("POSTING", "N", "Heading account for reports. Journal lines are never posted here"),
]
# One line per row and at most 80 characters, which is where the agent's tools
# cut long text off. Everything that explains a trap has to be readable.
MIG_NOTE = [
    ("", "", "Both systems were dumped into this database on 2025-01-06."),
    ("", "", "Company codes: H = Harlan Supply, B = Brightwater Parts."),
    ("CUSMAS", "CRTDT", "1900-01-01 means the account is older than the 1998 conversion."),
    ("CUSMAS", "CTAX", "Typed with or without the dash. It is the same number either way."),
    ("CUSMAS", "PARCUS", "Head office of a branch. Branches carry the head office's tax id."),
    ("CUSMAS", "PARCUS", "The head office may pay a branch's invoices."),
    ("ITMMOV", "MUOM", "Movements are always booked in the item's stocking unit (IUOM)."),
    ("PRCLST", "PTODT", "Empty for the price in force now. An item has one price on any day."),
    ("IM_STOCK", "ON_HAND", "Site 6 is drop-ship: vendors ship direct, nothing is received there."),
    ("IM_STOCK", "ON_HAND", "Only sales are booked at site 6, so on-hand runs below zero there."),
    ("GL_JRNL", "PERIOD", "Year and month of JE_DT, except for period 13."),
    ("GL_JRNL", "PERIOD", "Period 13 is for year-end adjustments, dated December 31."),
    ("GL_BUDGET", "MTH", "1-12, plus a row with month 0 that holds the year (sum of 1-12)."),
    ("FRT_BILL", "SHIP_REF", "Shipment number in the books of the company in CO."),
]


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
    return {
        "carriers": prefixes,
        "people": pick(rng, {f"{f} {name}" for f in FIRST for name in LAST}, 270),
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
    world["reps"] = [(emp, name_of[emp]) for emp in reps]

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
        items[itm] = (itm, f"{abbreviation}-{10001 + i}", world["goods"][i],
                      rng.choice(classes[4:])[0], rng.choice(UNITS), cost, price,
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
    # same tax id. Harlan's reps took over all of Brightwater's accounts.
    customers, contacts, ids = {}, [], rng.sample(range(1, 601), 600)
    where = dict(conn.execute("SELECT CUS, CCTY || '|' || CST FROM CUSMAS"))
    for i, cust in enumerate(ids):
        firm = 200 + i if i < 160 else 640 + i
        name, tax = world["firms"][firm], world["tax"][firm]
        city, state = where[world["shared_customers"][i]].split("|") if i < 160 \
            else rng.choice(CITIES)
        manager, manager_name = rng.choice(world["reps"])
        initials = "".join(word[0] for word in manager_name.split())
        customers[cust] = (cust, f"BW{cust + 1000}", f"{name.upper()} {rng.choice(['INC', 'LLC'])}",
                           city, state, tax, rng.choice([30, 30, 45, 60]), manager, initials)
        domain = name.lower().replace(" & ", "").replace(" ", "")
        for person in pick(rng, set(people), rng.randint(1, 3)):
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
        pos.append((po, world["harlan_vendor"][vendor], vendor, rng.choice(buyers), site,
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


# ------------------------------------------------------------------ the problems

def plant_harlan(conn, rng):
    """Problems 1-13. Each one matches an [[issues]] entry in merged.toml."""
    run = conn.execute

    def ids(query, *args):
        return [row[0] for row in conn.execute(query, args)]

    def orders(after, count, extra=""):
        """Shipped orders with nothing special about them. Every problem takes
        its orders from its own stretch of numbers, so none gets two."""
        return ids(f"""SELECT ORD FROM ORDHED o JOIN INVHED i ON i.IORD = o.ORD
                       JOIN SHPHED s ON s.SORD = o.ORD JOIN CUSMAS c ON c.CUS = o.OCUS
                       JOIN CSHRCT r ON r.RINV = i.INV
                       WHERE ORD > ? AND PARCUS IS NULL AND ODAT < '2024-07-01' {extra}
                       GROUP BY ORD HAVING count(DISTINCT INV) = 1 AND count(DISTINCT RCT) = 1
                       ORDER BY ORD LIMIT {count}""", after)

    # 1. five customers were entered twice, with the name and tax id typed differently
    plain = """SELECT CUS FROM CUSMAS WHERE PARCUS IS NULL AND CTAX LIKE '%-%'
               AND CUS NOT IN (SELECT PARCUS FROM CUSMAS WHERE PARCUS IS NOT NULL)
               AND CUS NOT IN (SELECT KEY_1 FROM XREF_CUST) AND CRTDT > '1998-12-31'"""
    for i, cus in enumerate(rng.sample(ids(plain + " ORDER BY CUS"), 5)):
        name = run("SELECT CNAM FROM CUSMAS WHERE CUS = ?", (cus,)).fetchone()[0]
        other = [name.upper(), name.replace("&", "and"), name + " Inc.",
                 name.replace(" & ", "/"), name.upper().replace("&", "AND") + ", INC"][i]
        run("""INSERT INTO CUSMAS SELECT ?, ?, CCTY, CST, replace(CTAX, '-', ''), CTRM, CREP,
               NULL, date(CRTDT, '+400 days') FROM CUSMAS WHERE CUS = ?""", (801 + i, other, cus))
    # 2. seven orders are marked cancelled but were shipped, invoiced and paid
    for order in orders(500, 7):
        run("UPDATE ORDHED SET OSTS = 'X' WHERE ORD = ?", (order,))
    # 3. six shipments were delivered before they left
    for order in orders(1200, 6, "AND julianday(SDAT) - julianday(ODAT) >= 5"):
        run("UPDATE SHPHED SET SDLV = date(SDAT, '-3 days') WHERE SORD = ?", (order,))
    # 4. seven invoices are due on a day that isn't what their terms say
    for order in orders(1900, 7):
        run("UPDATE INVHED SET IDUE = date(IDUE, '+20 days') WHERE IORD = ?", (order,))
    # 5. six lines have a discount that was never taken off the amount. Order,
    # invoice and payment carry the same mistake and still agree with the lines.
    for order in orders(2600, 6, "AND ORD IN (SELECT ORD FROM ORDLIN WHERE LIN = 1 AND LDSC > 0)"):
        extra = run("SELECT LQTY * LPRC - LEXT FROM ORDLIN WHERE ORD = ? AND LIN = 1",
                    (order,)).fetchone()[0]
        run("UPDATE ORDLIN SET LEXT = LQTY * LPRC WHERE ORD = ? AND LIN = 1", (order,))
        run("UPDATE ORDHED SET OTOT = OTOT + ? WHERE ORD = ?", (extra, order))
        run("UPDATE INVHED SET IAMT = IAMT + ? WHERE IORD = ?", (extra, order))
        run("""UPDATE CSHRCT SET RAMT = RAMT + ?
               WHERE RINV = (SELECT INV FROM INVHED WHERE IORD = ?)""", (extra, order))
    # 6. seven stock balances aren't what their movements add up to
    for i, itm in enumerate((88, 291, 502, 733, 940, 1156, 1387)):
        run("""UPDATE ITMBAL SET BQOH = BQOH + ? WHERE BITM = ? AND BWHS =
               (SELECT min(BWHS) FROM ITMBAL WHERE BITM = ?)""", (17 + 6 * i, itm, itm))
    # 7. six items have two prices for the same weeks
    overlaps = ids("""SELECT PITM FROM PRCLST GROUP BY PITM HAVING count(*) = 2 ORDER BY PITM""")
    for itm in rng.sample(overlaps, 6):
        run("""UPDATE PRCLST SET PTODT = date(PTODT, '+45 days')
               WHERE PITM = ? AND PTODT IS NOT NULL""", (itm,))
    # 8. on five orders the commission shares don't add up to 100
    split = ids("""SELECT SORD FROM COMSPL WHERE SORD BETWEEN 3300 AND 4000
                   GROUP BY SORD HAVING count(*) = 2 ORDER BY SORD LIMIT 5""")
    for i, order in enumerate(split):
        run("""UPDATE COMSPL SET SPCT = SPCT + ? WHERE SORD = ? AND SREP =
               (SELECT min(SREP) FROM COMSPL WHERE SORD = ?)""",
            ((10, -10, 5, -20, 15)[i], order, order))
    # 9. three clerks report to each other in a circle
    a, b, c = ids("SELECT EMP FROM EMPMAS WHERE ETTL = 'Clerk' ORDER BY EMP LIMIT 3 OFFSET 11")
    for emp, boss in ((a, b), (b, c), (c, a)):
        run("UPDATE EMPMAS SET SPVR = ? WHERE EMP = ?", (boss, emp))
    # 10. eight receipts were booked in a unit the item isn't stocked in
    for mov in rng.sample(ids("SELECT MOV FROM ITMMOV WHERE MTYP = 'R' ORDER BY MOV"), 8):
        run("""UPDATE ITMMOV SET MUOM = (SELECT CASE IUOM WHEN 'CS' THEN 'BX' ELSE 'CS' END
               FROM ITMMAS WHERE ITM = MITM) WHERE MOV = ?""", (mov,))
    # 11. four orders were invoiced twice
    top = run("SELECT max(INV) FROM INVHED").fetchone()[0]
    for i, order in enumerate(orders(4100, 4)):
        run("""INSERT INTO INVHED SELECT ?, IORD, ICUS, ITYP, IAPL, ITRM, date(IDAT, '+2 days'),
               date(IDUE, '+2 days'), IAMT FROM INVHED WHERE IORD = ?""", (top + 1 + i, order))
    # 12. six payments are booked to a customer who has nothing to do with the invoice
    for order in orders(4800, 6):
        run("""UPDATE CSHRCT SET RCUS = (SELECT min(CUS) FROM CUSMAS WHERE CUS > RCUS
               AND PARCUS IS NULL) WHERE RINV = (SELECT INV FROM INVHED WHERE IORD = ?)""",
            (order,))
    # 13. eight payments were keyed against invoice numbers that don't exist
    for order in orders(5500, 8):
        run("""UPDATE CSHRCT SET RINV = RINV + 60000
               WHERE RINV = (SELECT INV FROM INVHED WHERE IORD = ?)""", (order,))


def plant_brightwater(conn, rng):
    """Problems 14-22."""
    run = conn.execute

    def ids(query, *args):
        return [row[0] for row in conn.execute(query, args)]

    def invoices(after, count):
        """Paid invoices with one receipt, again from separate stretches."""
        return ids(f"""SELECT i.INV_ID FROM AR_INV i JOIN AR_RCPT r ON r.INV_ID = i.INV_ID
                       WHERE i.INV_ID > ? AND STATUS = 'P' GROUP BY i.INV_ID HAVING count(*) = 1
                       ORDER BY i.INV_ID LIMIT {count}""", after)

    # 14. eight items were deleted together with their stock, the order lines remain
    gone = rng.sample(ids("""SELECT ITEM_ID FROM IM_ITEM WHERE ITEM_ID NOT IN
                             (SELECT ITEM FROM PO_LN) AND ITEM_ID NOT IN
                             (SELECT ITEM_ID FROM IM_TXN WHERE REF_TYPE = 'TR') AND ITEM_CODE
                             NOT IN (SELECT KEY_2 FROM XREF_ITEM) ORDER BY ITEM_ID"""), 8)
    for item in gone:
        for table in ("IM_ITEM", "IM_STOCK", "IM_TXN"):
            run(f"DELETE FROM {table} WHERE ITEM_ID = ?", (item,))
    # 15. two vendors were deleted from Harlan's vendor table, purchase orders
    # still use their numbers. No Harlan item is bought from them.
    run("""DELETE FROM VNDMAS WHERE VNAM IN (SELECT VEND_NAME FROM PO_HDR)
           AND VND NOT IN (SELECT IVND FROM ITMMAS)""")
    # 16. four items were entered twice, with the part number typed differently
    fine = ids("""SELECT ITEM_ID FROM IM_ITEM WHERE ITEM_CODE NOT IN (SELECT KEY_2 FROM XREF_ITEM)
                  ORDER BY ITEM_ID""")
    for i, item in enumerate(rng.sample(fine, 4)):
        run("""INSERT INTO IM_ITEM SELECT ?, ?, replace(DESCR, 'MM', ' MM'),
               replace(MFR_PART, '-', ?), VEND_ID, UOM, STD_COST, LIST_PRICE
               FROM IM_ITEM WHERE ITEM_ID = ?""",
            (1101 + i, f"BP{51101 + i}", ("", " ", "", " ")[i], item))
    # 17. six order totals are in cents. Lines and invoice have the right amount.
    for order in ids("SELECT SO_ID FROM SO_HDR WHERE SO_ID > 700 AND STATUS = 'SH' LIMIT 6"):
        run("UPDATE SO_HDR SET TOTAL = TOTAL * 100 WHERE SO_ID = ?", (order,))
    # 18. five orders were sold by someone who hadn't been hired yet
    late = run("SELECT min(SALES_ID) FROM SO_HDR").fetchone()[0]
    others = ids("SELECT DISTINCT SALES_ID FROM SO_HDR WHERE SALES_ID != ? ORDER BY 1", late)
    run("UPDATE HR_PERS SET START_DT = '2023-05-15' WHERE PERS_ID = ?", (late,))
    early = ids("SELECT SO_ID FROM SO_HDR WHERE SALES_ID = ? AND ORDER_DT < '2023-05-15'", late)
    for i, order in enumerate(early[:-5]):
        run("UPDATE SO_HDR SET SALES_ID = ? WHERE SO_ID = ?", (others[i % len(others)], order))
    # 19. seven invoices are marked paid but no money ever came in
    for invoice in invoices(1500, 7):
        run("DELETE FROM AR_RCPT WHERE INV_ID = ?", (invoice,))
    # 20. six receipts are dated before the order was even placed
    for invoice in invoices(2300, 6):
        run("""UPDATE AR_RCPT SET RCPT_DT = (SELECT date(ORDER_DT, '-30 days') FROM AR_INV i
               JOIN SO_HDR o ON o.SO_ID = i.SO_ID WHERE i.INV_ID = AR_RCPT.INV_ID)
               WHERE INV_ID = ?""", (invoice,))
    # 21. five transfers left one site and never arrived at the other
    for transfer in (31, 118, 204, 290, 377):
        site, item, qty = run("""SELECT SITE_ID, ITEM_ID, QTY FROM IM_TXN WHERE TXN_TYPE = 'TI'
                                 AND REF_ID = ?""", (transfer,)).fetchone()
        run("DELETE FROM IM_TXN WHERE TXN_TYPE = 'TI' AND REF_ID = ?", (transfer,))
        run("UPDATE IM_STOCK SET ON_HAND = ON_HAND - ? WHERE SITE_ID = ? AND ITEM_ID = ?",
            (qty, site, item))
    # 22. three people left the company before they joined
    for who in ids("SELECT PERS_ID FROM HR_PERS WHERE END_DT IS NOT NULL ORDER BY 1 LIMIT 3"):
        run("UPDATE HR_PERS SET END_DT = date(START_DT, '-200 days') WHERE PERS_ID = ?", (who,))


def plant_shared(conn, rng):
    """Problems 23-30."""
    run = conn.execute

    def ids(query, *args):
        return [row[0] for row in conn.execute(query, args)]

    # 23. five contact emails lost their @
    for contact in rng.sample(ids("SELECT CONT_ID FROM AR_CONT ORDER BY 1"), 5):
        run("UPDATE AR_CONT SET EMAIL = replace(EMAIL, '@', '') WHERE CONT_ID = ?", (contact,))
    # 24. four rows of the customer cross-reference join two different firms
    strangers = ids("SELECT CUST_ID FROM AR_CUST WHERE CUST_ID NOT IN "
                    "(SELECT KEY_2 FROM XREF_CUST) ORDER BY 1")
    for xid, cust in zip((22, 67, 101, 139), rng.sample(strangers, 4)):
        run("UPDATE XREF_CUST SET KEY_2 = ? WHERE XID = ?", (cust, xid))
    # 25. five rows of the item cross-reference name a code that doesn't exist
    for xid in (14, 48, 77, 109, 133):
        run("UPDATE XREF_ITEM SET KEY_2 = 'BP' || (substr(KEY_2, 3) + 9000) WHERE XID = ?",
            (xid,))
    # 26. five freight bills were entered twice
    top = run("SELECT max(BILL_ID) FROM FRT_BILL").fetchone()[0]
    bills = ids("SELECT BILL_ID FROM FRT_BILL WHERE CO = 'H' AND BILL_DT < '2024-11-01' ORDER BY 1")
    for i, bill in enumerate(rng.sample(bills, 5)):
        run("""INSERT INTO FRT_BILL SELECT ?, CO, CARR, PRO_NO, SHIP_REF, date(BILL_DT, '+30 days'),
               AMT FROM FRT_BILL WHERE BILL_ID = ?""", (top + 1 + i, bill))

    def entries(after, count):
        return ids(f"""SELECT JE_ID FROM GL_JRNL WHERE JE_ID > ? AND SOURCE != 'ST'
                       AND PERIOD NOT LIKE '%-13' ORDER BY JE_ID LIMIT {count}""", after)

    # 27. six journal entries don't balance
    for i, je in enumerate(entries(600, 6)):
        run("UPDATE GL_LINE SET DR = DR + ? WHERE JE_ID = ? AND LN = 1", (90 + 45 * i, je))
    # 28. nine journal lines are posted to a heading account
    for je in entries(1700, 9):
        run("UPDATE GL_LINE SET ACCT = 6000 WHERE JE_ID = ? AND LN = 1", (je,))
    # 29. five entries are booked in a period that isn't the month of their date
    for je in entries(2900, 5):
        run("UPDATE GL_JRNL SET PERIOD = strftime('%Y-%m', JE_DT, 'start of month', '+4 months') "
            "WHERE JE_ID = ?", (je,))
    # 30. four yearly budget figures aren't the sum of their months
    for account, cc, year in ((6020, 130, 2022), (6050, 170, 2023), (6090, 200, 2023),
                              (6110, 120, 2024)):
        run("UPDATE GL_BUDGET SET AMT = AMT + 2500 WHERE ACCT = ? AND CC = ? AND YR = ? "
            "AND MTH = 0", (account, cc, year))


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
    plant_harlan(conn, rng)
    plant_brightwater(conn, rng)
    plant_shared(conn, rng)
    conn.commit()
    conn.close()
    return path


if __name__ == "__main__":
    print(f"wrote {main()}")
