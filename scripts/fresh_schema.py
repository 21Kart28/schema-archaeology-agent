"""The tables of data/fresh.sqlite, and the code table and notes inside it.

cds and memo are part of the database. They state the town's rules (what a bill
costs, who may sign a voucher) and explain everything that looks wrong and
isn't, so an agent that reads them can prove every problem and avoid every trap.
"""

SCHEMA = """
CREATE TABLE cds (fld VARCHAR(8), cd VARCHAR(4), dsc VARCHAR(80), PRIMARY KEY (fld, cd));
CREATE TABLE memo (mno INTEGER PRIMARY KEY, tb VARCHAR(8), fld VARCHAR(9), txt VARCHAR(80));
CREATE TABLE dept (dno INTEGER PRIMARY KEY, dname VARCHAR(30), head INTEGER);
CREATE TABLE pers (eno INTEGER PRIMARY KEY, nm VARCHAR(40), ttl VARCHAR(20), dno INTEGER,
                   sup INTEGER, hired DATE, lft DATE, aplim INTEGER);
CREATE TABLE names (nid INTEGER PRIMARY KEY, nm VARCHAR(40), knd CHAR(1), addr VARCHAR(40));
CREATE TABLE parcl (pid INTEGER PRIMARY KEY, apn CHAR(10) UNIQUE, situs VARCHAR(40), own INTEGER,
                    alf CHAR(4), acres DECIMAL(8,2), yrblt INTEGER, st CHAR(1), stdt DATE,
                    split INTEGER);
CREATE TABLE pmts (pno INTEGER PRIMARY KEY, ptyp CHAR(2), pid INTEGER, appl INTEGER, ctr INTEGER,
                   issby INTEGER, appdt DATE, issdt DATE, findt DATE, valn INTEGER,
                   fee DECIMAL(10,2), pst CHAR(1));
CREATE TABLE feesch (fcd CHAR(3) PRIMARY KEY, fdsc VARCHAR(30), basis CHAR(1), rate DECIMAL(8,2),
                     gl INTEGER, dno INTEGER);
CREATE TABLE pmtfee (pno INTEGER, seq INTEGER, fcd CHAR(3), amt DECIMAL(10,2),
                     PRIMARY KEY (pno, seq));
CREATE TABLE insp (ino INTEGER PRIMARY KEY, pno INTEGER, ityp CHAR(3), idt DATE, insr INTEGER,
                   res CHAR(1), prev INTEGER);
CREATE TABLE glac (gl INTEGER PRIMARY KEY, gdsc VARCHAR(30), gtyp CHAR(1), hdr INTEGER);
CREATE TABLE vend (vno INTEGER PRIMARY KEY, vnm VARCHAR(40), city VARCHAR(20));
CREATE TABLE vchr (vch INTEGER PRIMARY KEY, vno INTEGER, vinv VARCHAR(12), vknd CHAR(1), vdt DATE,
                   amt DECIMAL(12,2), ret DECIMAL(12,2), apprv INTEGER, vst CHAR(1));
CREATE TABLE vchrln (vch INTEGER, ln INTEGER, gl INTEGER, dno INTEGER, amt DECIMAL(12,2),
                     PRIMARY KEY (vch, ln));
CREATE TABLE chk (ckno INTEGER PRIMARY KEY, vch INTEGER, ckdt DATE, amt DECIMAL(12,2),
                  cst CHAR(1), clrdt DATE);

CREATE TABLE tUser (UserKey INTEGER PRIMARY KEY, LoginNm VARCHAR(16), EmpNo INTEGER);
CREATE TABLE tCust (CustKey INTEGER PRIMARY KEY, CustNm VARCHAR(40), Phone CHAR(12),
                    NameRef INTEGER);
CREATE TABLE tSvcLoc (LocKey INTEGER PRIMARY KEY, ParcelNo CHAR(10), SvcAddr VARCHAR(40));
CREATE TABLE tAcct (AcctNo INTEGER PRIMARY KEY, CustKey INTEGER, LocKey INTEGER, RateCd CHAR(3),
                    OpenDt DATE, CloseDt DATE, BillToRef INTEGER);
CREATE TABLE tMtr (MtrKey INTEGER PRIMARY KEY, RadioNo INTEGER UNIQUE, LocKey INTEGER,
                   InstallDt DATE, RemoveDt DATE);
CREATE TABLE tRead (ReadKey INTEGER PRIMARY KEY, MtrRef INTEGER, ReadDt DATE, ReadVal INTEGER,
                    ReadCd CHAR(1));
CREATE TABLE tRate (RateCd CHAR(3), FromDt DATE, BaseChg DECIMAL(8,2), PerUnit DECIMAL(8,2),
                    PRIMARY KEY (RateCd, FromDt));
CREATE TABLE tBill (BillNo INTEGER PRIMARY KEY, AcctNo INTEGER, MtrKey INTEGER, BillCd CHAR(1),
                    BillDt DATE, PrevRead INTEGER, CurrRead INTEGER, Usage INTEGER,
                    Charge DECIMAL(10,2), BillSt CHAR(1), RebillOf INTEGER);
CREATE TABLE tOffense (OffCd CHAR(4) PRIMARY KEY, Descr VARCHAR(40), Fine INTEGER, GlAcct INTEGER);
CREATE TABLE tCite (CiteNo INTEGER PRIMARY KEY, CiteDt DATE, OffCd CHAR(4), LocNo INTEGER,
                    Addr VARCHAR(40), ViolKey INTEGER, ViolNm VARCHAR(40), Officer INTEGER,
                    Rep CHAR(1), FineAmt INTEGER, CiteSt CHAR(1));
CREATE TABLE tFac (FacKey INTEGER PRIMARY KEY, FacNm VARCHAR(40), ParentFac INTEGER,
                   ParcelNo CHAR(10), Shr CHAR(1), HrRate INTEGER, GlAcct INTEGER, MgrUser INTEGER);
CREATE TABLE tBkg (BkgNo INTEGER PRIMARY KEY, FacKey INTEGER, CustKey INTEGER,
                   StartTs VARCHAR(16), EndTs VARCHAR(16), Fee DECIMAL(8,2),
                   BkgSt CHAR(1), ApprBy INTEGER, SeriesOf INTEGER);
CREATE TABLE tRcpt (RcptNo INTEGER PRIMARY KEY, RcptDt DATE, Src CHAR(1), RefNo INTEGER,
                    Amt DECIMAL(10,2), Tender CHAR(2), AuthNo CHAR(7), Cashier INTEGER);
"""

