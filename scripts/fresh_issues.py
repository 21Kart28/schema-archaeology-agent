"""The 20 problems planted in data/fresh.sqlite.

make_fresh.py builds clean data first and calls plant() at the end. The numbers
in the comments are the order of the [[issues]] in ground_truth/fresh.toml.
What a mistake would have changed elsewhere is changed too: a bill with the
wrong price was also paid at that price.
"""


def ids(conn, query, *args):
    """The first column of a query's rows, as a list."""
    return [row[0] for row in conn.execute(query, args)]


def free_number(conn, table, key, where):
    """A skipped number, right after the first row that meets the condition."""
    return ids(conn, f"""SELECT {key} + 1 FROM {table} WHERE {where} AND {key} + 1 NOT IN
                     (SELECT {key} FROM {table}) ORDER BY {key} LIMIT 1""")[0]


def plant_water(conn, rng):
    """Problems 1-7."""
    run = conn.execute
    # accounts whose bills are all plain ones, so that no bill gets two problems
    plain = """AcctNo IN (SELECT AcctNo FROM tBill GROUP BY AcctNo
                          HAVING count(*) = 18 AND min(BillCd) = 'R' AND max(BillCd) = 'R'
                          AND count(DISTINCT MtrKey) = 1 AND max(CurrRead) < 99000
                          AND min(PrevRead) > 2000)"""
    paid_once = """BillSt = 'P' AND 1 = (SELECT count(*) FROM tRcpt
                                         WHERE Src = 'U' AND RefNo = BillNo)"""
    homes = f"AcctNo IN (SELECT AcctNo FROM tAcct WHERE RateCd = 'RES') AND {plain}"
    pool = ids(conn, f"SELECT DISTINCT AcctNo FROM tBill WHERE {homes} ORDER BY 1")
    rng.shuffle(pool)

    def one_bill(account, first, last):
        return rng.choice(ids(conn, f"""SELECT BillNo FROM tBill WHERE AcctNo = ? AND {paid_once}
                                        AND BillDt BETWEEN ? AND ? ORDER BY 1""",
                              account, first, last))

    def reprice(bill, rate_day):
        """Work out the charge again with the rates of a day. The receipt follows."""
        run("""UPDATE tBill SET Charge = (SELECT BaseChg + Usage * PerUnit FROM tRate
               WHERE RateCd = 'RES' AND FromDt <= ? ORDER BY FromDt DESC LIMIT 1)
               WHERE BillNo = ?""", (rate_day, bill))
        run("""UPDATE tRcpt SET Amt = (SELECT Charge FROM tBill WHERE BillNo = RefNo)
               WHERE Src = 'U' AND RefNo = ?""", (bill,))

    # 1. six readings were typed with one digit too low, below the reading before
    for month in ("2022-06", "2022-10", "2023-02", "2023-08", "2024-02", "2024-06"):
        run("""UPDATE tRead SET ReadVal = ReadVal - 1000, ReadCd = 'A'
               WHERE substr(ReadDt, 1, 7) = ? AND MtrRef =
               (SELECT RadioNo FROM tMtr JOIN tBill USING (MtrKey) WHERE AcctNo = ?)""",
            (month, pool.pop()))
    # 2. seven bills were priced at a rate that was no longer in force
    for i in range(7):
        if i < 4:
            reprice(one_bill(pool.pop(), "2023-08-01", "2024-06-30"), "2023-06-30")
        else:
            reprice(one_bill(pool.pop(), "2024-08-01", "2024-11-30"), "2024-06-30")
    # 3. eight bills don't start where the last one ended, so water was billed twice
    for i in range(8):
        bill = one_bill(pool.pop(), "2022-04-01", "2024-10-30")
        extra = rng.randint(12, 48)
        run("UPDATE tBill SET PrevRead = PrevRead - ?, Usage = Usage + ? WHERE BillNo = ?",
            (extra, extra, bill))
        reprice(bill, run("SELECT BillDt FROM tBill WHERE BillNo = ?", (bill,)).fetchone()[0])
    # 4. four bills were reissued but the wrong one was never cancelled
    for bill in rng.sample(ids(conn, "SELECT BillNo FROM tBill WHERE BillSt = 'X' ORDER BY 1"), 4):
        run("UPDATE tBill SET BillSt = 'O' WHERE BillNo = ?", (bill,))
    # 5. since 2023 two neighbors have each been billed for the other's meter
    a, b = run(f"""SELECT a.AcctNo, b.AcctNo FROM tAcct a JOIN tSvcLoc x ON x.LocKey = a.LocKey
                   JOIN tSvcLoc y ON y.ParcelNo = x.ParcelNo AND y.LocKey > x.LocKey
                   JOIN tAcct b ON b.LocKey = y.LocKey
                   WHERE a.AcctNo IN (SELECT AcctNo FROM tBill WHERE {homes})
                     AND b.AcctNo IN (SELECT AcctNo FROM tBill WHERE {homes})
                     AND a.AcctNo IN ({','.join(map(str, pool))})
                     AND b.AcctNo IN ({','.join(map(str, pool))})
                   ORDER BY a.AcctNo LIMIT 1""").fetchone()
    run("""UPDATE tBill SET AcctNo = CASE AcctNo WHEN ? THEN ? ELSE ? END
           WHERE AcctNo IN (?, ?) AND BillDt > '2023-01-01'""", (a, b, a, a, b))
    # 6. six closed accounts got another bill, for water the next tenant was billed for
    closed = ids(conn, """SELECT a.AcctNo FROM tAcct a JOIN tAcct n ON n.LocKey = a.LocKey
                     AND n.OpenDt > a.CloseDt JOIN tBill b ON b.AcctNo = n.AcctNo
                     WHERE a.CloseDt BETWEEN '2022-06-01' AND '2024-05-01'
                     GROUP BY a.AcctNo HAVING max(BillCd) = 'R' AND min(BillCd) = 'R'
                     ORDER BY a.AcctNo""")
    for account in rng.sample(closed, 6):
        meter, day, before, now, used, amount = run("""
            SELECT MtrKey, BillDt, PrevRead, CurrRead, Usage, Charge FROM tBill WHERE AcctNo =
              (SELECT n.AcctNo FROM tAcct n JOIN tAcct a ON a.LocKey = n.LocKey
               WHERE a.AcctNo = ? AND n.OpenDt > a.CloseDt) ORDER BY BillDt LIMIT 1""",
            (account,)).fetchone()
        run("INSERT INTO tBill VALUES (?, ?, ?, 'R', ?, ?, ?, ?, ?, 'O', NULL)",
            (free_number(conn, "tBill", "BillNo", f"BillDt = '{day}'"), account, meter, day,
             before, now, used, amount))
    # 7. two meters were deleted, their radios still send readings
    empty = ids(conn, """SELECT MtrKey FROM tMtr WHERE LocKey NOT IN (SELECT LocKey FROM tAcct)
                         ORDER BY 1""")
    for meter in rng.sample(empty, 2):
        run("DELETE FROM tMtr WHERE MtrKey = ?", (meter,))


