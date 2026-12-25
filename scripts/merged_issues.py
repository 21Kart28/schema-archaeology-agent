"""The 30 problems planted in data/merged.sqlite.

make_merged.py builds clean data first and calls plant() at the end. The
numbers in the comments are the order of the [[issues]] in
ground_truth/merged.toml.
"""


def ids(conn, query, *args):
    """The first column of a query's rows, as a list."""
    return [row[0] for row in conn.execute(query, args)]


def plant_harlan(conn, rng):
    """Problems 1-13. Each one matches an [[issues]] entry in merged.toml."""
    run = conn.execute

    def orders(after, count, extra=""):
        """Shipped orders with nothing special about them. Every problem takes
        its orders from its own stretch of numbers, so none gets two."""
        return ids(conn, f"""SELECT ORD FROM ORDHED o JOIN INVHED i ON i.IORD = o.ORD
                       JOIN SHPHED s ON s.SORD = o.ORD JOIN CUSMAS c ON c.CUS = o.OCUS
                       JOIN CSHRCT r ON r.RINV = i.INV
                       WHERE ORD > ? AND PARCUS IS NULL AND ODAT < '2024-07-01' {extra}
                       GROUP BY ORD HAVING count(DISTINCT INV) = 1 AND count(DISTINCT RCT) = 1
                       ORDER BY ORD LIMIT {count}""", after)

    # 1. five customers were entered twice, with the name and tax id typed differently
    plain = """SELECT CUS FROM CUSMAS WHERE PARCUS IS NULL AND CTAX LIKE '%-%'
               AND CUS NOT IN (SELECT PARCUS FROM CUSMAS WHERE PARCUS IS NOT NULL)
               AND CUS NOT IN (SELECT KEY_1 FROM XREF_CUST) AND CRTDT > '1998-12-31'"""
    for i, cus in enumerate(rng.sample(ids(conn, plain + " ORDER BY CUS"), 5)):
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
    overlaps = ids(conn, """SELECT PITM FROM PRCLST GROUP BY PITM HAVING count(*) = 2
                            ORDER BY PITM""")
    for itm in rng.sample(overlaps, 6):
        run("""UPDATE PRCLST SET PTODT = date(PTODT, '+45 days')
               WHERE PITM = ? AND PTODT IS NOT NULL""", (itm,))
    # 8. on five orders the commission shares don't add up to 100
    split = ids(conn, """SELECT SORD FROM COMSPL WHERE SORD BETWEEN 3300 AND 4000
                   GROUP BY SORD HAVING count(*) = 2 ORDER BY SORD LIMIT 5""")
    for i, order in enumerate(split):
        run("""UPDATE COMSPL SET SPCT = SPCT + ? WHERE SORD = ? AND SREP =
               (SELECT min(SREP) FROM COMSPL WHERE SORD = ?)""",
            ((10, -10, 5, -20, 15)[i], order, order))
    # 9. three clerks report to each other in a circle
    a, b, c = ids(conn, """SELECT EMP FROM EMPMAS WHERE ETTL = 'Clerk'
                           ORDER BY EMP LIMIT 3 OFFSET 11""")
    for emp, boss in ((a, b), (b, c), (c, a)):
        run("UPDATE EMPMAS SET SPVR = ? WHERE EMP = ?", (boss, emp))
    # 10. eight receipts were booked in a unit the item isn't stocked in
    for mov in rng.sample(ids(conn, "SELECT MOV FROM ITMMOV WHERE MTYP = 'R' ORDER BY MOV"), 8):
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

    def invoices(after, count):
        """Paid invoices with one receipt, again from separate stretches."""
        return ids(conn, f"""SELECT i.INV_ID FROM AR_INV i JOIN AR_RCPT r ON r.INV_ID = i.INV_ID
                       WHERE i.INV_ID > ? AND STATUS = 'P' GROUP BY i.INV_ID HAVING count(*) = 1
                       ORDER BY i.INV_ID LIMIT {count}""", after)

    # 14. eight items were deleted together with their stock, the order lines remain
    gone = rng.sample(ids(conn, """SELECT ITEM_ID FROM IM_ITEM WHERE ITEM_ID NOT IN
                             (SELECT ITEM FROM PO_LN) AND ITEM_ID NOT IN
                             (SELECT ITEM_ID FROM IM_TXN WHERE REF_TYPE = 'TR') AND ITEM_CODE
                             NOT IN (SELECT KEY_2 FROM XREF_ITEM) ORDER BY ITEM_ID"""), 8)
    for item in gone:
        for table in ("IM_ITEM", "IM_STOCK", "IM_TXN"):
            run(f"DELETE FROM {table} WHERE ITEM_ID = ?", (item,))
    # 15. two vendors were deleted from Harlan's vendor table, purchase orders
    # still use their numbers. No Harlan item is bought from them.
    run("""DELETE FROM VNDMAS WHERE upper(VNAM) IN (SELECT VEND_NAME FROM PO_HDR)
           AND VND NOT IN (SELECT IVND FROM ITMMAS)""")
    # 16. four items were entered twice, with the part number typed differently
    fine = ids(conn, """SELECT ITEM_ID FROM IM_ITEM WHERE ITEM_CODE NOT IN
                        (SELECT KEY_2 FROM XREF_ITEM) ORDER BY ITEM_ID""")
    for i, item in enumerate(rng.sample(fine, 4)):
        run("""INSERT INTO IM_ITEM SELECT ?, ?, replace(DESCR, 'MM', ' MM'),
               replace(MFR_PART, '-', ?), VEND_ID, UOM, STD_COST, LIST_PRICE
               FROM IM_ITEM WHERE ITEM_ID = ?""",
            (1101 + i, f"BP{51101 + i}", ("", " ", "", " ")[i], item))
    # 17. six order totals are in cents. Lines and invoice have the right amount.
    for order in ids(conn, """SELECT SO_ID FROM SO_HDR WHERE SO_ID > 700 AND STATUS = 'SH'
                              ORDER BY SO_ID LIMIT 6"""):
        run("UPDATE SO_HDR SET TOTAL = TOTAL * 100 WHERE SO_ID = ?", (order,))
    # 18. five orders were sold by someone who hadn't been hired yet
    late = run("SELECT min(SALES_ID) FROM SO_HDR").fetchone()[0]
    others = ids(conn, "SELECT DISTINCT SALES_ID FROM SO_HDR WHERE SALES_ID != ? ORDER BY 1", late)
    run("UPDATE HR_PERS SET START_DT = '2023-05-15' WHERE PERS_ID = ?", (late,))
    early = ids(conn, """SELECT SO_ID FROM SO_HDR WHERE SALES_ID = ? AND ORDER_DT < '2023-05-15'
                         ORDER BY SO_ID""", late)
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
    for who in ids(conn, "SELECT PERS_ID FROM HR_PERS WHERE END_DT IS NOT NULL ORDER BY 1 LIMIT 3"):
        run("UPDATE HR_PERS SET END_DT = date(START_DT, '-200 days') WHERE PERS_ID = ?", (who,))