# Real systems index the columns they join on. Without these some honest
# queries would run into the 5 second timeout.
INDEXES = [
    "parcl (own)", "pmts (pid)", "insp (pno)", "insp (prev)", "vchr (vno)", "chk (vch)",
    "tAcct (LocKey)", "tAcct (CustKey)", "tMtr (LocKey)", "tRead (MtrRef, ReadDt)",
    "tBill (AcctNo, BillDt)", "tBill (MtrKey, BillDt)", "tBill (RebillOf)", "tCite (ViolKey)",
    "tCite (LocNo)", "tBkg (FacKey, StartTs)", "tBkg (CustKey)", "tRcpt (Src, RefNo)",
    "tRcpt (AuthNo)",
]

CDS = [
    ("names", "O", "Owner of property"), ("names", "C", "Contractor"),
    ("names", "X", "Other: past owner, neighbor, complainant"),
    ("st", "A", "Active parcel"),
    ("st", "R", "Retired. The land was split into new parcels on stdt"),
    ("ptyp", "AC", "Accessory building"), ("ptyp", "AL", "Alteration"), ("ptyp", "RF", "Roofing"),
    ("ptyp", "EL", "Electrical"), ("ptyp", "GR", "Grading"), ("ptyp", "FN", "Fence"),
    ("pst", "A", "Applied for, not issued yet"), ("pst", "I", "Issued, work going on"),
    ("pst", "F", "Finalled, work done and accepted"), ("pst", "W", "Withdrawn before issue"),
    ("basis", "F", "Flat fee, rate is the amount"),
    ("basis", "V", "rate is per 1,000 of the permit's valuation (valn)"),
    ("basis", "P", "rate is a percentage of the BLD fee on the same permit"),
    ("ityp", "FTG", "Footing"), ("ityp", "FRM", "Framing"), ("ityp", "WIR", "Wiring"),
    ("ityp", "FIN", "Final inspection"),
    ("res", "P", "Passed"), ("res", "F", "Failed, has to be inspected again"),
    ("gtyp", "A", "Asset"), ("gtyp", "R", "Revenue"), ("gtyp", "E", "Expense"),
    ("vknd", "R", "Regular vendor invoice"),
    ("vknd", "S", "Standing voucher, paid monthly. vinv is the contract number"),
    ("vknd", "C", "Construction progress invoice, part of it is held back (ret)"),
    ("vst", "O", "Open"), ("vst", "P", "Paid"),
    ("cst", "O", "Outstanding, not at the bank yet"), ("cst", "C", "Cleared by the bank on clrdt"),
    ("cst", "V", "Void, never went to the bank. A new check replaces it"),
    ("ReadCd", "A", "Actual reading"), ("ReadCd", "E", "Estimated, nobody got to the meter"),
    ("ReadCd", "O", "Actual, the dial rolled over from 99999 to 00000"),
    ("BillCd", "R", "Regular"), ("BillCd", "F", "Final bill after the account was closed"),
    ("BillCd", "A", "Reissued with a corrected reading, RebillOf = bill it replaces"),
    ("BillSt", "O", "Open"), ("BillSt", "P", "Paid"),
    ("BillSt", "X", "Cancelled because it was reissued"),
    ("RateCd", "RES", "Residential"), ("RateCd", "COM", "Commercial"),
    ("CiteSt", "O", "Open"), ("CiteSt", "P", "Paid"), ("CiteSt", "D", "Dismissed"),
    ("Rep", "N", "First offence, normal fine"),
    ("Rep", "Y", "Same person, same offence within 365 days. The fine doubles"),
    ("Shr", "N", "One group at a time"), ("Shr", "Y", "Open to several groups at the same time"),
    ("BkgSt", "C", "Confirmed"), ("BkgSt", "X", "Cancelled, the time is free again"),
    ("Src", "U", "Utility bill"), ("Src", "P", "Permit fees"), ("Src", "C", "Citation"),
    ("Src", "R", "Facility booking"),
    ("Tender", "CA", "Cash"), ("Tender", "CK", "Check"), ("Tender", "CC", "Card, has an AuthNo"),
]

