# Railway Block Planning Demonstration Guide

This guide walks through running the academic prototype, creating and using
accounts, loading the fictional sample railway data, and trying the main
planning and maintenance workflows.

> **Safety and data notice:** This is a software demonstration. The sample
> stations, schedules, trains, blocks, and maintenance requests are fictional.
> A timetable gap, a live train location, a recommendation, or an approval in
> this application does not establish that a railway section is clear or
> authorize work. Real operations require railway control coordination,
> possession procedures, qualified personnel, and the applicable approved
> safety rules.

## 1. Start the project

Open PowerShell in the folder containing `manage.py`. If the project virtual
environment is available, activate it:

```powershell
.\venv\Scripts\Activate.ps1
```

Apply database migrations and prepare the demonstration records:

```powershell
python manage.py migrate
python manage.py seed_demo_data
```

Start Django:

```powershell
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and choose **Login**.

`seed_demo_data` is safe to run more than once. It creates the demonstration
records if they do not already exist and refreshes the sample timetable dates
to tomorrow. It does not clear unrelated application data. Sample records are
marked with `DEMO SAMPLE` descriptions or `DEMO SAMPLE` timetable directions.

## 2. Sign in or create a user

### Quick local demonstration accounts

On the login page, use one of these buttons:

- **Admin** — signs in as the local demonstration administrator.
- **Rahul (Maintenance Engineer)** — signs in as the demonstration maintenance
  engineer.

The accounts are created on first use with random passwords that are not
displayed. The quick buttons only work for requests from the local computer
while Django debug mode and `DEMO_LOGIN_ENABLED` are enabled. Do not expose
these accounts or the quick-login feature on a shared or production server.
Set `DEMO_LOGIN_ENABLED=0` or turn off `DEBUG` to disable the buttons.

The seed command also creates these two accounts, if needed, so they can be
used immediately after preparing the demonstration data.

### Staff self-sign-up

On the login page, expand **Create a staff account**, fill in the username,
name, email, and password, then submit. The new user is assigned only the
**Maintenance Engineer** role and is signed in after registration. Self-sign-up
does not grant administrator, controller, or supervisor permissions.

### Create or assign staff roles as an administrator

1. Sign in with **Admin**.
2. Open **Users** / user management and choose **Add User**.
3. Enter account details, set a password, and select the required role.
4. Assign the railway sections for which the staff member is responsible.
5. Save the account.

Use this administrator-managed workflow to create Operations Controller and
Maintenance Supervisor accounts. A supervisor must be assigned to a request
before updating its maintenance execution stages.

## Page-by-page access guide

The page titles below are the visible headings in the application. The About
Project page also has an expandable **Operations Workspace Pages** directory
for public visitors. It lists the protected page headings without exposing
private records. Hiding a link is not the security boundary: the server checks
the user's role on protected pages and actions.

### Public pages

| Page | Heading or section | What it does |
|---|---|---|
| `/` | **Plan maintenance around railway operations** | Public landing page with Login, About Project, and Contact Us links. |
| `/about/` | **AI-Powered Block Planning** | Public project overview, safety limitations, and the expandable role/page directory. |
| `/contact/` | **Contact Us** | Fictional project team, example email, and demonstration location details. |
| `/accounts/login/` | **Welcome Back** | Public account login and local-only Admin/Rahul demonstration buttons. |
| `/accounts/staff-signup/` | **Create a staff account** | Creates an account with the Maintenance Engineer role only. |
| `/accounts/password_reset/` and token links | Django password-reset headings | Request a reset link and set a new password when email delivery is configured. |
| `/request-demo/` | GET/POST request demonstration | A technical sample endpoint, not a maintenance request form or a real service. |

The root URL `/` is the public landing page. `/dashboard/` requires an
authenticated railway role; visitors are sent to login. **About Project and
Contact Us are the public information pages**; login, staff sign-up, and
password-reset pages are public account-access flows, not role workspaces. The
public-only top navigation links to Login, About, and Contact Us. After signing
in, that public navigation is replaced by the role-specific operations
navigation.

### Administrator pages

| Page / URL | Visible heading | Main purpose |
|---|---|---|
| `/dashboard/` | **Railway Operations Dashboard** | System-wide counts, block-plan summaries, planning analytics, sections, and recent requests. |
| `/users/` | **User Management** | Search/filter accounts and open account creation, editing, role/section assignment, or password reset. |
| `/users/add/`, `/users/<id>/edit/` | **Create User Account** / **Edit User: …** | Create or manage staff accounts and their roles/section assignments. |
| `/sections/` | **Railway Sections** | Search and manage section records; add/edit/delete actions are administrator-only. |
| `/railway-data/` | **Railway Zones, Divisions and Stations** | Review master data and, as Admin, add zones, divisions, and stations. |
| `/assets/` | **Railway Asset Management** | Search assets; Admin can add, edit, and delete asset records. |
| `/trains/` | **Train Management** | View train records and manage them as Admin. |
| `/train-schedules/` | **Train Schedules** | Review timetable intervals and manage schedules as Admin. |
| `/maintenance-requests/` | **Maintenance Requests** | Search/filter all requests and open request forms or actions. |
| `/ai-planner/` | **AI Block Planner** | Inspect one request's scheduled intervals, candidate windows, and supplementary live-data warnings; save a proposal. |
| `/optimize-all/` | **Multiple Request Optimizer** | Compare compatible candidates for pending requests; save selected plans as proposals. |
| `/train-conflicts/` | **Train Conflict Analysis** | Review schedule and block-plan conflicts. |
| `/block-calendar/` | **Block Calendar** | Browse stored blocks by date. |
| `/block-plans/` | **Saved Block Plans** | Review plan status and approve, reject, reschedule, or cancel plans. |
| `/maintenance-requests/<id>/work/` | **Maintenance Work - Request …** | Inspect progress, upload/download permitted evidence, verify eligible work, or record formal release. |
| `/live-train-status/` | **Live Train Status** | Request supplementary status for a train; data may be stale or unavailable. |
| `/notifications/` | **Notifications** | Read the signed-in user's workflow notifications. |
| `/reports/` | **Railway Operations Reports** | Select a reporting period, inspect summaries, and print. |
| `/audit-log/` | **Audit Log** | Review recorded administrative and workflow events. |
| `/admin/` | Django Administration | Manage application records through Django Admin. |

Create/edit/delete flows reuse the relevant list-page design or a shared form
heading such as **Create User Account**, **Add Railway Asset**, **Add Train**,
**Add Train Schedule**, **Submit Maintenance Request**, and their edit
counterparts. Section, train, schedule, and request deletion has a
confirmation page; asset deletion is a confirmed action. Railway zones,
divisions, and stations are added with forms on the **Railway Zones, Divisions
and Stations** page. Evidence download URLs require sign-in and request-level
access.

### Operations Controller pages

Controllers see **Operations Controller Dashboard**, **Railway Sections**,
**Railway Zones, Divisions and Stations**, **Railway Asset Management**,
**Train Management**, **Train Schedules**, **Maintenance Requests**,
**AI Block Planner**, **Multiple Request Optimizer**, **Train Conflict
Analysis**, **Block Calendar**, **Saved Block Plans**, **Live Train Status**,
**Notifications**, and **Railway Operations Reports**. Reference data is
available for planning, but its create/edit/delete actions are administrator
only. Controllers can verify eligible maintenance work; plan approval and
formal release remain administrator actions.

### Maintenance Engineer pages

Engineers see **Maintenance Engineer Dashboard**, **Maintenance Requests**,
the **New Maintenance Request** form, **AI Block Planner**, **Live Train
Status**, **Saved Block Plans**, and **Notifications**. Request, plan, work,
and evidence views are limited to records associated with that engineer.
Engineers can submit requests and review planning options, but cannot approve
plans or advance supervisor-only execution stages.

### Maintenance Supervisor pages

Supervisors see **Maintenance Supervisor Dashboard**, **Maintenance Requests**
(assigned requests only), **Saved Block Plans** (assigned requests only),
**Maintenance Work - Request …**, **Live Train Status**, and
**Notifications**. The assigned supervisor can advance work through the
required sequence and upload evidence. Controllers/Admin verify eligible
inspection work; Admin records formal release.

### Pages that are not public

All dashboards, reference-data pages, maintenance request lists/forms, planner
and optimizer pages, conflict analysis, block calendar, saved plans, work and
evidence pages, live-status lookup, notifications, reports, user management,
audit log, and Django Admin require authentication and the appropriate role.
Entering one of those URLs while signed out redirects to login; trying an
unauthorized action does not grant access.

Additional administrator-only routes include the section, asset, train,
schedule, and request add/edit/delete forms; user add/edit/password-reset
actions; block-plan approve/reject/reschedule/cancel actions; and formal block
release. These actions share the parent page or its confirmation/form heading
and are submitted to role-checked server endpoints.

## 3. Explore the sample records

After running the seed command, the application contains:

- Two fictional sections: Demo Ludhiana–Jalandhar and Demo Jalandhar–Amritsar.
- A demonstration zone, division, and three demonstration stations.
- Three assets: a track segment, a signal, and overhead electrical equipment.
- Four demonstration train records and seven train-schedule intervals.
- Three pending maintenance requests for track repair, signal maintenance,
  and electrical inspection.
- One request with a proposed block plan and one with an approved block plan.
- Rahul’s section assignments and an execution record for the approved plan.

Use **Sections**, **Assets**, **Trains**, **Train Schedules**, and **Maintenance
Requests** to inspect the data. All seed records are fictitious and are not
verified railway timetables or infrastructure information.

## 4. Create a maintenance request

As Rahul or another Maintenance Engineer:

1. Open **Maintenance Requests** and choose **Add Request**.
2. Select an assigned railway section and, if applicable, an asset in that
   same section.
3. Select the work type, enter a clear description and expected duration, and
   set the priority.
4. Choose the requested date and preferred start time. The seeded schedule
   uses tomorrow’s date; select that date when trying the sample workflows.
5. Add worker, equipment, safety, and supporting-document details as needed.
6. Submit the request. It appears as pending for planning.

Engineers can view their own requests. Administrators and controllers can
review all requests.

## 5. Review schedules and generate a plan recommendation

1. Open **Train Schedules** and inspect the sample intervals for the selected
   section and date.
2. Open **AI Block Planner** and select a pending request.
3. Set the planning date to the date used by the sample schedule (tomorrow
   after running the seed command).
4. Review the occupied intervals and the candidate maintenance slots.
5. Select a recommendation to save it as a **Proposed** block plan.
6. Open **Block Plans** to review its proposed status.

The planner derives occupied intervals from the stored timetable and active
proposed or approved plans. Cached live train information may be displayed as
supplementary context and may generate delay or freshness warnings. It does
not replace the timetable or prove that the section is clear.

Administrators and controllers may also use the multi-request optimizer to
review compatible options for pending requests. Saving selected optimized
options creates plans for review; the results are recommendations, not
operating authority.

## 6. Approve or reject a proposed plan

1. Sign in as **Admin**.
2. Open **Block Plans** and locate a proposed plan.
3. Review its section, time, related request, and any conflict or live-data
   warnings.
4. Choose **Approve** or **Reject**. A rejection requires a reason.
5. An approved plan becomes scheduled and gets an execution record. A rejected
   plan remains in the history with its decision information.

An application approval is only an academic workflow state. It is not a real
railway block authorization.

## 7. Record work, evidence, verification, and release

For a complete execution walkthrough, first create a Maintenance Supervisor
account using the administrator user-management page and assign that
supervisor to the relevant request.

1. After an administrator approves a plan, open the request’s **Work** page.
2. The assigned supervisor records each available progress stage in order:
   team arrival, safety checks, work in progress, work completed, then
   inspection requested.
3. Upload before/after or completion evidence where appropriate. Only
   supported JPG, PNG, or PDF files within the configured size limit are
   accepted.
4. An administrator or controller reviews the completed work and verifies it.
5. An administrator records formal release in the application.
6. Review progress events, notifications, and audit history for the recorded
   workflow.

Do not use the demonstration workflow as a substitute for real-world safety
checks or release procedures.

## 8. Reports, notifications, and live train status

- **Dashboard** summarizes requests, schedules, plans, and availability
  indicators.
- **Reports** provides operational summaries for the application’s stored
  data.
- **Notifications** shows application workflow updates.
- **Audit Log** records supported administrative and workflow actions.
- **Live Train Status** is optional. Without a configured `RAILWAY_API_KEY`,
  external train-status requests are not made successfully and the page may
  show an unavailable-data message. The sample train IDs and schedules are
  fictional. Do not configure an API key unless you intend to use the external
  service and have checked its current terms and request limits.

Live train information can be stale or unavailable. A train’s reported
station, delay, or location is not proof that any section is free of trains.

## 9. Add your own records

Use the application’s administrator pages to add or edit zones, divisions,
stations, sections, assets, trains, schedules, users, and staff assignments.
Then use the maintenance request and planning workflows above. Keep sample
records clearly distinguished from real or verified operational data.

The seed command adds only records with demonstration identifiers; it does not
reset the database. A full database flush is destructive and removes users
and all application records, so do not run `python manage.py flush` unless
you intentionally want to erase the local database.
