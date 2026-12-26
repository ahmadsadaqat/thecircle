# Care Module · The Circle

NEXO 4 ERP | Frappe / ERPNext / HRMS v16 | Development demo

Care Module manages therapy appointments for DHA and SMCHS. It adds a Care Module workspace, Employee custom fields, nine DocTypes including three child tables, five Desk Pages, seven Number Cards and five Script Reports. All application code, permissions, hooks and fixtures are in this repository. The installer registers the app with Bench and writes metadata and demo records to the selected database. It does not patch core sources.

## Install on a fresh development site

Use a dedicated v16 bench with Python 3.14, MariaDB, Redis, Node and Yarn. The versions exercised here were Frappe 16.65.0, ERPNext 16.62.0 and HRMS 16.60.1. Do not switch an existing shared bench from develop or install this demo on a live site. The packaged installer rejects non-v16 checkouts and non-local site names.

1. Extract the archive outside the development bench, keeping the directory name `care_module`. Start the development bench services with `bench start` in another terminal.
2. In the development bench directory, confirm `bench version` lists all three v16 apps. If you need a site, create one with the following commands. Skip these commands if the empty site already has ERPNext and HRMS.

```bash
bench new-site care.localhost
bench --site care.localhost install-app erpnext
bench --site care.localhost install-app hrms
```

3. Complete the standard Desk setup wizard on that demo site with Pakistan, PKR and the company The Circle Demo. Use a new site without employee or patient records. From the development bench root run the installer, adjusting the extraction path.

```bash
bash "$HOME/Downloads/care_module/install_demo.sh" care.localhost
```

The script makes a local Git repository from an extracted copy if needed, uses Bench to register it, installs the app, builds assets, migrates the demo site, enables the fixture guard and runs the seed and verification commands. It stops on errors and refuses to overwrite another checkout. Run only once. The fixture generator refuses a populated Employee or Care database. No sample user passwords are created.

### Manual setup, updates and migration

If the repository is already registered in the development bench, the equivalent steps after registration are below. For updates, first back up the demo site, update only the custom app checkout, then run the build, migrate and clear-cache commands. Skip installation and data generation on an existing demo.

```bash
bench --site care.localhost install-app care_module
bench build --app care_module
bench --site care.localhost migrate
bench --site care.localhost clear-cache
bench --site care.localhost set-config -p care_demo 1
bench --site care.localhost execute care_module.demo.seed
```

The install and migration hooks provision Employee fields and select-only permission for Employee and Branch links. They add unique indexes for each child and missed session, and for each child and completed note. No extra Employee master is created. Use normal HR permissions to maintain Employees and leave. Assign the Therapist role to a test user and link that User on the therapist's active Employee record. Avoid combining clinical and unrelated roles on test accounts.

## Demo walkthrough

In ERPNext, open **The Circle** in the workspace bar or the Desktop Icons grid. It opens **Care Module** at `/desk/care-module`. The first row links to Files, Therapy Schedule, Weekly Calendar and Daily Performance. Files opens the standard Frappe file list with your existing permissions. The Reports section lists all five reports. The seed creates five fictional children, four therapists, four therapies, three rooms and 57 sessions. It covers the seven days ending on the seed date and the next seven days. Use the date returned by the seed as the starting date for the historical week. All dates and times use the site timezone.

- **Child Profile** stores guardian information and care assignments. Open the roster or history from its buttons. Progress history shows the latest ten permitted notes. The full list is linked.
- **Employee** holds specialization, service branch, days, working times, one optional break and a daily cap. The demo uses all seven days. The Employee buttons link to assignments, roster, schedule and performance.
- **Therapy Schedule** records a dated appointment. Select a branch, child, therapy, qualified therapist and permitted room. Duration comes from the therapy type. For a group, choose one primary child and add other children once each. Choose Repeat Schedule on an open regular session and select weekdays. The date range is inclusive. Exact repeats skip existing dates. A conflicting booking aborts the request.
- Use **Substitute** with a reason or **Reschedule** to close the former slot and create a linked one. An approved Leave Application blocks new bookings. The coordinator must reassign any affected open sessions. The delivering therapist can choose Complete or Child Absent. Use Cancelled for a cancellation. Closed bookings preserve history.
- **Makeup Session** starts at Request makeup on a child-absent regular appointment. Approve, reject or expire the request, then schedule the approved replacement. Completing the replacement closes the request. Cancelling a replacement releases its approval for rebooking. A missed replacement expires the entitlement. Completed substitutions do not qualify.
- **Session Progress Note** is available from a completed appointment. Each participating child can have one linked note for that appointment. Care Managers supervise all notes. Therapists see only notes for their own sessions. Coordinators manage operations and approvals. Care Accounts has fee access through Therapy Type and no clinical record access.

