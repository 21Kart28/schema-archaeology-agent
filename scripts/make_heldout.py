"""Build the held-out database: data/heldout.sqlite.

Chinook and Sakila are famous, so a model may simply remember them. This one
is made up here and exists nowhere else: the order system of an imaginary
parts distributor, with the kind of names a 1990s ERP leaves behind (CUSTMAST,
ORDDTL, SLSREP). 13 tables, no declared foreign keys, and 15 planted problems.

It is the exam, not the homework. Prompts and thresholds were tuned on Chinook
and Sakila only. Nothing gets tuned against this one, and its score is
reported separately.

Everything comes from one random seed, so the file is identical every time and
the answer key in ground_truth/heldout.toml stays valid. tests/test_heldout.py
checks the two against each other.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

SCHEMA = """
CREATE TABLE REGION (REGN_CD CHAR(2) PRIMARY KEY, REGN_NM VARCHAR(30));
CREATE TABLE WHSE (WHSE_ID INTEGER PRIMARY KEY, WNAME VARCHAR(30), REGN_CD CHAR(2),
                   MGR_EMP INTEGER);
CREATE TABLE EMPL (EMPNO INTEGER PRIMARY KEY, ENAME VARCHAR(40), SUPV_NO INTEGER,
                   WHSE_ID INTEGER, HIRE_DT DATE, TERM_DT DATE);
CREATE TABLE ITMCAT (CATG VARCHAR(6) PRIMARY KEY, CATDESC VARCHAR(40), PARENT_CATG VARCHAR(6));
CREATE TABLE VENDOR (VNDR_NO INTEGER PRIMARY KEY, VNAME VARCHAR(40), CNTRY CHAR(2),
                     PAY_TERMS VARCHAR(8));
CREATE TABLE ITEMMAST (ITEM_ID VARCHAR(10) PRIMARY KEY, IDESC VARCHAR(60), CATG VARCHAR(6),
                       UOM CHAR(2), STD_COST DECIMAL(10,2), LIST_PRC DECIMAL(10,2),
                       VNDR_NO INTEGER, DISC_FLG CHAR(1));
CREATE TABLE CUSTMAST (CUSTNO INTEGER PRIMARY KEY, CNAME VARCHAR(50), CTYPE CHAR(1),
                       REGN_CD CHAR(2), SLSREP INTEGER, CRLIMIT INTEGER,
                       EMAIL_ADDR VARCHAR(60), CRT_DT DATE, ACTV_FLG CHAR(1));
CREATE TABLE ORDHDR (ORDNO INTEGER PRIMARY KEY, CUSTNO INTEGER, ORD_DT DATE, SHIP_DT DATE,
                     ENTRD_BY INTEGER, SHIP_WHSE INTEGER, ORD_TOT DECIMAL(12,2), STAT CHAR(1));
CREATE TABLE ORDDTL (ORDNO INTEGER, LINE_NO INTEGER, ITEM_ID VARCHAR(10), QTY INTEGER,
                     UNIT_PRC DECIMAL(10,2), EXT_AMT DECIMAL(12,2),
                     PRIMARY KEY (ORDNO, LINE_NO));
CREATE TABLE INVBAL (WHSE_ID INTEGER, ITEM_ID VARCHAR(10), QTY_OH INTEGER, QTY_RSV INTEGER,
                     LAST_CNT_DT DATE, PRIMARY KEY (WHSE_ID, ITEM_ID));
CREATE TABLE PMTS (PMT_ID INTEGER PRIMARY KEY, ORDNO INTEGER, PMT_DT DATE,
                   AMT DECIMAL(12,2), METH CHAR(3));
CREATE TABLE SHPMT (SHP_ID INTEGER PRIMARY KEY, ORDNO INTEGER, WHSE_ID INTEGER,
                    CARRIER VARCHAR(12), SHP_DT DATE, TRK_NO VARCHAR(16));
CREATE TABLE X_AUDIT_LOG (LOG_ID INTEGER PRIMARY KEY, TBL VARCHAR(10), REC_KEY VARCHAR(12),
                          CHG_BY INTEGER, CHG_TS VARCHAR(19));
