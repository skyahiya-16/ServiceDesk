# ServiceDesk — IT Service Management System

ServiceDesk is a multi-organization IT service management platform that keeps internal support requests, team routing, escalations, and reporting organized in one calm workspace.

## Project Overview

In most offices, IT and operations requests get lost across emails and chat threads. ServiceDesk gives every company its own isolated workspace where:

- **Customers (Requesters)** raise tickets with categories, priorities, and screenshots or PDFs, then follow progress and escalate urgent blockers.
- **Company Admins and Managers** structure departments, support teams, and categories, route incoming tickets to the right specialists, monitor escalations, and export analytics reports.
- **Support Agents (Employees)** work their assigned queue, review attachments, post status updates, and resolve tickets while keeping managers and requesters automatically notified.

## Key Capabilities

- **Multi-Organization Isolation & Role Permissions:** Separate scoped access for Super Admins, Company Admins, Managers, Support Agents, and Customers.
- **Department → Team → Agent Routing:** Assign tickets through structured organizational teams with real-time department and agent lookups.
- **Ticket Escalation Management:** Escalate unresolved tickets to Level 1 (Manager Review) or Level 2 (Urgent Executive), automatically raising ticket priority, logging an audit note, and alerting leadership.
- **Real-Time & Email Notifications:** Live topbar notification feed, unread counter, toast alerts, desktop OS alerts (plus optional background tray notifier), and SMTP/console email notifications on creation, assignment, updates, and escalation.
- **Dashboard Insights & Analytics Reporting:** Live resolution rates, active backlog, priority/category/department breakdowns, agent workload metrics (`/analytics/`), and formula-safe CSV exports (`/analytics/export/`).
- **Protected File Attachments:** Upload PNG, JPG, JPEG, or PDF files (size- and extension-checked) with authorized inline preview and download controls.

## User Roles & Access Matrix

| Role | Responsibilities | Accessible Pages & Actions |
|---|---|---|
| Super Admin | Manage the platform and onboard organizations | Organizations (`/organization/home`, create/edit/toggle), Create Company Admin, All Tickets, Analytics & CSV |
| Company Admin | Run organization structure, users, and support ops | Dashboard & Insights, Organizations, Departments, Teams & Members, Categories, Add Users, Support Tickets, Assign Agent, Escalate, Analytics & CSV |
| Manager | Coordinate teams, categories, triage, and reports | Dashboard & Insights, Organization View, Teams & Members, Categories, Add Users, Support Tickets, Assign Agent, Escalate, Analytics & CSV |
| Support Agent (Employee) | Investigate assigned tickets and deliver fixes | Dashboard & Insights, Assigned Tickets, Ticket Details, Post Comment & Status Update, Escalate, Create Ticket, Categories |
| Customer | Submit support requests and track resolution | Dashboard & Insights, My Tickets, Create Ticket & Attachments, Own Ticket Details, Escalate, Activity Updates |

## Screenshots

| Landing Hero | Core Capabilities (Bento Grid) | Sign In (English Green Particles) |
|---|---|---|
| ![Landing Hero](docs/screenshots/landing.png) | ![Core Capabilities](docs/screenshots/landing-capabilities.png) | ![Sign In](docs/screenshots/login.png) |

| Admin Dashboard & Insights | Support Queue | Analytics & Reporting |
|---|---|---|
| ![Admin Dashboard](docs/screenshots/admin-dashboard.png) | ![Admin Support Queue](docs/screenshots/admin-queue.png) | ![Analytics & Reporting](docs/screenshots/analytics.png) |

| Ticket Escalation | Agent Ticket Update | Customer Portal |
|---|---|---|
| ![Ticket Escalation](docs/screenshots/escalate-ticket.png) | ![Agent Ticket Update](docs/screenshots/agent-update.png) | ![Customer Dashboard](docs/screenshots/customer-dashboard.png) |

## Workflow & Ticket Lifecycle

### Step-by-Step Support Flow

1. **Onboarding & Organization Setup:** A Super Admin registers an organization and creates its Company Admin. The Company Admin creates departments, ticket categories, support teams, managers, agents, and customers.
2. **Raising a Ticket:** Customers or staff log an issue with category, priority, description, and optional file attachments. Company Admins and Managers immediately receive an in-app and email alert.
3. **Triage & Team Assignment:** A Company Admin or Manager opens the ticket, chooses the responsible department, team, and agent, and assigns it (`OPEN` → `ASSIGNED`), notifying both the agent and requester.
4. **Investigation, Updates & Escalation:** The assigned agent updates progress (`IN_PROGRESS` / `PENDING`) with comments. If an issue risks an SLA breach, authorized users can escalate it (`Level 1` / `Level 2`), upgrading priority and alerting managers immediately.
5. **Resolution & Reporting:** Once resolved or closed (`RESOLVED` / `CLOSED`), dashboard metrics update automatically and managers can filter trends or export CSV reports from `/analytics/`.

### Visual Flow Diagram