# One line per row and at most 80 characters, which is where the agent's tools
# cut long text off. Everything that explains a trap has to be readable.
MEMO = [
    ("", "", "Lower case: land, permits, finance (2003). t...: counter system (2014)."),
    ("", "", "Both systems were copied into this database on 2025-01-06."),
    ("parcl", "yrblt", "0 means nothing is built on the parcel."),
    ("parcl", "split", "The parcel this one was cut from."),
    ("pmts", "pid", "Old permits stay on the retired parcel."),
    ("pmts", "pid", "Nothing is issued on a parcel after it was retired."),
    ("pmts", "pst", "A permit is finalled once its final inspection (FIN) has passed."),
    ("pmts", "pst", "Fence permits (FN) are the exception, they need no inspection."),
    ("insp", "prev", "The failed inspection this one repeats, on the same permit."),
    ("vchr", "apprv", "Nobody may approve more than their limit (pers.aplim)."),
    ("vchr", "ret", "Retainage, kept until the job is done. The check is amt less ret."),
    ("tAcct", "CloseDt", "One final bill (F) follows at the next reading, then no more bills."),
    ("tSvcLoc", "LocKey", "A location without an account is empty. Its meter is still read."),
    ("tMtr", "InstallDt", "A new meter starts at 0, so the first bill on it does too."),
    ("tMtr", "RemoveDt", "The old meter was read the day before and is on that month's bill."),
    ("tBill", "PrevRead", "Same as CurrRead on the account's last bill that wasn't cancelled."),
    ("tBill", "Usage", "CurrRead - PrevRead, plus 100000 if the dial rolled over."),
    ("tBill", "Charge", "BaseChg + Usage * PerUnit, at the rate in force on BillDt."),
    ("tBill", "BillSt", "P once the receipts add up to the charge. It may be paid in parts."),
    ("tRcpt", "AuthNo", "One card payment can cover several bills. Each gets its own receipt."),
    ("tRcpt", "RefNo", "Number of the bill, permit, citation or booking, see Src."),
]

FIRST = """Adele Amos Anita Arlo Beatriz Blake Bridget Calvin Cecily Clyde Colette Darius Delia
Desmond Edith Elliot Esme Fabian Faye Felix Flora Gideon Gwen Harlan Hattie Hector Ida Irving
Ivy Jasper Joan Kendra Kurt Leona Lionel Lucia Magnus Marcy Milo Nadia Neville Noreen Omar Opal
Percy Petra Ramona Reuben Rhoda Roland Selma Silas Tamsin Theo Ursula Vaughn Viola Walter Willa
Winston""".split()
LAST = """Ackerly Albright Barrow Beckwith Bellamy Birch Blackwood Bramley Burdett Caldwell Carver
Chadwick Coppola Crane Dalton Delgado Denholm Dunmore Easton Ellery Emsley Fairbank Fenwick Finch
Garland Gillespie Granger Hargrove Hathaway Hobbs Holloway Ingram Jessup Kimball Kirkland Lachance
Langley Lockhart Lowell Maddox Marlowe Mercer Mulligan Nesbitt Norwood Oakley Osgood Pemberton
Pickett Prescott Quimby Radcliffe Ramsey Redfern Rowland Sandoval Sayers Sheffield Stanhope Stroud
Tackett Thorne Tolliver Upton Vance Wakefield Weatherby Whitlock Winslow Yarrow Yates Zeller""".split()
STREETS = [f"{name} {kind}" for name, kind in zip(
    """Alder Aspen Bayberry Beacon Bridge Canal Cedar Chapel Cherry Church Clay Cooper Cottage
Creek Depot Dogwood Elm Fern Ferry Foundry Fuller Grove Harbor Hickory High Hill Juniper Laurel
Lily Linden Locust Main Maple Meadow Mill Mulberry Oak Orchard Park Pearl Pine Pond Poplar
Prospect Quarry River School Spring Spruce Summit Sycamore Union Vine Walnut Water Willow""".split(),
    ["St", "Ave", "Rd", "Ln", "Ct"] * 12)]
TRADES = ["Roofing", "Electric", "Builders", "Fencing", "Paving", "Carpentry", "Masonry"]
SUPPLIES = ["Office Supply", "Chemical", "Tire & Auto", "Uniforms", "Printing", "Pipe & Valve",
            "Landscaping", "Fuel", "Janitorial", "Software"]
TOWNS = ["Hollis Ferry", "Bramwell", "East Corning", "Tilbury", "Marsh Landing", "Oxbow",
         "Penfield", "Stony Gap"]