def plant_shared(conn, rng):
    """Problems 23-30."""
    run = conn.execute

    # 23. five contact emails lost their @
    for contact in rng.sample(ids(conn, "SELECT CONT_ID FROM AR_CONT ORDER BY 1"), 5):
        run("UPDATE AR_CONT SET EMAIL = replace(EMAIL, '@', '') WHERE CONT_ID = ?", (contact,))
    # 24. four rows of the customer cross-reference join two different firms
    strangers = ids(conn, "SELECT CUST_ID FROM AR_CUST WHERE CUST_ID NOT IN "
                    "(SELECT KEY_2 FROM XREF_CUST) ORDER BY 1")
    for xid, cust in zip((22, 67, 101, 139), rng.sample(strangers, 4)):
        run("UPDATE XREF_CUST SET KEY_2 = ? WHERE XID = ?", (cust, xid))
    # 25. five rows of the item cross-reference name a code that doesn't exist
    for xid in (14, 48, 77, 109, 133):
        run("UPDATE XREF_ITEM SET KEY_2 = 'BP' || (substr(KEY_2, 3) + 9000) WHERE XID = ?",
            (xid,))
    # 26. five freight bills were entered twice
    top = run("SELECT max(BILL_ID) FROM FRT_BILL").fetchone()[0]
    bills = ids(conn, """SELECT BILL_ID FROM FRT_BILL WHERE CO = 'H' AND BILL_DT < '2024-11-01'
                         ORDER BY BILL_ID""")
    for i, bill in enumerate(rng.sample(bills, 5)):
        run("""INSERT INTO FRT_BILL SELECT ?, CO, CARR, PRO_NO, SHIP_REF, date(BILL_DT, '+30 days'),
               AMT FROM FRT_BILL WHERE BILL_ID = ?""", (top + 1 + i, bill))

    def entries(after, count):
        return ids(conn, f"""SELECT JE_ID FROM GL_JRNL WHERE JE_ID > ? AND SOURCE != 'ST'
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


def plant(conn, rng):
    plant_harlan(conn, rng)
    plant_brightwater(conn, rng)
    plant_shared(conn, rng)