## Rosters and reports

| View | How to use it |
| --- | --- |
| Master Weekly Calendar | Switch day or week, move forward or back and filter by branch, therapy or status. Click a colored session for its record. |
| Child Roster | Select one child or leave the filter blank. Click a name for the profile. Use Print / Save PDF for a weekly timetable. |
| Therapist Roster | Review shifts, breaks, leave, workload and substitutes. Click a free start to open a booking. |
| Room Roster | Filter by room, therapy or branch. Click a free start or an occupied appointment. |
| Makeup Roster | Review requests by child and therapist, filter by status and open an approved request to schedule it. This view includes unscheduled requests. |

The four calendar grids read Therapy Schedule. Makeup Roster joins the entitlement with the original and replacement schedules. No separate roster copies exist. Refresh manually if realtime is unavailable. Slot suggestions use 30-minute start increments and the selected duration, defaulting to 45 minutes. The server checks actual intervals, assignments, limits, room capacity and HR availability on save.

**Therapist Daily Performance** supports daily or monthly grouping, date range, therapist, branch and therapy filters. Select one therapist for an individual tracker. Blank therapist aggregates eligible workloads. Leave is a count of therapist-days. The demo counts each booked group once and each attending child separately in Child Attendance History. A completed makeup takes precedence over substitute classification, then regular completion. Cancelled and rescheduled rows are excluded. Absences remain assigned. Completion is completed divided by final assignments, or N/A for zero. Confirm this denominator against the client's spreadsheet before production.

**Therapist Utilization** compares booked minutes with working minutes after shifts, leave and breaks. **Room Utilization** assumes daily opening from 09:00 to 17:00. **Outstanding Makeup Sessions** uses the missed date and lists pending, approved and scheduled entitlements. Use the standard report export menu with export permission.

## Verification

Run immediately after seeding. Integration checks use savepoints to roll back extra records. Permission checks create temporary fictional users with welcome mail disabled and roll back their changes. Keep outbound integrations disabled on a disposable site.

```bash
env/bin/python -m unittest care_module.test_rules -v
bench --site care.localhost execute care_module.acceptance.run
bench --site care.localhost execute care_module.permission_checks.run
```

The historical week should show 29 assignments, 24 completed regular, one completed substitute, one completed makeup, two child absences, one still scheduled and one therapist leave-day. That gives 26 completions and 36 child attendance rows. The acceptance check also creates a child, rejects overlaps and leave conflicts, repeats and moves a booking, approves a makeup, completes it, saves a note and checks updated totals.

### Verification boundaries

The isolated test ran on Frappe's experimental SQLite backend. The environment blocked MariaDB and Redis sockets. Test-only process substitutes handled the empty Redis user-settings lookup during HR setup and user-related queue work during role checks. No such substitutions ship in the app. The Bench acceptance command passed directly, including after app-level synchronization. All five reports ran through Frappe and all five page scripts loaded. The roster UI was exercised in a simulated DOM using saved records. A full MariaDB and Redis migration, concurrent booking stress test, actual browser print layout and end-to-end Desk session remain unverified.

This is a demo. Group attendance is recorded for the whole booking. Half-day leave and half-day attendance block the full date conservatively. Overnight shifts are unsupported. Confirm these rules, room hours, clinical access, data retention and the client's workbook formula before any rollout. Finance, parent portal, WhatsApp and mobile clients remain out of scope. Use separate downstream integrations keyed by the schedule ID for future extensions.