def plant_permits(conn, rng):
    """Problems 8-13."""
    run = conn.execute
    # 8. three parcels were deleted, permits still refer to them
    for pid in rng.sample(ids(conn, """
            SELECT pid FROM parcl JOIN pmts USING (pid) WHERE yrblt = 0 AND st = 'A'
            AND split IS NULL GROUP BY pid HAVING count(*) = 3 ORDER BY pid"""), 3):
        run("DELETE FROM parcl WHERE pid = ?", (pid,))
    # 9. five parcels have a year that can't be a year of construction
    built = ids(conn, "SELECT pid FROM parcl WHERE yrblt > 1900 AND acres < 4 ORDER BY pid")
    for pid, year in zip(rng.sample(built, 5), (197, 1098, 2203, 9175, 19)):
        run("UPDATE parcl SET yrblt = ? WHERE pid = ?", (year, pid))
    # 10. six permits were finalled on the day their final inspection failed again
    again = ids(conn, """SELECT ino FROM insp JOIN pmts USING (pno) WHERE ityp = 'FIN'
                         AND res = 'P' AND prev IS NOT NULL AND pst = 'F' ORDER BY ino""")
    failed = rng.sample(again, 6)
    for ino in failed:
        run("UPDATE insp SET res = 'F' WHERE ino = ?", (ino,))
    # 11. five repeat inspections name a failed inspection of another permit
    others = ids(conn, "SELECT ino FROM insp WHERE ityp = 'FRM' AND prev IS NOT NULL ORDER BY ino")
    for ino in rng.sample(others[5:], 5):
        run("""UPDATE insp SET prev = (SELECT max(o.ino) FROM insp o WHERE o.ino < insp.prev
               AND o.res = 'F' AND o.ityp = 'FRM' AND o.pno != insp.pno) WHERE ino = ?""", (ino,))
    # 12. seven plan review fees aren't 75% of the building fee
    for pno in rng.sample(ids(conn, """SELECT pno FROM pmts WHERE pst = 'F'
                                       AND ptyp IN ('AC', 'AL') ORDER BY pno"""), 7):
        run("UPDATE pmtfee SET amt = amt * 2 / 3 WHERE pno = ? AND fcd = 'PLN'", (pno,))
        run("UPDATE pmts SET fee = (SELECT sum(amt) FROM pmtfee f WHERE f.pno = pmts.pno) "
            "WHERE pno = ?", (pno,))
        run("UPDATE tRcpt SET Amt = (SELECT fee FROM pmts WHERE pno = RefNo) "
            "WHERE Src = 'P' AND RefNo = ?", (pno,))
    # 13. five permits were issued on parcels that no longer existed
    late = ids(conn, """SELECT pno FROM pmts WHERE appl = ctr AND ptyp = 'FN' AND pst = 'F'
                        AND appdt > '2023-11-15' AND pid IN (SELECT pid FROM parcl
                        WHERE st = 'A') ORDER BY pno""")
    gone = ids(conn, "SELECT pid FROM parcl WHERE st = 'R' ORDER BY pid")
    for pno, pid in zip(rng.sample(late, 5), rng.sample(gone, 5)):
        run("UPDATE pmts SET pid = ? WHERE pno = ?", (pid, pno))


