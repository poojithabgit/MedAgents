# Synthea FHIR R4 Generation and Validation Report

**Project:** MedAgents — Adult Acute Undifferentiated Fever CDSS  
**Output Directory:** `data sets/synthea/fhir/`  
**Validation Date:** 2026-12-02  
**Local Validation Status:** **PASS (Ready for HAPI FHIR Import)**  
**HAPI FHIR Import Status:** **Pending (Docker daemon not running; HAPI FHIR not started per task restrictions)**

---

## 1. Synthea Source, Version & Generation Settings

| Parameter | Verified Value |
|---|---|
| **Official Source** | `https://github.com/synthetichealth/synthea` (`master-branch-latest`, published `2026-11-25T14:39:49Z`) |
| **JAR File & Size** | `synthea-with-dependencies.jar` (`197,026,845` bytes) |
| **JAR SHA-256** | `1F3DB1EBA5FC4BB0808E1EAB7A863801DDF77887AB71705F142EA9092390C15F` |
| **Java Runtime** | OpenJDK `21.0.4` LTS (64-bit) |
| **FHIR Version & Format** | FHIR R4 JSON Bundles |
| **Generation Flags** | `-p 25 -a 18-85 --exporter.fhir.export=true --exporter.hospital.fhir.export=true --exporter.practitioner.fhir.export=true` |
| **Seed / Reference Time** | `1796234466778` (`2026-12-02`) |
| **Population Output** | **29** total patients (**25** living + **4** deceased; Synthea `-p 25` targets 25 living adults and emits deceased trajectories separately) |

---

## 2. Cohort Age Verification ($\text{Age} \ge 18$)

All **29** generated `Patient` resources are confirmed adults ($	ext{age} \ge 18$): **0 pediatric records**. Living patients are aged **22–83** as of `2026-12-02`; the 4 deceased patients died at ages **49, 55, 57, and 66**.

