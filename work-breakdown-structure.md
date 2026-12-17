# Work breakdown structure

The fictional worked example from `work-breakdown-structure.csv` (Project Fernway — community clinic booking app), for teams that live in Markdown. Same columns, same rules — see the README.

| wbs_code | deliverable | type | owner | done_when | estimate_hours | hourly_rate | cost | percent_complete | status | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Project Fernway — community clinic booking app | Summary | Maya Chen |  |  |  |  |  |  | Fictional worked example |
| 1.1 | Booking experience | Summary | Priya Shah |  |  |  |  |  |  |  |
| 1.1.1 | Patient booking flow | Work package | Tom Alvarez | Patients book, reschedule, and cancel in under two minutes | 64 | 60 | 3840 | 100 | Done |  |
| 1.1.2 | Appointment reminder messages | Work package | Sara Lindqvist | Reminders sent 48 hours and 2 hours before each appointment | 32 | 55 | 1760 | 50 | In progress |  |
| 1.1.3 | Reception dashboard | Work package | Tom Alvarez | Reception sees today, waiting list, and no-shows on one screen | 48 | 60 | 2880 | 25 | In progress |  |
| 1.2 | Clinic operations | Summary | Jonas Weber |  |  |  |  |  |  |  |
| 1.2.1 | Appointment rules setup | Work package | Ana Costa | Clinic hours, slot lengths, and buffers match signed rules | 24 | 50 | 1200 | 100 | Done |  |
| 1.2.2 | Staff training pack | Work package | Sara Lindqvist | Reception leads sign off guides and practice exercises | 40 | 45 | 1800 | 0 | Not started |  |
| 1.2.3 | Go-live support rota | Work package | Peter Novak | Named cover for every clinic hour in the first two weeks | 16 | 45 | 720 | 0 | Deferred | Deferred until go-live date is fixed |
| 1.3 | Platform and assurance | Summary | David Kim |  |  |  |  |  |  |  |
| 1.3.1 | Data migration rehearsal | Work package | Ana Costa | Rehearsal load reconciles to source counts with zero losses | 56 | 65 | 3640 | 75 | In progress |  |
| 1.3.2 | Accessibility audit fixes | Work package | Priya Shah | Independent audit retest passes with no critical findings | 24 | 70 | 1680 | 0 | Not started |  |
| 1.3.3 | Security review evidence | Work package | David Kim | Reviewer accepts evidence pack for patient data handling | 32 | 75 | 2400 | 100 | Done |  |
| 1.3.4 | Backup and restore drill | Work package | Peter Novak | Restore from backup proven inside the agreed recovery time | 12 | 65 | 780 | 0 | Not started |  |

Effort and cost live only on leaf work packages. Summary rows leave `estimate_hours`, `hourly_rate`, `cost`, `percent_complete`, and `status` blank — those five are computed from the leaves, so the WBS adds up instead of double-counting.