"""

REGIONS = [("NE", "Northeast"), ("SE", "Southeast"), ("MW", "Midwest"), ("SW", "Southwest"),
           ("NW", "Northwest"), ("WC", "West Coast"), ("MT", "Mountain"), ("GL", "Great Lakes")]
FIRST = ["Alma", "Boris", "Carmen", "Dmitri", "Elena", "Farid", "Greta", "Hugo", "Ines",
         "Jonas", "Keiko", "Lars", "Mira", "Nikhil", "Odette", "Pavel", "Quinn", "Rosa",
         "Stefan", "Talia", "Umar", "Vera", "Wendell", "Xenia", "Yusuf", "Zora"]
LAST = ["Abbott", "Brandt", "Castillo", "Dvorak", "Eklund", "Farrow", "Grieve", "Halloran",
        "Ibarra", "Janssen", "Kowalczyk", "Lindqvist", "Moreau", "Nakata", "Oyelaran",
        "Petrov", "Quigley", "Rasmussen", "Szabo", "Thackeray", "Ulloa", "Varga", "Whitlock"]
TRADES = ["Hydraulics", "Bearings", "Fasteners", "Pneumatics", "Drives", "Seals", "Tooling",
          "Conveyors", "Gearworks", "Filtration", "Welding", "Abrasives"]
SUFFIX = ["Supply", "Industrial", "Co", "Works", "Partners", "Group", "& Sons", "Depot"]
TOP_CATS = [("HYD", "Hydraulics"), ("BRG", "Bearings"), ("FST", "Fasteners"),
            ("PNU", "Pneumatics"), ("DRV", "Drives"), ("SEA", "Seals")]
SUB = [("P", "pumps"), ("V", "valves"), ("K", "kits")]
PARTS = ["pump", "valve", "seal kit", "bearing", "bolt set", "coupling", "filter", "hose",
         "cylinder", "gasket", "sprocket", "bushing", "regulator", "fitting", "actuator"]


def day(d):
    return d.isoformat()


def build(conn, rng):
    """Fill the tables with clean, consistent data. Problems come afterwards."""
    conn.executemany("INSERT INTO REGION VALUES (?, ?)", REGIONS)

    # 40 employees. 501 is the boss, everyone else reports to someone earlier.
    employees = []
    for n in range(40):
        empno = 501 + n
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        supervisor = None if n == 0 else 501 + rng.randrange(0, min(n, 8))
        hired = date(2012, 1, 1) + timedelta(days=rng.randrange(0, 3000))
        employees.append([empno, name, supervisor, rng.randint(1, 6), day(hired), None])
    # five people left the company. None of them is a sales rep or order clerk
    # for orders dated after they left (that's planted later).
    terminated = {531: "2023-03-31", 533: "2022-09-15", 535: "2024-01-12",
                  537: "2023-11-30", 539: "2022-06-30"}
    for emp in employees:
        emp[5] = terminated.get(emp[0])
    conn.executemany("INSERT INTO EMPL VALUES (?, ?, ?, ?, ?, ?)", employees)

    managers = [502, 503, 504, 505, 506, 507]
    for i, (code, name) in enumerate(REGIONS[:6]):
        conn.execute("INSERT INTO WHSE VALUES (?, ?, ?, ?)",
                     (i + 1, f"{name} DC", code, managers[i]))

    cats = []
    for code, name in TOP_CATS:
        cats.append((code, name, None))
        for letter, kind in SUB:
            cats.append((f"{code}-{letter}", f"{name} {kind}", code))
    conn.executemany("INSERT INTO ITMCAT VALUES (?, ?, ?)", cats)
    leaf_cats = [c[0] for c in cats if c[2]]

    vendors = []
    names = rng.sample([f"{t} {s}" for t in TRADES for s in SUFFIX], 30)
    for i, name in enumerate(names):
        vendors.append((2001 + i, name, rng.choice(["US", "US", "US", "CA", "MX", "DE"]),
                        rng.choice(["NET30", "NET45", "NET60", "COD"])))
    conn.executemany("INSERT INTO VENDOR VALUES (?, ?, ?, ?)", vendors)

    # prices are multiples of 0.25 so sums are exact in floating point
    items = []
    for i in range(400):
        cost = rng.randrange(8, 1600) * 0.25
        items.append((f"P-{10001 + i}", f"{rng.choice(PARTS)} {rng.randrange(10, 99)}mm #{i + 1}",
                      rng.choice(leaf_cats), rng.choice(["EA", "EA", "BX", "CS"]), cost,
                      cost * 1.5, 2001 + rng.randrange(30), "N"))
    conn.executemany("INSERT INTO ITEMMAST VALUES (?, ?, ?, ?, ?, ?, ?, ?)", items)
    price = {item[0]: item[5] for item in items}

    reps = list(range(510, 526))
    # no two customers share a name, so the only duplicates are the planted ones
    company_names = rng.sample(
        [f"{last} {trade} {suffix}" for last in LAST for trade in TRADES for suffix in SUFFIX],
        300)
    customers = []
    for i in range(300):
        custno = 10001 + i
        name = company_names[i]
        created = date(2015, 1, 1) + timedelta(days=rng.randrange(0, 2500))
        customers.append((custno, name, rng.choice("DDRG"), rng.choice(REGIONS)[0],
                          rng.choice(reps), rng.choice([5000, 10000, 25000, 50000]),
                          f"ap{custno}@{name.split()[0].lower()}{i % 7}.example", day(created),
                          "Y" if rng.random() < 0.9 else "N"))
    conn.executemany("INSERT INTO CUSTMAST VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", customers)

    clerks = list(range(526, 541))
    pmt_id, shp_id = 1, 90001
    for n in range(2500):
        ordno = 700001 + n
        ordered = date(2022, 1, 3) + timedelta(days=rng.randrange(0, 1090))
        ok_clerks = [c for c in clerks if c not in terminated or terminated[c] > day(ordered)]
        status = rng.choices("COX", weights=[90, 6, 4])[0]
        shipped = ordered + timedelta(days=rng.randrange(0, 10)) if status == "C" else None
        whse = rng.randint(1, 6)
        total = 0.0
        for line in range(1, rng.randint(1, 5) + 1):
            item = rng.choice(items)[0]
            qty = rng.randint(1, 12)
            total += qty * price[item]
            conn.execute("INSERT INTO ORDDTL VALUES (?, ?, ?, ?, ?, ?)",
                         (ordno, line, item, qty, price[item], qty * price[item]))
        conn.execute("INSERT INTO ORDHDR VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (ordno, 10001 + rng.randrange(300), day(ordered),
                      day(shipped) if shipped else None, rng.choice(ok_clerks), whse, total,
                      status))
        if status != "C":
            continue
        # closed orders have one shipment and are paid in full, in one or two parts
        conn.execute("INSERT INTO SHPMT VALUES (?, ?, ?, ?, ?, ?)",
                     (shp_id, ordno, whse, rng.choice(["UPS", "FEDEX", "XPO", "ESTES"]),
                      day(shipped), f"1Z{rng.randrange(10**11, 10**12)}{shp_id}"))
        shp_id += 1
        parts = [total]
        if rng.random() < 0.15:
            first = round(total * 0.5 * 4) / 4
            parts = [first, total - first]
        for amount in parts:
            paid = shipped + timedelta(days=rng.randrange(1, 45))
            conn.execute("INSERT INTO PMTS VALUES (?, ?, ?, ?, ?)",
                         (pmt_id, ordno, day(paid), amount, rng.choice(["ACH", "CHK", "CRD"])))
            pmt_id += 1

    for whse in range(1, 7):
        for item in items:
            on_hand = rng.randrange(0, 500)
            counted = date(2024, 6, 1) + timedelta(days=rng.randrange(0, 200))
            conn.execute("INSERT INTO INVBAL VALUES (?, ?, ?, ?, ?)",
                         (whse, item[0], on_hand, rng.randrange(0, on_hand + 1), day(counted)))

    # REC_KEY holds keys of whatever table TBL names, so it has no single parent
    for log_id in range(1, 501):
        table = rng.choice(["CUSTMAST", "ITEMMAST", "ORDHDR"])
        rec = {"CUSTMAST": str(10001 + rng.randrange(300)),
               "ITEMMAST": f"P-{10001 + rng.randrange(400)}",
               "ORDHDR": str(700001 + rng.randrange(2500))}[table]
        stamp = date(2023, 1, 1) + timedelta(days=rng.randrange(0, 700))
        conn.execute("INSERT INTO X_AUDIT_LOG VALUES (?, ?, ?, ?, ?)",
                     (log_id, table, rec, 501 + rng.randrange(30),
                      f"{day(stamp)} {rng.randrange(8, 18):02d}:{rng.randrange(60):02d}:00"))


def plant(conn):
    """The 15 problems. Each one matches an [[issues]] entry in heldout.toml."""
    run = conn.execute
    # 1. three items were deleted, the order lines that sold them remain
    run("DELETE FROM INVBAL WHERE ITEM_ID IN ('P-10044', 'P-10187', 'P-10302')")
    run("DELETE FROM ITEMMAST WHERE ITEM_ID IN ('P-10044', 'P-10187', 'P-10302')")
    # 2. two customers were deleted, their orders remain
    run("DELETE FROM CUSTMAST WHERE CUSTNO IN (10057, 10211)")
    # 3. six payments were keyed against order numbers that don't exist
    run("UPDATE PMTS SET ORDNO = ORDNO + 900000 WHERE PMT_ID IN (40, 310, 777, 1203, 1650, 2188)")
    # 4. three customers were entered twice
    run("""INSERT INTO CUSTMAST
           SELECT CUSTNO + 291, CNAME, CTYPE, REGN_CD, SLSREP, CRLIMIT, EMAIL_ADDR, CRT_DT, ACTV_FLG
           FROM CUSTMAST WHERE CUSTNO IN (10010, 10120, 10230)""")
    # 5. two vendors were entered twice
    run("""INSERT INTO VENDOR SELECT VNDR_NO + 26, VNAME, CNTRY, PAY_TERMS
           FROM VENDOR WHERE VNDR_NO IN (2005, 2006)""")
    # 6. four items have a negative cost
    run("""UPDATE ITEMMAST SET STD_COST = -STD_COST
           WHERE ITEM_ID IN ('P-10020', 'P-10133', 'P-10250', 'P-10377')""")
    # Orders for the next few problems are picked from different stretches of
    # order numbers, so no order ends up with two problems.
    def orders(after, count, status="C"):
        rows = conn.execute(
            """SELECT ORDNO FROM ORDHDR WHERE ORDNO > ? AND STAT = ?
               AND CUSTNO IN (SELECT CUSTNO FROM CUSTMAST)
               AND ENTRD_BY IN (SELECT EMPNO FROM EMPL WHERE TERM_DT IS NULL)
               ORDER BY ORDNO LIMIT ?""",
            (after, status, count)).fetchall()
        return [ordno for (ordno,) in rows]

    # 7. five orders shipped before they were placed
    for ordno in orders(700100, 5):
        run("UPDATE ORDHDR SET SHIP_DT = date(ORD_DT, '-4 days') WHERE ORDNO = ?", (ordno,))
        run("""UPDATE SHPMT SET SHP_DT = (SELECT SHIP_DT FROM ORDHDR o WHERE o.ORDNO = SHPMT.ORDNO)
               WHERE ORDNO = ?""", (ordno,))
    # 8. three open orders are dated seven years ahead
    for ordno in orders(701500, 3, status="O"):
        run("UPDATE ORDHDR SET ORD_DT = date(ORD_DT, '+7 years') WHERE ORDNO = ?", (ordno,))
    # 9. five order totals are 100 more than their lines add up to
    for ordno in orders(700600, 5):
        run("UPDATE ORDHDR SET ORD_TOT = ORD_TOT + 100 WHERE ORDNO = ?", (ordno,))
    # 10. six line amounts are ten times quantity x price. The order total was
    # added up from the lines, so it carries the same mistake and still agrees.
    for ordno in orders(701000, 6):
        run("UPDATE ORDDTL SET EXT_AMT = QTY * UNIT_PRC * 10 WHERE ORDNO = ? AND LINE_NO = 1",
            (ordno,))
        run("""UPDATE ORDHDR SET ORD_TOT = (SELECT sum(EXT_AMT) FROM ORDDTL d
               WHERE d.ORDNO = ORDHDR.ORDNO) WHERE ORDNO = ?""", (ordno,))
        # keep "paid in full" true for these orders, so this stays one problem
        run("""UPDATE PMTS SET AMT = AMT + (SELECT QTY * UNIT_PRC * 9 FROM ORDDTL d
               WHERE d.ORDNO = ? AND d.LINE_NO = 1)
               WHERE PMT_ID = (SELECT max(PMT_ID) FROM PMTS WHERE ORDNO = ?)""",
            (ordno, ordno))
    # 11. four stock balances are below zero
    run("""UPDATE INVBAL SET QTY_OH = -QTY_OH - 3, QTY_RSV = 0 WHERE (WHSE_ID, ITEM_ID) IN
           ((1, 'P-10005'), (2, 'P-10111'), (4, 'P-10222'), (6, 'P-10333'))""")
    # 12. three customer emails lost their @
    run("""UPDATE CUSTMAST SET EMAIL_ADDR = replace(EMAIL_ADDR, '@', '')
           WHERE CUSTNO IN (10033, 10144, 10255)""")
    # 13. four orders were entered by people who had already left
    for empno, after in ((533, 702000), (539, 702200)):
        left = conn.execute("SELECT TERM_DT FROM EMPL WHERE EMPNO = ?", (empno,)).fetchone()[0]
        run("""UPDATE ORDHDR SET ENTRD_BY = ? WHERE ORDNO IN (
                   SELECT ORDNO FROM ORDHDR WHERE ORDNO > ? AND STAT = 'C' AND ORD_DT > ?
                   AND CUSTNO IN (SELECT CUSTNO FROM CUSTMAST) ORDER BY ORDNO LIMIT 2)""",
            (empno, after, left))
    # 14. seven shipment dates are in US format instead of YYYY-MM-DD
    run("""UPDATE SHPMT SET SHP_DT = strftime('%m/%d/%Y', SHP_DT)
           WHERE SHP_ID IN (90012, 90345, 90678, 91011, 91344, 91677, 92010)""")
    # 15. five customers have the placeholder creation date 1900-01-01
    run("""UPDATE CUSTMAST SET CRT_DT = '1900-01-01'
           WHERE CUSTNO IN (10008, 10077, 10166, 10199, 10288)""")


def main(path=DATA / "heldout.sqlite"):
    path = Path(path)
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    build(conn, random.Random(1997))
    plant(conn)
    conn.commit()
    conn.close()
    return path


if __name__ == "__main__":
    print(f"wrote {main()}")