| # | Patient ID | Gender | Birth Date | Deceased DateTime | Age (2026-12-02) | Age at Death | Adult ($\ge 18$)? |
|---:|---|---|---|---|---:|---:|:---:|
| 1 | `72091c41-0073-68d4-aa12-6c46d6bb7adb` | male | 1960-06-15 | 2026-09-30T21:02:33+05:30 | 66 | 66 | **Yes** |
| 2 | `9dcaff18-78c9-1ac7-3c2e-2129f9a7a9a2` | female | 1948-06-09 | 2004-01-25T08:20:02+05:30 | 78 | 55 | **Yes** |
| 3 | `60529080-b089-f469-7e37-f74f88889abe` | female | 1948-06-09 | — | 78 | — | **Yes** |
| 4 | `4f31f7bf-5502-6643-99ba-2556337434be` | male | 1960-06-15 | — | 66 | — | **Yes** |
| 5 | `150e30ee-c648-345b-a09e-0f1106c6f80a` | male | 1973-01-05 | 2022-12-20T10:50:31+05:30 | 53 | 49 | **Yes** |
| 6 | `d088f3b3-ce59-97e7-d346-98316adb2f0d` | male | 1974-02-09 | — | 52 | — | **Yes** |
| 7 | `95f283e3-7882-aff7-8ac7-012ce740ca7c` | male | 1973-01-05 | — | 53 | — | **Yes** |
| 8 | `e1fcd29f-c77c-bcfd-2bda-bf6ac4370799` | male | 1960-03-17 | — | 66 | — | **Yes** |
| 9 | `a18bcb2b-d67e-20e6-c656-1424aad445b3` | male | 1992-02-09 | — | 34 | — | **Yes** |
| 10 | `c4fd28ce-1fc9-765e-854d-6d998294ba64` | female | 1954-06-24 | — | 72 | — | **Yes** |
| 11 | `adb30dbc-478f-d364-f8b9-7b5eb5c012ef` | female | 1996-01-27 | — | 30 | — | **Yes** |
| 12 | `082a87ea-71b7-e261-c6c8-efea80459038` | female | 1992-07-19 | — | 34 | — | **Yes** |
| 13 | `e8d92301-f3c2-15bf-1300-a30d2ae59bea` | male | 1992-04-15 | — | 34 | — | **Yes** |
| 14 | `0b300c88-4a77-861f-b510-4910ab3542ec` | male | 1993-12-02 | — | 32 | — | **Yes** |
| 15 | `f3c2295d-7142-5c28-a75b-329eb38af8c4` | female | 1982-11-30 | — | 44 | — | **Yes** |
| 16 | `dda591af-02d9-9049-b235-71f1e8e8d7fb` | male | 1964-01-13 | — | 62 | — | **Yes** |
| 17 | `c72ed2c0-df2a-bf89-c797-ed340ff393c3` | female | 1948-05-26 | — | 78 | — | **Yes** |
| 18 | `42ab06c3-d032-5187-40d5-1d53f258c322` | male | 1953-03-22 | — | 73 | — | **Yes** |
| 19 | `d7dff83b-a45e-d21d-cafc-e72bd329c919` | female | 1943-05-11 | — | 83 | — | **Yes** |
| 20 | `5283fac8-0f62-26c8-18b7-ebeea362ded3` | male | 1953-07-26 | — | 73 | — | **Yes** |
| 21 | `a8c829a5-6733-7ac6-3b7d-274521fc7a62` | male | 1981-09-04 | — | 45 | — | **Yes** |
| 22 | `be2a5257-e67d-ea12-0d8a-210c835cbb95` | female | 1981-08-12 | — | 45 | — | **Yes** |
| 23 | `b3dcf56e-bef0-2ed3-d80a-7c534071cc0f` | male | 1956-07-29 | — | 70 | — | **Yes** |
| 24 | `2a4aa51b-d282-2978-1b36-33ff0cffd7f1` | female | 1969-01-14 | — | 57 | — | **Yes** |
| 25 | `bab68a7f-e419-fb1c-8f9a-dd5224072371` | male | 1973-05-24 | — | 53 | — | **Yes** |
| 26 | `fae905dc-d761-f87b-77e0-5fe1bbf86b27` | female | 1943-05-11 | 2000-10-24T13:27:01+05:30 | 83 | 57 | **Yes** |
| 27 | `b4af4aff-bb9d-184e-8c3f-ac820a04d2d8` | male | 1991-11-12 | — | 35 | — | **Yes** |
| 28 | `528b4ab9-b396-4af9-e384-6687a29a4af6` | female | 1984-06-27 | — | 42 | — | **Yes** |
| 29 | `6fc91ab2-cb0b-ba4d-3f57-e3045de9dd05` | male | 2004-06-15 | — | 22 | — | **Yes** |

---

## 3. FHIR R4 Resource Counts (Across All 31 Bundles)

### Requested Target Resource Types
| Resource Type | Total Count |
|---|---:|
| `Patient` | **29** |
| `Encounter` | **1,845** |
| `Observation` | **17,390** |
| `Condition` | **1,123** |
| `MedicationRequest` | **1,508** |
| `Procedure` | **4,875** |
| `Organization` | **97** |
| `Practitioner` | **97** |

### Complete Resource Breakdown (All 24 Resource Types)
| Resource Type | Count | Resource Type | Count |
|---|---:|---|---:|
| `Observation` | 17,390 | `Procedure` | 4,875 |
| `DiagnosticReport` | 4,011 | `Claim` | 3,353 |
| `ExplanationOfBenefit` | 3,353 | `Encounter` | 1,845 |
| `DocumentReference` | 1,845 | `MedicationRequest` | 1,508 |
| `Condition` | 1,123 | `SupplyDelivery` | 754 |
| `Medication` | 632 | `MedicationAdministration` | 632 |
| `Immunization` | 355 | `Device` | 171 |
| `ImagingStudy` | 149 | `CareTeam` | 102 |
| `CarePlan` | 102 | `Location` | 98 |
| `Organization` | 97 | `Practitioner` | 97 |
| `PractitionerRole` | 97 | `Patient` | 29 |
| `Provenance` | 29 | `AllergyIntolerance` | 28 |

---

## 4. Bundle Structure, ID Uniqueness, Reference & Timestamp Validation

