# What the agent handed over for OurAirports

> This is the `report.md` of a real run, unchanged below this box: Opus 5.6 on the public [OurAirports](https://ourairports.com/data/) data of December 25, 2026, one run, $0.75. Nobody planted anything in this database. An AI reviewer has checked the problems, no person has yet.

OurAirports-style aviation reference data: countries contain regions, regions contain airports, and airports have runways, radio frequencies and associated navaids. Airports are referenced by both id and ident; countries and regions by ISO code. References are intact (no orphans). Problems are duplicate/placeholder airports, wrong coordinates or region codes, inconsistent runway headings, thresholds and positions, impossible radio frequencies, and mislinked navaids.

_claude-opus-5-6, 8 steps, 75 queries, about $0.75. Stopped on: finish._

## How the tables relate

```mermaid
erDiagram
    runways }o--|| airports : "airport_ref"
    runways }o--|| airports : "airport_ident"
    airport_frequencies }o--|| airports : "airport_ref"
    airport_frequencies }o--|| airports : "airport_ident"
    navaids }o--|| airports : "associated_airport"
    navaids }o--|| countries : "iso_country"
    airports }o--|| countries : "iso_country"
    airports }o--|| regions : "iso_region"
    regions }o--|| countries : "iso_country"
```

| Column | Refers to | Orphans | Note |
|---|---|---|---|
| `runways.airport_ref` | `airports.id` | 0 |  |
| `runways.airport_ident` | `airports.ident` | 0 |  |
| `airport_frequencies.airport_ref` | `airports.id` | 0 |  |
| `airport_frequencies.airport_ident` | `airports.ident` | 0 |  |
| `navaids.associated_airport` | `airports.ident` | 0 |  |
| `navaids.iso_country` | `countries.code` | 0 |  |
| `airports.iso_country` | `countries.code` | 0 |  |
| `airports.iso_region` | `regions.code` | 0 |  |
| `regions.iso_country` | `countries.code` | 0 |  |

## Data problems

### 1. `airports`: Airports stored twice; the extra row is labelled as a duplicate in its own name

duplicate, 131 rows. Re-run this to see them:

```sql
SELECT id FROM airports WHERE lower(name) LIKE '%duplicate%'
```

### 2. `airports`: Unlabelled repeats: same name, type and exact coordinates as an earlier airport row

duplicate, 5 rows. Re-run this to see them:

```sql
SELECT a.id FROM airports a JOIN (SELECT name n,type t,latitude_deg la,longitude_deg lo,min(id) m FROM airports GROUP BY 1,2,3,4 HAVING count(*)>1) ON a.name=n AND a.type=t AND a.latitude_deg=la AND a.longitude_deg=lo WHERE a.id>m AND lower(a.name) NOT LIKE '%duplicate%'
```

### 3. `airports`: Placeholder rows that are not real airports: names say delete, bogus or non-existent

bad_value, 7 rows. Re-run this to see them:

```sql
SELECT id FROM airports WHERE lower(name) LIKE '%delete%' OR lower(name) LIKE '%(bogus)%' OR lower(name) LIKE '%non-existent%'
```

### 4. `airports`: Closed airports flagged as having scheduled airline service

mismatch, 9 rows. Re-run this to see them:

```sql
SELECT id FROM airports WHERE type='closed' AND scheduled_service='yes'
```

### 5. `airports`: Coordinates lie far outside the stated region/country (wrong sign, wrong position or wrong region code), e.g. Florida airports in the Falklands/Antarctica, Yuma AZ in US-AK

mismatch, 14 rows. Re-run this to see them:

```sql
SELECT id FROM airports WHERE (iso_region='US-FL' AND latitude_deg<20) OR (iso_region='US-MO' AND longitude_deg>0) OR (iso_region='US-AK' AND latitude_deg<50) OR (iso_region='US-TX' AND longitude_deg<-110) OR (iso_region='US-NV' AND longitude_deg>-110) OR (iso_region='CA-MB' AND longitude_deg<-120) OR (iso_region='EG-BA' AND longitude_deg>100) OR (iso_region='AU-NT' AND latitude_deg<-30) OR (iso_region='BR-PB' AND latitude_deg<-20) OR (iso_region='RU-NGR' AND longitude_deg>70) OR (iso_region='RU-KAM' AND longitude_deg BETWEEN 0 AND 100) OR (iso_country='VE' AND longitude_deg>0) OR (iso_country='AF' AND latitude_deg<0)
```

### 6. `runways`: Same runway/helipad stored more than once for an airport: every column but id is identical to an earlier row

duplicate, 18 rows. Re-run this to see them:

```sql
SELECT r.id FROM runways r JOIN (SELECT airport_ref a,le_ident l,he_ident h,length_ft x,width_ft w,surface s,le_latitude_deg la,le_longitude_deg lo,min(id) m FROM runways GROUP BY 1,2,3,4,5,6,7,8 HAVING count(*)>1) ON airport_ref=a AND le_ident IS l AND he_ident IS h AND length_ft IS x AND width_ft IS w AND surface IS s AND le_latitude_deg IS la AND le_longitude_deg IS lo WHERE r.id>m
```

### 7. `runways`: Runway length or width is zero or negative

bad_value, 10 rows. Re-run this to see them:

```sql
SELECT id FROM runways WHERE length_ft<=0 OR width_ft<=0
```

### 8. `runways`: Heading above 360 degrees

bad_value, 1 rows. Re-run this to see them:

```sql
SELECT id FROM runways WHERE le_heading_degT>360 OR he_heading_degT>360
```

### 9. `runways`: Headings of the two ends of one runway are not opposite (more than 20 degrees off 180)

mismatch, 323 rows. Re-run this to see them:

```sql
SELECT id FROM runways WHERE abs(abs(le_heading_degT-he_heading_degT)-180)>20
```

### 10. `runways`: Displaced threshold is longer than the runway itself

mismatch, 121 rows. Re-run this to see them:

```sql
SELECT id FROM runways WHERE length_ft>0 AND (le_displaced_threshold_ft>length_ft OR he_displaced_threshold_ft>length_ft)
```

### 11. `runways`: Runway end coordinates are far from the airport they belong to or from the other end (sign errors, typos, wrong column)

mismatch, 17 rows. Re-run this to see them:

```sql
SELECT r.id FROM runways r JOIN airports a ON a.id=r.airport_ref WHERE a.iso_country<>'ZZ' AND (abs(a.latitude_deg-le_latitude_deg)>0.3 OR abs(a.latitude_deg-he_latitude_deg)>0.3 OR (abs(a.latitude_deg)<75 AND (abs(a.longitude_deg-le_longitude_deg) BETWEEN 0.6 AND 359 OR abs(a.longitude_deg-he_longitude_deg) BETWEEN 0.6 AND 359)))
```

### 12. `runways`: Runway end elevation differs from the airport's elevation by more than 1000 ft (often feet/metre confusion)

mismatch, 13 rows. Re-run this to see them:

```sql
SELECT r.id FROM runways r JOIN airports a ON a.id=r.airport_ref WHERE abs(a.elevation_ft-le_elevation_ft)>1000 OR abs(a.elevation_ft-he_elevation_ft)>1000
```

### 13. `airport_frequencies`: Same airport, type, description and frequency stored twice

duplicate, 8 rows. Re-run this to see them:

```sql
SELECT f.id FROM airport_frequencies f JOIN (SELECT airport_ref a,type t,description d,frequency_mhz q,min(id) m FROM airport_frequencies GROUP BY 1,2,3,4 HAVING count(*)>1) ON f.airport_ref=a AND f.type IS t AND f.description IS d AND f.frequency_mhz=q WHERE f.id>m
```

### 14. `airport_frequencies`: Frequency is 0 MHz; the real value was often typed in the type column

bad_value, 8 rows. Re-run this to see them:

```sql
SELECT id FROM airport_frequencies WHERE frequency_mhz=0
```

### 15. `airport_frequencies`: Frequencies of 500 MHz and up are outside any airport voice band; they look like HF kHz values with a misplaced decimal point (548.4 for 5484 kHz)

bad_value, 288 rows. Re-run this to see them:

```sql
SELECT id FROM airport_frequencies WHERE frequency_mhz>=500
```

### 16. `navaids`: Impossible frequency: -1 placeholder, or 11495 kHz for a VOR-DME (a digit is missing, channel 073X)

bad_value, 5 rows. Re-run this to see them:

```sql
SELECT id FROM navaids WHERE frequency_khz<=0 OR (type LIKE 'VOR%' AND frequency_khz BETWEEN 1 AND 107999)
```

### 17. `navaids`: VOR-DME/VORTAC whose DME paired frequency differs from its own frequency

mismatch, 8 rows. Re-run this to see them:

```sql
SELECT id FROM navaids WHERE type IN ('VOR-DME','VORTAC') AND frequency_khz<>dme_frequency_khz
```

### 18. `navaids`: DME channel does not correspond to the DME frequency under the standard channel pairing

mismatch, 4 rows. Re-run this to see them:

```sql
SELECT id FROM (SELECT id,dme_frequency_khz f,cast(substr(dme_channel,1,length(dme_channel)-1) AS int) c,substr(dme_channel,-1) y FROM navaids WHERE dme_channel IS NOT NULL) WHERE f BETWEEN 108000 AND 117950 AND f<>(CASE WHEN c<=59 THEN 106300+c*100 ELSE 105300+c*100 END)+(CASE WHEN y='Y' THEN 50 ELSE 0 END)
```

### 19. `navaids`: Associated airport is hundreds of km away from the navaid, so the link is wrong

mismatch, 20 rows. Re-run this to see them:

```sql
SELECT n.id FROM navaids n JOIN airports a ON a.ident=n.associated_airport WHERE abs(a.latitude_deg-n.latitude_deg)>2 OR (abs(a.longitude_deg-n.longitude_deg) BETWEEN 4 AND 356 AND abs(a.latitude_deg)<75)
```

### 20. `navaids`: Country contradicts the position: Rize-Artvin (Turkey) is coded TN, and tropical Indian Ocean islands are coded AQ (Antarctica)

mismatch, 4 rows. Re-run this to see them:

```sql
SELECT id FROM navaids WHERE (iso_country='TN' AND latitude_deg>40) OR (iso_country='AQ' AND latitude_deg>-30)
```

### 21. `regions`: Vojnik (Slovenia) is stored under both SI-138 and SI-139 with the same name and link; SI-138 should be Vodice

duplicate, 1 rows. Re-run this to see them:

```sql
SELECT id FROM regions WHERE code='SI-138' AND name='Vojnik'
```

### 22. `regions`: Region code is not iso_country-local_code as in every other row (KS-U-A under XK, BF-01 with local code 1)

mismatch, 2 rows. Re-run this to see them:

```sql
SELECT id FROM regions WHERE code<>iso_country||'-'||local_code
```

## Tables

### `airport_frequencies` (30427 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `airport_ref` | INTEGER |  | `airports.id` |
| `airport_ident` | TEXT |  | `airports.ident` |
| `type` | TEXT |  |  |
| `description` | TEXT |  |  |
| `frequency_mhz` | REAL |  |  |

### `airports` (86601 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `ident` | TEXT |  |  |
| `type` | TEXT |  |  |
| `name` | TEXT |  |  |
| `latitude_deg` | REAL |  |  |
| `longitude_deg` | REAL |  |  |
| `elevation_ft` | INTEGER |  |  |
| `continent` | TEXT |  |  |
| `iso_country` | TEXT |  | `countries.code` |
| `iso_region` | TEXT |  | `regions.code` |
| `municipality` | TEXT |  |  |
| `scheduled_service` | TEXT |  |  |
| `icao_code` | TEXT |  |  |
| `iata_code` | TEXT |  |  |
| `gps_code` | TEXT |  |  |
| `local_code` | TEXT |  |  |
| `home_link` | TEXT |  |  |
| `wikipedia_link` | TEXT |  |  |
| `keywords` | TEXT |  |  |

### `countries` (249 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `code` | TEXT |  |  |
| `name` | TEXT |  |  |
| `continent` | TEXT |  |  |
| `wikipedia_link` | TEXT |  |  |
| `keywords` | TEXT |  |  |

### `navaids` (11008 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `filename` | TEXT |  |  |
| `ident` | TEXT |  |  |
| `name` | TEXT |  |  |
| `type` | TEXT |  |  |
| `frequency_khz` | INTEGER |  |  |
| `latitude_deg` | REAL |  |  |
| `longitude_deg` | REAL |  |  |
| `elevation_ft` | INTEGER |  |  |
| `iso_country` | TEXT |  | `countries.code` |
| `dme_frequency_khz` | INTEGER |  |  |
| `dme_channel` | TEXT |  |  |
| `dme_latitude_deg` | REAL |  |  |
| `dme_longitude_deg` | REAL |  |  |
| `dme_elevation_ft` | INTEGER |  |  |
| `slaved_variation_deg` | REAL |  |  |
| `magnetic_variation_deg` | REAL |  |  |
| `usageType` | TEXT |  |  |
| `power` | TEXT |  |  |
| `associated_airport` | TEXT |  | `airports.ident` |

### `regions` (3989 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `code` | TEXT |  |  |
| `local_code` | TEXT |  |  |
| `name` | TEXT |  |  |
| `continent` | TEXT |  |  |
| `iso_country` | TEXT |  | `countries.code` |
| `wikipedia_link` | TEXT |  |  |
| `keywords` | TEXT |  |  |

### `runways` (49959 rows)

| Column | Type | Key | Refers to |
|---|---|---|---|
| `id` | INTEGER | PK |  |
| `airport_ref` | INTEGER |  | `airports.id` |
| `airport_ident` | TEXT |  | `airports.ident` |
| `length_ft` | INTEGER |  |  |
| `width_ft` | INTEGER |  |  |
| `surface` | TEXT |  |  |
| `lighted` | INTEGER |  |  |
| `closed` | INTEGER |  |  |
| `le_ident` | TEXT |  |  |
| `le_latitude_deg` | REAL |  |  |
| `le_longitude_deg` | REAL |  |  |
| `le_elevation_ft` | INTEGER |  |  |
| `le_heading_degT` | REAL |  |  |
| `le_displaced_threshold_ft` | INTEGER |  |  |
| `he_ident` | TEXT |  |  |
| `he_latitude_deg` | REAL |  |  |
| `he_longitude_deg` | REAL |  |  |
| `he_elevation_ft` | INTEGER |  |  |
| `he_heading_degT` | REAL |  |  |
| `he_displaced_threshold_ft` | INTEGER |  |  |

