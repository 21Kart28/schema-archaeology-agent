"""The tables of data/merged.sqlite, and the code tables and notes inside it.

SYSCOD, SY_CODE and MIG_NOTE are part of the database. They explain everything
that looks wrong and isn't, so an agent that reads them can avoid every trap.
"""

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
