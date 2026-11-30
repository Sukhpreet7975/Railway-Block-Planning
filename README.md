# AI-Powered Automatic Block Planning to Maximize Asset Availability for Train Operations on Indian Railways

> **Academic project prototype** --- A Django-based platform for
> analysing train schedules, identifying feasible maintenance windows,
> and supporting railway maintenance block planning.

![Python](https://img.shields.io/badge/Python-3.x-blue?logo=python)
![Django](https://img.shields.io/badge/Django-Backend-092E20?logo=django)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?logo=bootstrap)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite)
![Status](https://img.shields.io/badge/Status-Academic%20Prototype-orange)

## Table of Contents

1.  [Project Overview](#project-overview)
2.  [Problem Statement](#problem-statement)
3.  [Objectives](#objectives)
4.  [Novelty and Key Contribution](#novelty-and-key-contribution)
5.  [Features and Functionality](#features-and-functionality)
6.  [Scheduling Engine](#scheduling-engine)
7.  [User Roles](#user-roles)
8.  [Technology Stack](#technology-stack)
9.  [Project Structure](#project-structure)
10. [Database Design](#database-design)
11. [Installation](#installation)
12. [Configuration](#configuration)
13. [Running the Application](#running-the-application)
14. [Sample Data](#sample-data)
15. [Application Workflow](#application-workflow)
16. [Security](#security)
17. [Implementation Status](#implementation-status)
18. [Testing](#testing)
19. [Manual Testing Checklist](#manual-testing-checklist)
20. [Limitations](#limitations)
21. [Future Enhancements](#future-enhancements)
22. [Disclaimer](#disclaimer)
23. [Project Information](#project-information)
24. [License](#license)

------------------------------------------------------------------------

## Project Overview

Railway maintenance is essential for safe and reliable infrastructure.
Maintenance activities such as track repair, signal maintenance, and
electrical inspection must be planned around train movements. Finding a
suitable time window manually can be difficult, especially when several
schedules and maintenance requests must be considered.

This project implements a web-based **Railway Maintenance Block Planning
System**. It brings railway sections, train schedules, maintenance
requests, proposed block plans, approval decisions, execution tracking,
and planning reports together in one platform.

The system analyses train schedule intervals for a selected railway
section, identifies free time windows, and recommends windows that can
accommodate the requested maintenance duration. For multiple pending
requests, it uses Google OR-Tools CP-SAT to select non-overlapping
candidates on each section while considering request priority and
preferred timing. Its goal is to support more organised, consistent,
and data-informed maintenance planning.

## Problem Statement

Manual or disconnected maintenance planning processes can make it
difficult to:

-   Find a time window long enough for a maintenance task.
-   Check train schedules for possible conflicts.
-   Consider existing proposed or approved maintenance blocks.
-   Prioritise urgent maintenance requests.
-   Track requests and block-plan statuses centrally.
-   Understand the relationship between planned downtime and asset
    availability.

The proposed system addresses these challenges through a centralised web
application and an automated scheduling process based on the data
entered into the system.

## Objectives

-   Maintain railway section and train information.
-   Store train schedules against railway sections.
-   Allow authorised users to submit and manage maintenance requests.
-   Detect occupied time intervals from train schedules.
-   Calculate free windows for maintenance activities.
-   Recommend feasible windows based on duration and preferred timing.
-   Store and track proposed maintenance block plans.
-   Support role-based access and administrative review.
-   Present planning information through dashboards and reports.
-   Provide a foundation for multi-request optimisation.

## Novelty and Key Contribution

### Main novelty

The central contribution is the **integration of train-schedule conflict
detection, maintenance-window identification, and preference-aware
maintenance block recommendations in one web-based planning workflow**.

Rather than merely recording maintenance requests, the system analyses
the stored schedule data to help identify when maintenance work may fit
into available time.

### Key contributions

1.  **Schedule-aware planning:** Uses train schedule intervals for the
    selected railway section to identify occupied periods.
2.  **Automatic conflict detection:** Treats train-occupied intervals
    and applicable existing block plans as unavailable time.
3.  **Maintenance-window recommendations:** Finds free intervals and
    checks whether the requested work duration fits.
4.  **Preference-aware ranking:** Ranks feasible recommendations using
    the requested preferred start time and scheduling window.
5.  **Priority-aware request management:** Records Critical, High,
    Medium, and Low priorities for planning and review.
6.  **Centralised workflow:** Connects railway sections, trains,
    schedules, maintenance requests, and block plans.
7.  **Availability-oriented reporting:** Provides a basis for analysing
    planned downtime and asset availability.

The distinctive contribution is this particular integration and
implementation. The project does not claim that railway block planning
or automated railway scheduling is itself a new concept.

> **Technical accuracy:** The single-request planner is rule-based.
> Multi-request planning uses Google OR-Tools CP-SAT constraint
> optimisation. Neither component is a trained machine-learning model.

## Features and Functionality

The following modules are implemented in the current repository:

  -----------------------------------------------------------------------
  Module                              Functionality
  ----------------------------------- -----------------------------------
  Dashboard                           Summarises sections, trains,
                                      requests, plans, and planning
                                      indicators.

  Railway section management          Creates, views, updates, and
                                      deletes section records.

  Train management                    Maintains train numbers and names.

  Train schedule management           Stores train movement intervals
                                      against sections.

  Maintenance requests                Records work type, description,
                                      duration, priority, preferred
                                      start, and status.

  Automated block planner             Analyses occupied intervals and
                                      recommends feasible maintenance
                                      windows.

  Saved block plans                   Stores and displays proposed plans
                                      and their statuses.

  Approval workflow                   Lets authorised users approve,
                                      reject, and cancel proposed plans.

  Multiple-request optimiser          Uses Google OR-Tools CP-SAT to
                                      select compatible slots for pending
                                      requests; conflicts are prevented
                                      on the same section.

  Reports                             Presents maintenance requests,
                                      block plans, and availability
                                      summaries for daily, weekly, or
                                      monthly periods.

  Authentication and roles            Restricts protected pages and
                                      management actions to authorised
                                      users.

  Live train information              Optionally retrieves third-party
                                      running status, caches responses,
                                      stores successful timestamped
                                      snapshots, and displays delay or
                                      freshness warnings.

  Maintenance execution               Tracks safety-stage progress,
                                      evidence, inspection, verification,
                                      and authorised block release.

  Audit and notifications             Records workflow actions and
                                      provides recipient-scoped in-app
                                      notifications.
  -----------------------------------------------------------------------

### Maintenance work categories

-   Track Repair
-   Signal Maintenance
-   Electrical Inspection
-   Track Inspection
-   Other

### Request priorities

-   Critical
-   High
-   Medium
-   Low

### Example railway sections

Illustrative development data may include Ludhiana--Jalandhar,
Jalandhar--Amritsar, and Ludhiana--Ambala. These are sample records, not
live operational railway data.

## Scheduling Engine

The single-request scheduling process uses time intervals:

1.  The planner selects a maintenance request and planning date.
2.  The system defines a planning window (the example implementation
    uses a 24-hour window from midnight to midnight the following day).
3.  Train schedules overlapping that window are retrieved for the
    selected section.
4.  Train movements and applicable existing proposed or approved block
    plans are collected as occupied intervals.
5.  Overlapping occupied intervals are merged.
6.  The gaps between occupied intervals are calculated as free windows.
7.  Each free window is checked against the requested maintenance
    duration.
8.  Feasible windows are ranked by their difference from the preferred
    start time, with earlier times used as a tie-breaker.
9.  The planner reviews a recommendation and can save a proposed plan.

### Simplified example

Suppose a section has these illustrative train-occupied intervals:

  Occupied interval   Status
  ------------------- ----------
  08:00--08:45        Occupied
  09:00--09:40        Occupied
  11:00--12:00        Occupied

For a planning window from 00:00 to 00:00 the following day, the free
windows are:

-   00:00--08:00
-   08:45--09:00
-   09:40--11:00
-   12:00--00:00 the following day

A 60-minute maintenance task cannot fit into the 15-minute gap, but may
fit into the other sufficiently long gaps. Actual recommendations depend
on the data and rules in the running application.

## User Roles

  -----------------------------------------------------------------------
  Role                                Intended permissions
  ----------------------------------- -----------------------------------
  Admin                               Manage user roles, railway data,
                                      review plans, verify work, and
                                      release completed blocks.

  Operations Controller               Review requests and schedules,
                                      propose plans, and verify
                                      maintenance completion.

  Maintenance Engineer                Submit maintenance requests and
                                      view requests submitted by them.

  Maintenance Supervisor              View assigned work and record
                                      sequential maintenance progress.

  Visitor                             Access only pages intentionally
                                      made public.
  -----------------------------------------------------------------------

Permissions are enforced by the application's Django views and role
decorators. A Django superuser may bypass custom role checks where
configured. Access to Django Admin separately requires appropriate staff
permissions.

## Technology Stack

  -----------------------------------------------------------------------
  Technology                          Purpose
  ----------------------------------- -----------------------------------
  Python                              Programming language and scheduling
                                      logic

  Django                              Backend, routing, authentication,
                                      ORM, and forms

  Django Templates                    Server-rendered frontend

  HTML5, CSS3                         Structure and styling

  JavaScript                          Client-side interactions

  Bootstrap 5                         Responsive interface

  Bootstrap Icons                     Interface icons

  SQLite                              Development database

  Chart.js                            Dashboard visualisations, where
                                      used by the templates

  Google OR-Tools                     CP-SAT multi-request scheduling

  Visual Studio Code                  Development environment

  Git and GitHub                      Version control and hosting
  -----------------------------------------------------------------------

## Project Structure

The project is organised as a Django project with an `operations`
application:

``` text
RailwayBlockPlanning/
├── manage.py
├── db.sqlite3
├── requirements.txt
├── railway_project/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── operations/
│   ├── migrations/
│   ├── services/
│   │   ├── activity.py
│   │   ├── analytics.py
│   │   ├── block_planner.py
│   │   ├── maintenance_workflow.py
│   │   ├── multi_request_optimizer.py
│   │   └── railway_engine.py
│   ├── admin.py
│   ├── apps.py
│   ├── context_processors.py
│   ├── decorators.py
│   ├── forms.py
│   ├── models.py
│   ├── tests.py
│   ├── urls.py
│   └── views.py
├── templates/
│   ├── operations/
│   │   ├── base.html
│   │   ├── home.html
│   │   ├── dashboard.html
│   │   ├── about.html
│   │   ├── ai_block_planner.html
│   │   ├── block_plan_list.html
│   │   ├── multi_request_optimizer.html
│   │   ├── maintenance_work.html
│   │   └── reports.html
│   └── registration/
│       └── login.html
└── static/
    └── css/
        └── style.css
```

## Database Design

### RailwaySection

Stores section information:

-   `section_code`
-   `name`
-   `from_station`
-   `to_station`
-   `distance_km`
-   `is_active`

### Train

Stores train identification:

-   `train_number`
-   `train_name`

### TrainSchedule

Connects a train to a railway section and stores its scheduled interval:

-   `train`
-   `section`
-   `start_time`
-   `end_time`
-   `direction`

### LiveTrainSnapshot

Stores timestamped responses from the optional live train status service.
Snapshots are separate from `TrainSchedule` and are supplementary only:

-   `train_number`
-   `train_name`
-   `status`
-   `is_stale`
-   `raw_data`
-   `fetched_at`

### MaintenanceRequest

Stores maintenance work:

-   `section`
-   `work_type`
-   `description`
-   `duration_minutes`
-   `priority`
-   `preferred_start`
-   `status`
-   `submitted_by`
-   `assigned_to`
-   `created_at`

### BlockPlan

Stores a planned maintenance block:

-   `maintenance_request`
-   `start_time`
-   `end_time`
-   `status`
-   `created_at`

Typical plan statuses include Proposed, Approved, Cancelled, and
Rejected, and Completed. A plan records its decision reason, decision
maker, and decision time as well as its request and planned interval.

### Execution and supporting records

-   `MaintenanceExecution` tracks work from team arrival and safety
    checks through work, inspection, verification, and block release.
-   `MaintenanceProgressEvent` records each execution status transition
    and its actor and note.
-   `MaintenanceEvidence` associates uploaded JPG, PNG, or PDF evidence
    with an execution. Files are limited to 5 MB and checked against
    their file signature.
-   `AuditLog` records application actions and related object details.
-   `Notification` stores user-specific messages and read timestamps.
-   `LiveTrainSnapshot` stores timestamped third-party status responses;
    it is separate from timetable schedule data.

## Installation

### Prerequisites

-   Python 3
-   pip
-   Visual Studio Code (recommended)
-   Git (optional)

### 1. Clone the repository

``` bash
git clone https://github.com/Sukhpreet7975/Railway-Block-Planning.git
cd Railway-Block-Planning
```

Alternatively, open the existing project folder in VS Code.

### 2. Create and activate a virtual environment

**Windows Command Prompt:**

``` bat
python -m venv venv
venv\Scripts\activate.bat
```

**Windows PowerShell:**

``` powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use Command Prompt or follow your
organisation's approved PowerShell execution-policy guidance.

### 3. Install dependencies

``` bash
python -m pip install -r requirements.txt
```

The requirements file installs Django, Requests, python-dotenv, and
Google OR-Tools (among other pinned dependencies). OR-Tools is required
by the multi-request optimiser.

### 4. Apply database migrations

``` bash
python manage.py migrate
```

Use `python manage.py makemigrations` only when you have changed a model
and are creating a new migration during development.

### 5. Create an administrator

``` bash
python manage.py createsuperuser
```

Follow the prompts to create the account.

### 6. Start the development server

``` bash
python manage.py runserver
```

Open the application at http://127.0.0.1:8000/.

On the local development server, the login page offers one-click demo
Admin and Maintenance Engineer access. These buttons are available only
when `DEBUG` and `DEMO_LOGIN_ENABLED` are enabled and the request comes
from the local machine. The accounts are created on first use with
random, undisclosed passwords; disable the buttons with
`DEMO_LOGIN_ENABLED=0` or by disabling `DEBUG`. Do not enable development
login on a shared or production server.

The login page also allows staff registration. Self-registered accounts
receive only the Maintenance Engineer role; an administrator must assign
any elevated role. After a fresh database reset, use the local Admin demo
button to create sections and other master data before planning maintenance.

## Configuration

### Django settings

Check `railway_project/settings.py` and ensure:

-   `operations` is included in `INSTALLED_APPS`.
-   The project templates directory is configured.
-   Static files are configured.
-   Database settings are correct.
-   Login and logout redirects point to valid routes.

Typical development settings include:

``` python
INSTALLED_APPS = [
    # Django default applications...
    'operations',
]

# Inside the existing TEMPLATES configuration:
'DIRS': [BASE_DIR / 'templates'],

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/accounts/login/'
```

Keep the rest of Django's generated `TEMPLATES` configuration; the
snippet above is not a complete replacement for it.

### URL configuration

The project URL configuration should include Django Admin, built-in
authentication URLs, and application URLs:

``` python
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
    path('', include('operations.urls')),
]
```

### Configure application roles

The role groups `Admin`, `Operations Controller`, `Maintenance Engineer`,
and `Maintenance Supervisor` are seeded by the operations migrations.
Use the application's user-management page to assign roles. Django Admin
site access is separate and requires the user's Django staff permission.

### Optional Railway Engine status lookup

The live-status integration is supplementary and uses the third-party
Railway Engine API only when `RAILWAY_API_KEY` is configured in the
environment (for example, in the root `.env` file, which is ignored by
Git). Do not commit the key. Successful responses are cached for
900 seconds by default and stored as timestamped live snapshots, separate
from timetable schedules. The planner checks at most five unique trains
per view by default; configure `LIVE_TRAIN_CACHE_TIMEOUT` or
`LIVE_TRAIN_PLANNER_LIMIT` through environment variables if needed.
Without an API key the rest of the application continues to work, and
live status remains unavailable.

### Email and evidence storage

Development email defaults to Django's console backend. Configure Django's
`EMAIL_BACKEND` and related email environment variables before using a
real mail service. Maintenance evidence is stored under private media
storage and served through permission-checked application views.

## Running the Application

1.  Activate the virtual environment.
2.  Open a terminal in the folder containing `manage.py`.
3.  Apply migrations if models have changed.
4.  Run `python manage.py runserver`.
5.  Visit http://127.0.0.1:8000/.
6.  Log in using an authorised account.

Stop the development server with `CTRL + C`.

Useful routes in the current project design:

  Page or feature              Local URL
  ---------------------------- ----------------------------------
  Home                         `/`
  About                        `/about/`
  Dashboard                    `/dashboard/`
  Login                        `/accounts/login/`
  Railway sections             `/sections/`
  Trains                       `/trains/`
  Train schedules              `/train-schedules/`
  Maintenance requests         `/maintenance-requests/`
  Single-request planner       `/ai-planner/`
  Multi-request optimiser      `/optimize-all/`
  Saved block plans            `/block-plans/`
  Reports                      `/reports/`
  Live train status            `/live-train-status/`
  Notifications                `/notifications/`
  Audit log                    `/audit-log/`
  User management              `/users/`
  Django Admin                 `/admin/`

The route list is defined in `operations/urls.py`; some pages and actions
require an authenticated user with the appropriate role.

## Sample Data

Illustrative development data may include:

  Section code   Route                     Example distance
  -------------- ----------------------- ------------------
  SEC001         Ludhiana -- Jalandhar                60 km
  SEC002         Jalandhar -- Amritsar                80 km
  SEC003         Ludhiana -- Ambala                  110 km

Example train records:

-   12029 --- Swarna Shatabdi Express
-   12030 --- New Delhi Shatabdi Express
-   12459 --- New Delhi Amritsar Express
-   14631 --- Dehradun Amritsar Express
-   12925 --- Paschim Express

Example maintenance requests can cover track repair, signal maintenance,
electrical inspection, and track inspection, with different durations
and priorities.

All sample records are for software testing and demonstration. They are
not verified timetables or live railway information.

The repository does not include a separate sample-data fixture. Add
sections, trains, schedules, and maintenance requests through the
application's management pages or Django Admin before trying the
planner.

## Application Workflow

The diagram shows the implemented planning and maintenance lifecycle.
Live train status, when configured, is supplementary information only:
it is never used as proof that a section is clear.

```mermaid
flowchart TD
    A[Authorised user signs in] --> B[Create or select maintenance request]
    B --> C[Select section and planning date]
    C --> D[Load section train schedules]
    C --> E[Load applicable proposed and approved blocks]
    D --> F[Merge occupied intervals]
    E --> F
    F --> G[Calculate free windows and filter by task duration]
    G --> H[Rank candidate times by preferred start]
    H --> I[Review recommendation]
    I --> J[Save proposed block plan]
    J --> K{Controller decision}
    K -->|Approve| L[Plan approved]
    K -->|Reject| M[Plan rejected]
    K -->|Cancel| N[Plan cancelled]
    L --> O[Record execution progress and evidence]
    O --> P[Inspect and verify completed work]
    P --> Q[Authorised block release]
    J --> R[Update dashboard, reports, audit log and notifications]
    L --> R
    M --> R
    N --> R
    Q --> R
    S[Optional OR-Tools multi-request optimisation] -. selects non-overlapping candidates .-> J
    T[Optional live status API] -. supplementary context only .-> H
```

## Security

The application includes:

-   Django authentication for login and logout.
-   CSRF tokens in POST forms.
-   Role-based view protection through custom decorators.
-   Django ORM for database access.
-   ModelForms for structured data entry.
-   Form validation for relevant date and time fields.
-   Protected database relationships where configured.
-   Role-aware views and permission-checked evidence downloads.
-   Evidence file extension, size, and signature validation.

### Deployment warning

The checked-in Django settings are for local development (`DEBUG` is
enabled and the development secret key is in the settings file). Do not
deploy these settings to a public server. Before deployment, move the
secret key to a protected environment variable, disable debug mode,
configure allowed hosts, use HTTPS and a production database, set up
private media storage, and complete a permissions and deployment
security review.

## Implementation Status

  -----------------------------------------------------------------------
  Status                              Implemented scope
  ----------------------------------- -----------------------------------
  Implemented                         Django application, database
                                      models, migrations, templates, and
                                      role-aware views.

  Implemented                         Section, train, schedule, and
                                      maintenance request management.

  Implemented                         Single-request time-window
                                      recommendations and OR-Tools
                                      multi-request scheduling.

  Implemented                         Block-plan approval, rejection,
                                      cancellation, execution tracking,
                                      evidence, audit logs, and
                                      notifications.

  Implemented                         Dashboard and daily, weekly, and
                                      monthly reporting.

  Optional                            Third-party live train status,
                                      when API credentials are supplied.

  Future enhancement                  Real operational integrations,
                                      additional safety and resource
                                      constraints, and production
                                      deployment hardening.
  -----------------------------------------------------------------------

The optimiser currently considers request priority, preferred timing,
schedule availability, and conflicts between blocks on the same
section. It does not optimise crew, equipment, or real-world railway
operating constraints.

## Testing

Run the Django test suite from the directory containing `manage.py`:

``` bash
python manage.py test operations
```

The tests cover scheduling, analytics, permissions, workflow and other
application behavior. For a quick configuration check, run
`python manage.py check`.

## Manual Testing Checklist

### Application basics

-   [ ] Application starts without errors.
-   [ ] Home, login, and dashboard pages load.
-   [ ] Static assets load correctly.
-   [ ] Unauthenticated users are redirected from protected pages.

### Data management

-   [ ] Permitted users can manage railway sections.
-   [ ] Permitted users can manage trains and schedules.
-   [ ] Invalid schedule intervals are rejected.
-   [ ] Maintenance requests can be submitted and viewed.
-   [ ] Required fields and invalid values are validated.

### Scheduling

-   [ ] Schedules for the selected section are retrieved.
-   [ ] Overlapping train intervals are merged correctly.
-   [ ] Free windows are calculated correctly.
-   [ ] A task cannot be placed in a window shorter than its duration.
-   [ ] Existing active block plans are treated as occupied.
-   [ ] Cancelled plans are excluded from occupied intervals.
-   [ ] Recommendations are ranked consistently.
-   [ ] A recommendation is revalidated before saving.

### Permissions and reports

-   [ ] Planner and administrator permissions are tested separately.
-   [ ] Unauthorised users cannot perform restricted actions.
-   [ ] Approval and cancellation actions accept only valid POST
    requests.
-   [ ] Dashboard totals match database records.
-   [ ] Report totals and availability calculations are checked against
    test data.

## Limitations

-   The application is an academic prototype and uses illustrative data.
-   Recommendation quality depends on the completeness and correctness
    of stored schedules and maintenance records.
-   The basic single-request engine is rule-based and is not a trained
    machine-learning model.
-   A free interval in the stored timetable does not prove that a real
    railway block is safe or operationally permissible.
-   Real railway operations involve additional constraints such as
    possessions, line capacity, direction, speed restrictions, crew and
    equipment availability, safety margins, and formal approvals. These
    are outside the basic model unless explicitly implemented.
-   Availability metrics require a clearly defined numerator,
    denominator, time period, and treatment of planned versus unplanned
    downtime.
-   The multi-request optimiser handles timetable intervals, section
    conflicts, priority, and preferred timing, but does not model crew,
    equipment, possessions, or other real-world operational constraints.
-   Live status depends on the availability and freshness of a
    third-party API and is limited to protect its request allowance.

## Future Enhancements

1.  **Additional operational constraints:** Model authorised safety
    buffers, possessions, crew and equipment availability, and
    section-specific restrictions.
2.  **Official operational integration:** Consider railway-authorised
    data and control-system integration only after formal access,
    validation, and safety review.
3.  **Reporting exports:** Add controlled CSV or Excel export for
    demonstration datasets and reports.
4.  **Production deployment:** Use a production database, secure
    hosting, HTTPS, monitoring, backups, and a complete security review.

## Final Implementation Status

The project includes database constraints and indexes for schedule, block,
request, asset, notification, and live-snapshot operations. Operational
lists support search, filtering, pagination, and database-backed sorting
through the optimized Django views. Railway zones, divisions, stations,
assets, staff assignments, and master-data CRUD are available through the
application and Django administration.

The current prototype implements the complete software workflow defined for
the academic demonstration: role-based dashboards, staff and section
assignment, detailed maintenance requests, timetable and block conflict
analysis, OR-Tools optimization, AI recommendations with impact summaries,
live RailEngine status caching and timestamped snapshots, block approval,
rejection and rescheduling, maintenance execution, evidence, inspection,
formal release, notifications, audit logging, daily/weekly/monthly reports,
and focused automated tests.

Safety-critical limitations remain: live status and timetable gaps are
advisory, and no software output authorizes a real railway block or
clears track. Real possession, control coordination, crew, equipment,
authorized inspection, and formal railway procedures remain external to
this demonstration and must be performed by qualified railway personnel.

## Disclaimer

This software is an **academic demonstration prototype** developed for
educational and research purposes. The optional Railway Engine API is a
third-party data source and is not an Indian Railways operational system.

It uses illustrative schedules and simplified planning assumptions.
Live train status is separate from timetable data and must not be used to
infer that a railway section is clear. A timetable gap is only a
candidate planning window, not a confirmed safe maintenance window. This
application is not connected to Indian Railways' control systems and must
not be used to issue, approve, or execute real railway maintenance
blocks or make safety-critical decisions.

All real railway maintenance and block decisions must follow applicable
railway rules, approved procedures, and the authority of qualified
railway personnel.

## Project Information

**Project Title:** AI-Powered Automatic Block Planning to Maximize Asset
Availability for Train Operations on Indian Railways

**Student:** Sukhpreet Singh

**Course Code:** INT253

**Registration Number:** 12307119

Developed as an academic project using Python, Django, and web
technologies. This project is an educational prototype and is not an
official Indian Railways system.

------------------------------------------------------------------------

## License

This project is distributed under the [MIT License](./LICENSE).