```mermaid
flowchart TD
    classDef allUsers fill:#1b4332,stroke:#102820,color:#ffffff,rx:12,ry:12
    classDef adminMgr fill:#0f172a,stroke:#334155,color:#ffffff,rx:12,ry:12
    classDef agentRole fill:#2d6a4f,stroke:#1b4332,color:#ffffff,rx:12,ry:12
    classDef customerRole fill:#b45309,stroke:#78350f,color:#ffffff,rx:12,ry:12
    classDef alertNode fill:#991b1b,stroke:#7f1d1d,color:#ffffff,rx:12,ry:12

    Start(["Landing Page (/)"]):::allUsers --> AuthCheck{"Signed in?"}
    AuthCheck -- "No" --> Login["Sign In (/accounts/)"]:::allUsers
    Login --> AuthValid{"Valid credentials?"}
    AuthValid -- "No" --> LoginErr["Show Error / Rate Limit"]:::alertNode --> Login
    AuthValid -- "Yes" --> Dash["Role Dashboard & Insights (/dashboard)"]:::allUsers
    AuthCheck -- "Yes" --> Dash

    Dash --> RoleBranch{"User Role?"}

    RoleBranch -- "Super Admin" --> OrgMgmt["Organizations (/organization/home)"]:::adminMgr
    OrgMgmt --> AddCoAdmin["Create Company Admin (/accounts/sign_up)"]:::adminMgr

    RoleBranch -- "Admin / Manager" --> TeamMgmt["Departments, Teams, Categories & Users"]:::adminMgr
    RoleBranch -- "Admin / Manager" --> Analytics["Analytics & CSV Export (/analytics/)"]:::adminMgr

    RoleBranch -- "Customer / Staff" --> CreateTkt["Create Ticket + Files (/tickets/create_tickets)"]:::customerRole
    CreateTkt --> TktOpen["Ticket OPEN + Email & Live Alert"]:::allUsers

    TktOpen --> Queue["Filterable Ticket Queue (/tickets/view_assigned_tickets)"]:::allUsers
    Dash --> Queue
    Queue --> ViewDetail["Ticket Details & Activity (/tickets/view_ticket/id)"]:::allUsers

    ViewDetail --> EscalateCheck{"Blocked / SLA Risk?"}
    EscalateCheck -- "Yes" --> Escalate["Escalate L1 / L2 (/tickets/escalate_ticket/id)"]:::alertNode
    Escalate --> NotifyEsc["Upgrade Priority + Notify Leadership"]:::alertNode --> ViewDetail

    ViewDetail --> AssignCheck{"Admin / Manager Assigns?"}
    AssignCheck -- "Yes" --> AssignForm["Dept -> Team -> Agent (/tickets/assign_to_agents/id)"]:::adminMgr
    AssignForm --> TktAssigned["Ticket ASSIGNED + Notify Agent & Customer"]:::adminMgr

    TktAssigned --> AgentWork["Agent Opens Ticket Queue"]:::agentRole
    ViewDetail -- "Assigned Agent" --> AgentWork
    AgentWork --> AddComment["Post Comment & Status (/tickets/ticket_comment/id)"]:::agentRole
    AddComment --> StatusChoice{"Next Status?"}
    StatusChoice -- "IN_PROGRESS / PENDING" --> AgentWork
    StatusChoice -- "RESOLVED / CLOSED" --> Done(["Ticket Completed & Metrics Updated"]):::allUsers
```

## Technology Stack

- **Backend:** Python, Django
- **Frontend:** HTML, CSS, JavaScript, Bootstrap
- **Database:** PostgreSQL
- **Database Interaction:** Django ORM
- **Version Control:** Git & GitHub

## Project Structure

```text
ServiceDesk/
│
├── accounts/
├── config/
├── core/
├── organization/
├── tickets/
├── static/
├── templates/
├── manage.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/skyahiya-16/ServiceDesk.git
cd ServiceDesk
```

### 2. Create a virtual environment

```bash
python -m venv env
```

Activate it on Windows:

```bash
env\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root and configure your local settings:

```env
DJANGO_SECRET_KEY=your-secret-key
DB_NAME=servicedesk_db
DB_USER=postgres
DB_PASSWORD=your-database-password
DB_HOST=localhost
DB_PORT=5433
```

Make sure PostgreSQL is running and the configured database exists.

### 5. Apply database migrations

```bash
python manage.py migrate
```

### 6. Create a superuser

```bash
python manage.py createsuperuser
```

### 7. Run the development server

```bash
python manage.py runserver
```

Open the application:

```text
http://127.0.0.1:8000/
```

### 8. Desktop & Background Laptop Notifications

1. **In-Browser / Minimized Window / Installed PWA Alerts:** Open the notification bell dropdown in the topbar and click **Enable** next to `Laptop OS alerts` (or install ServiceDesk via Chrome/Edge **Install App** from `/manifest.webmanifest` + `/sw.js`).
2. **Even When the Browser Is Completely Closed:** Run the zero-dependency background notifier on the laptop alongside the server:
   ```bash
   python manage.py run_notifier --email your-email@example.com
   ```
   *(Dispatches native Windows tray notifications, macOS `osascript` banners, or Linux `notify-send` alerts for unread tickets.)*

## Production Deployment (Docker & PaaS)

### Docker Compose (Recommended)

1. Copy `.env.example` to `.env` and set `DJANGO_SECRET_KEY`, `DB_PASSWORD`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS`:
   ```bash
   cp .env.example .env
   ```
2. Build and launch PostgreSQL + Gunicorn + WhiteNoise:
   ```bash
   docker compose up --build -d
   ```
3. Verify health check:
   ```bash
   curl http://localhost:8000/health/
   ```

### PaaS (Render / Railway / Fly.io)
- Uses `Procfile` (`migrate` release command + `gunicorn config.wsgi:application`) and `whitenoise` for compressed static asset serving.

## Author

**Yahiya Shaikh**

GitHub: [skyahiya-16](https://github.com/skyahiya-16)

---

*ServiceDesk – Simplifying IT Support and Ticket Management.*