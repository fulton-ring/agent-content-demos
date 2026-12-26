# Drawing QA/QC Review Procedure

> **Sample document.** Written by Fulton Ring in the shape of a document at Hollis Creek Engineering, to show what an assistant would do with your real ones. It did not come from Hollis Creek Engineering; its names and numbers are made up.

**Hollis Creek Engineering | SOP QA-02 | Rev. 6, effective 2026-03-02**
**Owner:** Marcy Dunlevy, PE, QA/QC Manager

## 1. Scope
Applies to every drawing set and survey drawing leaving Boise or Twin Falls. No submittal goes out without a completed review, including "progress" sets and resubmittals.

## 2. Roles
| Role | Who | Responsibility |
|---|---|---|
| Project Manager (PM) | Licensed PE or PLS | Schedules review, client contact, signs release |
| Designer | EIT, engineer, CAD designer | Self-check, fixes comments |
| Discipline Reviewer | PE not producing the drawings | Technical review |
| Survey Reviewer | PLS not producing the drawings | Control, boundary, plats, basemap |
| Senior Reviewer | Senior PE or Principal | Constructability and risk at 90% and Final |
| Engineer of Record (EOR) | PE licensed in the project state | Stamps engineering deliverables |

## 3. Review levels
| Submittal | Reviewers | Focus | Review time (business days) |
|---|---|---|---|
| 30% | Discipline + Survey | Basis of design, alignment, control, right-of-way, major utility conflicts | 3 |
| 60% | Discipline + Survey (if base or ROW changed) | Grading, drainage, profiles, utilities, draft quantities | 4 |
| 90% | Discipline + Senior | Complete plans, specs, estimate, permits, constructability | 5 |
| Final | Senior + EOR | Backcheck of all comments, stamp readiness, bid items | 2 |

PM books reviewers **10 business days ahead**. Sets over 60 sheets get 2 extra days. Allow 2 business days after review for corrections and backcheck before the client due date.

## 4. Checklists
**All levels**
- [ ] Title block, project number, date, submittal level
- [ ] Horizontal and vertical datum noted
- [ ] Civil 3D references current; no broken xrefs or data shortcuts
- [ ] Designer self-check signed

**30%:** design criteria confirmed with client; survey control shown; utility locates requested; ROW and easements plotted.

**60%:** profiles match plan; pipe slopes and cover meet agency standard; drainage calcs attached; ADA ramp slopes dimensioned.

**90%:** quantities independently checked; spec sections match bid items; permit conditions on sheets; traffic control and phasing shown.

**Final:** every comment closed; no revision clouds left unintended; sheet index matches set; PDF flattened.

## 5. Comment log
Use the project's comment log (`QC\QC_Log_[project number].xlsx`). Markups go on the PDF set; each markup gets a log line.

| Field | Entry |
|---|---|
| Number | Sequential by submittal (60-014) |
| Sheet | Sheet number |
| Category | **A** safety/code/standard, **B** design or coordination, **C** drafting/clarity |
| Response | Agree, Disagree (give reason), Discuss |
| Status | Open, Revised, Closed |

Rules:
1. Designer responds to every comment.
2. Only the **reviewer** closes a comment, after backchecking the revised sheet.
3. Category A must be closed before any submittal. Open B items need PM approval and a note in the transmittal. C items may carry to the next level, not past Final.
4. Disputes go to the Senior Reviewer, then Marcy.
5. Client comments are logged in the same file with prefix CL.

## 6. Stamping
- 30%, 60% and 90% sets are **not stamped**. Mark "PRELIMINARY - NOT FOR CONSTRUCTION."
- The EOR applies the PE stamp, signature and date **only to the Final set**, after the QC log shows zero open items.
- EOR must have had responsible charge of the work and hold a current license in the project state (ID, OR, WA, UT or NV).
- Plats, records of survey and other boundary deliverables are sealed by a PLS (ID or OR only).
- Any change after stamping requires a revision number, backcheck and re-stamp.

## 7. Release
PM signs the QC cover sheet. File the sheet, log and marked set in the project `QC` folder the same day the submittal is sent.