def plant_payables(conn, rng):
    """Problems 14-17."""
    run = conn.execute
    regular = ids(conn, """SELECT vch FROM vchr JOIN chk USING (vch) WHERE vknd = 'R' AND vst = 'P'
                           AND vchr.amt BETWEEN 1500 AND 7000 AND vdt < '2024-08-01'
                           GROUP BY vch HAVING count(*) = 1 AND max(cst) = 'C' ORDER BY vch""")
    rng.shuffle(regular)
    # 14. four invoices were entered and paid twice, the second time without the dash
    for _ in range(4):
        old = regular.pop()
        new = free_number(conn, "vchr", "vch", f"vch > {old + 25}")
        run("""INSERT INTO vchr SELECT ?, vno, replace(vinv, '-', ''), vknd,
               (SELECT vdt FROM vchr WHERE vch = ?), amt, ret, apprv, vst
               FROM vchr WHERE vch = ?""",
            (new, new - 1, old))
        run("INSERT INTO vchrln SELECT ?, ln, gl, dno, amt FROM vchrln WHERE vch = ?", (new, old))
        check = free_number(conn, "chk", "ckno", "ckdt > (SELECT date(vdt, '+6 days') FROM vchr "
                                                 f"WHERE vch = {new})")
        run("""INSERT INTO chk SELECT ?, ?, c.ckdt, v.amt, 'C', date(c.ckdt, '+7 days')
               FROM chk c, vchr v WHERE c.ckno = ? AND v.vch = ?""", (check, new, check - 1, new))
    # 15. five vouchers were approved by someone who may not sign for that much
    small = ids(conn, "SELECT eno FROM pers WHERE aplim IS NOT NULL ORDER BY aplim")[:2]
    large = set(ids(conn, "SELECT vch FROM vchr WHERE amt > 5000"))
    over = [vch for vch in regular if vch in large]
    for i, vch in enumerate(over[:5]):
        run("UPDATE vchr SET apprv = ? WHERE vch = ?", (small[i % 2], vch))
        regular.remove(vch)
    # 16. on five checks two digits of the voucher's amount are swapped
    swapped = 0
    while swapped < 5:
        vch = regular.pop()
        amount = run("SELECT amt FROM vchr WHERE vch = ?", (vch,)).fetchone()[0]
        text = f"{amount:.2f}"
        if text[1] == text[2]:
            continue
        run("UPDATE chk SET amt = ? WHERE vch = ?", (float(text[0] + text[2] + text[1] + text[3:]),
                                                     vch))
        swapped += 1
    # 17. four void checks were cashed all the same
    for check in rng.sample(ids(conn, "SELECT ckno FROM chk WHERE cst = 'V' ORDER BY ckno"), 4):
        run("UPDATE chk SET clrdt = date(ckdt, '+11 days') WHERE ckno = ?", (check,))