| Validation Check | Result | Details |
|---|---|---|
| **Total JSON Bundles** | **31** | `29` patient `transaction` bundles + `2` infrastructure `batch` bundles (`hospitalInformation`, `practitionerInformation`). |
| **FHIR R4 Mandatory Fields & Bundle Requests** | **PASS (0 errors)** | Every entry has `resourceType`, `id`, `request.method`, `request.url`, and required R4 fields (`Patient.gender/birthDate`, `Encounter.status/class/subject`, `Observation.status/code/subject/effectiveDateTime`, `Condition.code/subject`, `MedicationRequest.status/intent/subject`, `Procedure.status/code/subject`). |
| **Duplicate Resource IDs** | **PASS (0 duplicates)** | 0 duplicate `(resourceType, id)` pairs across all 31 bundles. |
| **Intra-Bundle Reference Integrity** | **PASS (0 broken refs)** | 0 broken `Encounter -> Patient`, `Observation -> Patient/Encounter`, `Condition -> Patient/Encounter`, `MedicationRequest -> Patient`, or `Procedure -> Patient` references. |
| **Cross-Bundle Provider References** | **Conditional refs verified** | `Encounter.serviceProvider` uses `Organization?identifier=...` and `Encounter.participant.individual` uses `Practitioner?identifier=...` (requires importing `hospitalInformation` and `practitionerInformation` bundles **before** patient bundles). |
| **Date & Age Consistency** | **0 errors, 4 warnings** | 0 resources precede `birthDate`; 0 `Encounter.period.start > period.end`. **4 warnings:** each of the 4 deceased patients has 1 `Death Certification` (`SNOMED 308646001`) encounter timestamped 3–14 days after `deceasedDateTime`, which is normal Synthea administrative behavior. |

### Recorded Warnings (4)
- `Aaron697_Lang846_72091c41-0073-68d4-aa12-6c46d6bb7adb.json: Encounter/72091c41-0073-68d4-9c6a-76e4c95d8522 start (2026-10-07 21:02:33) after deceasedDateTime (2026-09-30 21:02:33)` (Verified: `SNOMED 308646001 — Death Certification` administrative encounter)
- `Cameron381_Gleichner915_9dcaff18-78c9-1ac7-3c2e-2129f9a7a9a2.json: Encounter/9dcaff18-78c9-1ac7-ded0-24db89e60104 start (2004-01-28 07:51:39) after deceasedDateTime (2004-01-25 08:20:02)` (Verified: `SNOMED 308646001 — Death Certification` administrative encounter)
- `Darryl392_Volkman526_150e30ee-c648-345b-a09e-0f1106c6f80a.json: Encounter/150e30ee-c648-345b-fedb-5a4d02743125 start (2022-12-30 23:38:47) after deceasedDateTime (2022-12-20 10:50:31)` (Verified: `SNOMED 308646001 — Death Certification` administrative encounter)
- `Telma919_Mika226_Wuckert783_fae905dc-d761-f87b-77e0-5fe1bbf86b27.json: Encounter/fae905dc-d761-f87b-adbf-a49d322d0348 start (2000-11-07 10:15:10) after deceasedDateTime (2000-10-24 13:27:01)` (Verified: `SNOMED 308646001 — Death Certification` administrative encounter)

---

## 5. Generated Files & SHA-256 Checksums (31 Files)

