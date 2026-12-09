# Fever Knowledge Base — Source Audit Report

**Project:** MedAgents — Adult Acute Undifferentiated Fever CDSS  
**Registry File:** [source_registry.csv](../kb/sources/source_registry.csv)  
**Audit Date:** 2026-12-03  
**Total Authoritative Sources Catalogued:** **23** (`0` clinically approved; all `SOURCE_VERIFIED` pending Clinical Lead sign-off)

---

## 1. Source Distribution by Authority & Study Design

| Category | Count | Source IDs | Applicability & Licence Notes |
|---|---:|---|---|
| **WHO International Guidelines** | 2 | `SRC-WHO-DEN-2009`, `SRC-WHO-MAL-2023` | Open WHO clinical guidelines; defines severe dengue warning signs & severe malaria criteria. |
| **Indian National Guidelines (ICMR / DHR / NCDC)** | 2 | `SRC-ICMR-RICK-2015`, `SRC-NCDC-LEPTO-2015` | Indian public health guidelines for scrub typhus and leptospirosis; directly applicable to Indian OPD/ED settings. |
| **International Society Guidelines (SSC / ATS-IDSA)** | 2 | `SRC-SSC-2021`, `SRC-IDSA-CAP-2019` | Copyrighted society guidelines; metadata & rule summaries cited only (full text not redistributed). |
| **Cochrane Systematic Reviews** | 4 | `SRC-AGARWAL-2020`, `SRC-ABBA-2011`, `SRC-WIJEDORU-2017`, `SRC-ZIFODYA-2021`, `SRC-HORNE-2026` *(5 total)* | High-rigour DTA meta-analyses (malaria RDTs, typhoid RDTs, TB Xpert Ultra & smear). |
| **Peer-Reviewed Meta-Analyses & JAMA Rational Clinical Exam** | 10 | `SRC-ZHANG-2015`, `SRC-LI-2017`, `SRC-CAJ-2026`, `SRC-SIGNORINI-2013`, `SRC-BENT-2002`, `SRC-METLAY-1997`, `SRC-EBELL-2019`, `SRC-FERNANDO-2018`, `SRC-ATTIA-1999` *(9 total)* | Published diagnostic/prognostic sensitivity, specificity, and LR reviews. Note geographic caveats (Western primary care for Bent 2002, Metlay 1997, Ebell 2019, Attia 1999). |
| **Indian Adult AFI/AUFI Primary Studies** | 3 | `SRC-CHRISPAL-2010`, `SRC-SUBRAMANYAM-2020`, `SRC-SASCH-2026` *(Vietnam cohort)* | Indian adult AFI etiology & clinical associations (`Chrispal 2010`), early ED viral-fever course (`Subramanyam 2020`), time-windowed dengue kinetics (`Saschenbrecker 2026`). |

*(Total = 2 + 2 + 2 + 5 + 9 + 3 = 23 verified sources.)*

---

## 2. Verification Rules Enforced

1. **Zero AI-Invented Numbers:** Every sensitivity, specificity, and LR in `kb/evidence/likelihood_ratios.yaml` comes directly from retrieved PubMed/Cochrane/JAMA abstracts.
2. **Associations Separated from LRs:** Indian cohort associations (e.g., `Chrispal 2010` thrombocytopenia/transaminitis) are recorded under `supporting_and_opposing_evidence` with `supports_association`, never fabricated into LRs.
3. **Synthetic Datasets Excluded:** DDXPlus (`data sets/ddxplus/`), Synthea (`data sets/synthea/`), and MedAgents synthetic data (`data sets/cleaned_adult_only/`) were **strictly excluded** from clinical evidence.
4. **Indian vs. International Distinction:** Western primary-care LRs (`Bent 2002` UTI, `Ebell 2019` CAP, `Attia 1999` Meningitis) are explicitly flagged in `lr_study_details.csv` and `clinical_review_queue.csv` for Indian population applicability review.
5. **Source Verification $\ne$ Clinical Approval:** All 23 sources carry `SOURCE_VERIFIED`; **0** entries are marked `CLINICALLY_APPROVED`.
