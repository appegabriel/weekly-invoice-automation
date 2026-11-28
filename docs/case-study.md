# Case study: automating a weekly contractor invoice

**Author:** Gabriel Brito Appe ([github.com/appegabriel](https://github.com/appegabriel))
**Period:** November 2026 onwards · **Status:** in production
**Role:** sole analyst, designer and developer: requirements, business rules,
architecture, implementation, testing, deployment and operation.

## 1. Context
I work as a contractor providing office administration and operations support to a
small business in Sydney. I invoice the client every week. The client's owner and their
accountant set the rules the invoice must follow. Client details are kept private on
purpose; this document describes the process, not the client.

## 2. Problem (as-is process)
1. Find the last invoice and work out the next number.
2. Work out the service period (the Friday-to-Thursday pay cycle).
3. Calculate the weekly fee and the superannuation by hand.
4. Edit a document template, export it to PDF and check it.
5. Write the e-mail, attach the PDF and send it.

Pain points: about 20 minutes every week (around 17 hours a year), a manual and
repetitive task, and a real risk of a wrong number, date or amount on a document that
the client's accountant reconciles.

## 3. Requirements gathered
| # | Requirement | Source |
|---|---|---|
| R1 | Weekly fee = annual fee / 52; the invoice never shows hours | Agreement with the client |
| R2 | Superannuation (12 %) always on its own line | Client's accountant |
| R3 | No GST line; title "INVOICE", not "Tax Invoice" | Not registered for GST |
| R4 | Dated and due on the Friday; covers the Friday-to-Thursday cycle before it | Pay cycle |
| R5 | Same layout as the invoice the client already approved | Client |
| R6 | Sent automatically every Friday at 07:00 Sydney, with me in copy | Me |
| R7 | No personal or client data in a public repository or in public logs | Privacy, legal risk |
| R8 | Must not depend on my computer being on | Me |
| R9 | Safe rollout: test with myself before the client receives anything | Me |

## 4. To-be process
```
Friday ~02:00 Sydney   GitHub Actions starts a temporary Linux machine
                       └─ waits until 07:00 (GitHub often starts scheduled runs late)
07:00                  reads the encrypted configuration (secret)
                       ├─ calculates number, period and amounts (Decimal, to the cent)
                       ├─ renders the PDF in the approved layout
                       └─ e-mails it to the client, with me in copy
afterwards             the machine is destroyed; nothing is stored
every Tuesday          keepalive check: GitHub disables schedules after 60 days without
                       commits, so from day 45 it commits and opens an issue to notify me
```
Manual step left: none. Time per week: zero, plus a glance at the copy in my inbox.

## 5. Design decisions and trade-offs
| Decision | Alternative considered | Why |
|---|---|---|
| GitHub Actions (serverless, scheduled) | n8n, a VPS, a script on my PC | Free, no server to maintain, runs with my PC off |
| Invoice number derived from the date (`YYYYMM` + Friday index) | A database or counter file | Stateless: nothing to store, nothing to corrupt |
| All data in one encrypted secret | Data in the repository | Public portfolio repo; avoids exposing client or personal data |
| Error messages hidden in CI | Full tracebacks | Error messages can quote config values; public logs |
| Start early and wait until 07:00 | Trust the cron time | Observed delays of 5–7 hours on GitHub's scheduler |
| `test` / `live` send modes | Go live immediately | First sends go only to me |
| Decimal with ROUND_HALF_UP | Floating point | Money must be exact to the cent |

## 6. Quality and risk controls
- Automated tests (pytest) for the business rules, the PDF build, the log-safety
  behaviour and the timed-send logic; they run on every push.
- A golden test checks number, period and amounts for a known week, with fake figures.
- A guard refuses to send before the scheduled time.
- Before publishing, the whole git history was audited and rebuilt so that no personal
  figures, bank details or client names were ever part of the public history.
- Commits use a private GitHub address, never a personal e-mail.

## 7. Rollout timeline
| Date (2026) | Milestone |
|---|---|
| 11–12 Nov | Rules gathered, generator built, layout matched to the approved invoice |
| 12 Nov | Repository published after a privacy audit; keepalive tested end to end |
| 13–27 Nov | Scheduled runs observed; found GitHub starting them 5–7 hours late |
| 29 Nov | Timed-send fix deployed; full test send to myself through the real pipeline |
| 30 Nov | First live invoice to the client, scheduled for 07:00 |
| 4 Dec onwards | Weekly live sends every Friday at 07:00 |

## 8. Skills demonstrated
- **Business analysis:** eliciting rules from stakeholders (client and accountant),
  documenting the as-is and to-be process, identifying risks.
- **Systems analysis and design:** turning requirements into a small, stateless system,
  and choosing the platform and trade-offs.
- **Implementation:** Python 3.12, reportlab (PDF), PyYAML, SMTP e-mail.
- **Quality:** automated tests, a safe rollout and monitoring.
- **DevOps:** GitHub Actions (scheduling, secrets, variables, chained jobs), git.
- **Information security and privacy:** secret management, log hygiene, history audit.

## 9. Evidence
Everything is verifiable in this repository: the commit history (dates and author),
the Actions run history (each scheduled and manual run), the tests and this document.