| # | File Name | Bundle Type | Entries | Size (Bytes) | SHA-256 |
|---:|---|---|---:|---:|---|
| 1 | `Aaron697_Lang846_72091c41-0073-68d4-aa12-6c46d6bb7adb.json` | `transaction` | 1,097 | 3,503,953 | `6252E2EB59AD812956A0EEAA620E3A63FFC852F7957FECCE6D6E9BAA8D8A9BA4` |
| 2 | `Cameron381_Gleichner915_9dcaff18-78c9-1ac7-3c2e-2129f9a7a9a2.json` | `transaction` | 832 | 2,777,853 | `65995F4C0BAE656A6497A3B0C59985192348C90556F7DC73140B393A1B7691A9` |
| 3 | `Carlita746_Ray930_King743_60529080-b089-f469-7e37-f74f88889abe.json` | `transaction` | 15,762 | 44,647,762 | `3D6D2AE134B725510805CCF0F0BA38B15E48A5E4590D466639FB8899E8A6CB0F` |
| 4 | `Danny396_Bechtelar572_4f31f7bf-5502-6643-99ba-2556337434be.json` | `transaction` | 592 | 2,177,207 | `1D453393F56327552820DF86559CE20CF7D4ABBD62976CBD423E334D910B5FF2` |
| 5 | `Darryl392_Volkman526_150e30ee-c648-345b-a09e-0f1106c6f80a.json` | `transaction` | 2,346 | 6,522,398 | `3666AA79A4E86798BE6021286736F09D50B06CA61AE48C89B0AE5362B23BF09E` |
| 6 | `Elmo857_Schroeder447_d088f3b3-ce59-97e7-d346-98316adb2f0d.json` | `transaction` | 508 | 1,830,650 | `7AB6A073828B333F7C8AC2476954B38424B38C888F3B7B31002BAD251D6C07F0` |
| 7 | `Elwood28_McClure239_95f283e3-7882-aff7-8ac7-012ce740ca7c.json` | `transaction` | 890 | 3,046,840 | `C5308E1C5C4DB0C4CA9590412AE6246EAE03C6ED4E06F1769FFD4FD4D1A6992F` |
| 8 | `Eric487_Howe413_e1fcd29f-c77c-bcfd-2bda-bf6ac4370799.json` | `transaction` | 860 | 3,131,113 | `17732771A9BD18A096CB884A9989672548D6AB8B81D98F66ADEEE3E451012577` |
| 9 | `Greg949_Cruickshank494_a18bcb2b-d67e-20e6-c656-1424aad445b3.json` | `transaction` | 595 | 2,140,576 | `E82A9CB3C3A1C4C6C8A4A5569A9DC214605ED221A76D529FF225E9C89784D871` |
| 10 | `Hang682_Nedra260_Aufderhar910_c4fd28ce-1fc9-765e-854d-6d998294ba64.json` | `transaction` | 724 | 2,477,723 | `C1867914F6D06030ADDDECDB623047E9E6F5EEE52E110A708E9FE80B21FA7E2B` |
| 11 | `Jenifer459_Volkman526_adb30dbc-478f-d364-f8b9-7b5eb5c012ef.json` | `transaction` | 451 | 1,769,395 | `4891EC0AC11B4C8ED4AEFA99ACFB20D1B16F4A30FE00A336C1C2D12A622763AA` |
| 12 | `Jona712_Yuonne878_Barton704_082a87ea-71b7-e261-c6c8-efea80459038.json` | `transaction` | 399 | 1,375,187 | `B87CAFE9E4E6573B477AC473DE02DBDEBA1712AFB38C74171C8EC0EE88F981D4` |
| 13 | `Joseph689_Kohler843_e8d92301-f3c2-15bf-1300-a30d2ae59bea.json` | `transaction` | 173 | 608,521 | `2E9860BC9AF99403402D430F4AD9FF81447418143B06F4326CA463C9E70F7F48` |
| 14 | `José3_Piña753_0b300c88-4a77-861f-b510-4910ab3542ec.json` | `transaction` | 267 | 984,178 | `13659380347F99E7A808A72B82F8C2CEA272A4F2C3C2DC97E08DC6C443FB475A` |
| 15 | `Kandace783_Cinthia596_Watsica258_f3c2295d-7142-5c28-a75b-329eb38af8c4.json` | `transaction` | 670 | 2,607,160 | `F29FBAEB10DA082F1F9E47258FAE5F2D01E9B424DA8157683F725131FD6DD155` |
| 16 | `Lavern240_Rippin620_dda591af-02d9-9049-b235-71f1e8e8d7fb.json` | `transaction` | 1,960 | 5,737,030 | `AED4DD76D28747DDB69F8B87022534A332A491A912D732B04A64CA18C33FFF81` |
| 17 | `Lavinia262_Dorothy355_Kulas532_c72ed2c0-df2a-bf89-c797-ed340ff393c3.json` | `transaction` | 1,104 | 3,502,292 | `A98C324A5D6D674BFEBC6ABF842B00D67B89443F633A3D9A043DCB298509AA8F` |
| 18 | `Lindsey52_Towne435_42ab06c3-d032-5187-40d5-1d53f258c322.json` | `transaction` | 1,379 | 4,394,962 | `4415027F7F12DA3EF15D67F584180E053FDB8A24855B477862EC4A004080A8C7` |
| 19 | `Micah422_Lesch175_d7dff83b-a45e-d21d-cafc-e72bd329c919.json` | `transaction` | 2,150 | 6,497,730 | `56D75565BD9737B2D7D358785A04EA2D433634C5837BFE7582F3D20E8E901279` |
| 20 | `Rene434_Botsford977_5283fac8-0f62-26c8-18b7-ebeea362ded3.json` | `transaction` | 1,250 | 3,972,257 | `74E63D58970B341D25B487F6B85EA6093E0BF3F08664C726DBECE3E46DF9CBD5` |
| 21 | `Ronny764_Huels583_a8c829a5-6733-7ac6-3b7d-274521fc7a62.json` | `transaction` | 472 | 1,481,545 | `366D32040BB278794AB3A6B3AC1AE2AEA7881C1CF204430A91AFD8FC917EF01C` |
| 22 | `Sara501_Reina25_Soria950_be2a5257-e67d-ea12-0d8a-210c835cbb95.json` | `transaction` | 1,411 | 5,103,524 | `3868347A85D80A61B84E3E09AC6B119E06457B91DF92266D90B97FD739DB3E33` |
| 23 | `Scot349_Russel238_b3dcf56e-bef0-2ed3-d80a-7c534071cc0f.json` | `transaction` | 972 | 3,156,295 | `32C2B16398C2DEC9BA17CDA6FB6AEC286410EEF437F995C6322E7B65252A692D` |
| 24 | `Sena221_Leeanne840_Murphy561_2a4aa51b-d282-2978-1b36-33ff0cffd7f1.json` | `transaction` | 1,390 | 4,725,602 | `19180A8317D7971CEEBB995FA2F3053B69A960AA05DC02EAA6DCA8A91EEC9FB3` |
| 25 | `Son314_Brekke496_bab68a7f-e419-fb1c-8f9a-dd5224072371.json` | `transaction` | 1,008 | 3,354,536 | `72EFCEAC90B65164E9ADD2210DA2553BA357CDE92BD524F01CD1970D5485917B` |
| 26 | `Telma919_Mika226_Wuckert783_fae905dc-d761-f87b-77e0-5fe1bbf86b27.json` | `transaction` | 1,371 | 4,472,490 | `C5656B0FCE2BF05774AD6A10085FAB6980679D6D31CBE4F1D494D82B09004E45` |
| 27 | `Tobias236_Lynch190_b4af4aff-bb9d-184e-8c3f-ac820a04d2d8.json` | `transaction` | 486 | 1,837,641 | `0D197FE166EC3FC2627514CEC5B40E1571A14C281F7AED5DE2B2CEA964DAC615` |
| 28 | `Waltraud488_Ayana300_Kautzer186_528b4ab9-b396-4af9-e384-6687a29a4af6.json` | `transaction` | 738 | 2,785,595 | `066E6661C5756A21443065A8DB59FC6DAE40AF43C9147219E2272AC92E8D5CC0` |
| 29 | `Whitney250_Tremblay80_6fc91ab2-cb0b-ba4d-3f57-e3045de9dd05.json` | `transaction` | 429 | 1,536,969 | `46E42971368D083541195953B3F99ED8AFC8D33F277BFBA425CA5D3CC1680D27` |
| 30 | `hospitalInformation1796234466778.json` | `batch` | 195 | 305,973 | `3D98624DBD0711A3A74D7BA037A719172F58A6EBEB8ED171B8CE7DC6654D3514` |
| 31 | `practitionerInformation1796234466778.json` | `batch` | 194 | 320,057 | `2746690E2CF267D5AA6E12DBCF8A912FAE4586D59E482492E54E7FE8E4B58361` |

---

## 6. Final Readiness Assessment & Next Step

- **HAPI FHIR Import Readiness:** **READY.** All 31 FHIR R4 bundles pass structural, ID-uniqueness, reference, and timestamp checks with **0 errors**.
- **Recommended Import Order (once approved & HAPI FHIR is running):**
  1. `POST http://localhost:8080/fhir` with `hospitalInformation1796234466778.json` (`batch`)
  2. `POST http://localhost:8080/fhir` with `practitionerInformation1796234466778.json` (`batch`)
  3. `POST http://localhost:8080/fhir` with each of the `29` patient `transaction` bundles.
- **Limitation:** Synthea simulates US/Massachusetts demographics and epidemiology, not Indian acute fever prevalence; use strictly for FHIR pipeline and ingestion engineering tests.