def plant_counter(conn, rng):
    """Problems 18-20."""
    run = conn.execute
    # 18. five first offences were charged double
    first = ids(conn, """SELECT CiteNo FROM tCite c WHERE CiteSt = 'P' AND Rep = 'N' AND NOT EXISTS
                         (SELECT 1 FROM tCite o WHERE o.ViolKey = c.ViolKey AND o.OffCd = c.OffCd
                          AND o.CiteNo != c.CiteNo) ORDER BY CiteNo""")
    for cite in rng.sample(first, 5):
        run("UPDATE tCite SET FineAmt = FineAmt * 2 WHERE CiteNo = ?", (cite,))
        run("UPDATE tRcpt SET Amt = Amt * 2 WHERE Src = 'C' AND RefNo = ?", (cite,))
    # 19. five times two groups were promised the same room at the same time
    rooms = ids(conn, """SELECT BkgNo FROM tBkg b JOIN tFac f ON f.FacKey = b.FacKey WHERE Shr = 'N'
                    AND BkgSt = 'C' AND SeriesOf IS NULL AND StartTs BETWEEN '2022-03-01' AND
                    '2024-10-01' AND BkgNo NOT IN (SELECT SeriesOf FROM tBkg WHERE SeriesOf > 0)
                    ORDER BY BkgNo""")
    clients = ids(conn, "SELECT DISTINCT CustKey FROM tBkg ORDER BY 1")
    for old in rng.sample(rooms, 5):
        new = free_number(conn, "tBkg", "BkgNo", f"BkgNo > {old}")
        run("""INSERT INTO tBkg SELECT ?, FacKey, ?, strftime('%Y-%m-%d %H:%M', StartTs, '+1 hour'),
               EndTs, Fee - (SELECT HrRate FROM tFac f WHERE f.FacKey = tBkg.FacKey), 'C', ApprBy,
               NULL FROM tBkg WHERE BkgNo = ?""", (new, rng.choice(clients), old))
        receipt = free_number(conn, "tRcpt", "RcptNo", "RcptDt > (SELECT date(StartTs, '-40 days') "
                                                       f"FROM tBkg WHERE BkgNo = {new})")
        run("""INSERT INTO tRcpt SELECT ?, RcptDt, 'R', ?, (SELECT Fee FROM tBkg WHERE BkgNo = ?),
               'CK', NULL, (SELECT min(Cashier) FROM tRcpt WHERE Tender = 'CK')
               FROM tRcpt WHERE RcptNo = ?""", (receipt, new, new, receipt - 1))
    # 20. five card payments went through twice
    single = ids(conn, """SELECT RcptNo FROM tRcpt r WHERE Tender = 'CC' AND Src = 'U'
                          AND RcptNo + 1 NOT IN (SELECT RcptNo FROM tRcpt)
                          AND RcptDt BETWEEN '2022-03-01' AND '2024-11-01'
                          AND 1 = (SELECT count(*) FROM tRcpt o WHERE o.AuthNo = r.AuthNo)
                          AND 1 = (SELECT count(*) FROM tRcpt o
                                   WHERE o.Src = 'U' AND o.RefNo = r.RefNo)
                          ORDER BY RcptNo""")
    for receipt in rng.sample(single, 5):
        run("""INSERT INTO tRcpt SELECT RcptNo + 1, RcptDt, Src, RefNo, Amt, Tender, AuthNo, Cashier
               FROM tRcpt WHERE RcptNo = ?""", (receipt,))


def plant(conn, rng):
    plant_water(conn, rng)
    plant_permits(conn, rng)
    plant_payables(conn, rng)
    plant_counter(conn, rng)
