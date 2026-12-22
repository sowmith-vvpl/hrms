# HRMS (VV PeopleOS)

HR portal for Vaibhav Vyapaar: recruitment, interviews, daily HR reports, employee directory, letters and role-based access.

- **Backend:** FastAPI, SQLAlchemy, MySQL, ReportLab (PDF letters)
- **Frontend:** React 18, Vite, Tailwind CSS

## Modules

| Module | State |
| --- | --- |
| System Administration (users, roles & permissions, departments, teams, audit logs) | Live |
| Recruitment & Walk-Ins | Live |
| Interview Evaluation (rounds, allocation, final HR decision) | Live |
| Daily HR Reports (view and Excel export) | Live |
| Employee Directory (company and personal details, CTC for permitted roles) | Live |
| Letters (internship letter PDF; more letter types are added as templates) | Live |
| Resignations, notice period and the Exit Interview (fill on screen, print as PDF) | Live |
| Organization Tree (Dashboard; photos in S3 or local uploads) | Live |
| Attendance & Leave | Prototype screens, sample data |
| Assets & Exit Clearance | Prototype screens, sample data |
| Communication & Onboarding | Prototype screens, sample data |
| Executive Dashboard | Prototype screens, sample data |

## First-time setup

Requires Python 3, Node 20.19 or newer, and a running MySQL server.

1. **Backend settings.** Copy `backend/.env.example` to `backend/.env` and fill in the real values (database, `SECRET_KEY`, host and CORS settings). `backend/.env` is never committed.
2. **Install:**
   ```powershell
   cd backend
   pip install -r requirements.txt
   cd ..\frontend
   npm install
   ```
3. **Create the database and tables.** Run these from `backend/`, in this order. They can be run again safely.
   ```powershell
   python create_database.py
   python setup_rbac_database.py
   python migrate_departments.py
   python migrate_teams.py
   python migrate_employee_id.py
   python migrate_audit_logs.py
   python migrate_candidates.py
   python migrate_interview_flow.py
   python migrate_reports_indexes.py
   python migrate_employee_directory.py
   python migrate_employee_exits.py
   python migrate_relieving_letters.py
   python migrate_org_tree.py
   python migrate_org_directory_link.py
   python migrate_teams_link.py
   python migrate_department_leads.py
   ```
4. **Create the first administrator.** `python create_admin_user.py` reads `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_FULL_NAME`, `ADMIN_ROLE` from the environment, or asks for them.

## Running

**Development** (two terminals):

```powershell
cd backend ; python main.py        # API, host and port come from backend/.env
cd frontend ; npm run dev          # opens on the Vite port; /api is proxied to the backend
```

**Production / one server:** build the frontend once and let the backend serve it on the same origin.

```powershell
cd frontend ; npm run build
cd ..\backend ; python main.py
```

After changing roles or permissions in the database directly (for example by running a migration), restart the backend. Permissions are cached for 10 minutes.

## Access control

Every screen and API call is checked against the signed-in user's role. Roles hold a view / create / edit / delete choice for each module, set in **Administration → Roles & Permissions**. There is no automatic admin bypass: a role only gets what it has been given.

Special permissions sit in the same screen:

- **Interview Rounds:** see all candidates, allocate rounds, take interviews, give the final HR decision.
- **Employee Directory:** *See and change salary (CTC)*, *Generate letters*, *Record resignations & notice period* and *Run exit interviews*. All four start switched on only for the role named exactly `Admin`.

Every change made through the API is recorded in the audit log. Private values (salary, phone numbers, letter amounts and similar) are never stored in it, only the fact that they were provided or changed.

## Candidate resumes

On *Log Walk-In Candidate* (and later on the candidate's sheet) HR can **upload a file** (PDF, or JPEG / PNG / WebP) or **take a photo** of the paper resume with the phone camera. Up to 5 MB; photos are straightened and shrunk to a readable JPEG. The file goes to the S3 bucket when `AWS_*` keys are set in `backend/.env`, otherwise to `backend/uploads/resumes/`; MySQL keeps only the object key (`candidates.resume_file`).

A resume is never public. **View** (on the sheet) and *View resume* (in the candidate drawer) fetch it through the login, so it can be opened by anyone allowed to see that candidate: HR, the interviewer it is allocated to, and final-HR. Only HR (see all candidates + recruitment create or edit) can upload, replace or remove it, and each of those is written to the audit log. A new walk-in is saved first and its resume attached right after, so if only the upload fails the walk-in is kept and HR is told to attach the file again.

The AWS user needs `s3:PutObject` and `s3:GetObject` on the bucket, and `s3:DeleteObject` so that replaced or removed resumes are really deleted from S3.

## Letters

Letters are PDFs drawn from a template, with the company letterhead as the background.

- Templates are JSON files in `backend/app/letters/templates/`. The letterhead image is in `backend/app/letters/assets/`.
- The person generating a letter always chooses the letter date, and it is printed at the top.
- Each generated letter is saved with the name of the user who made it, so it can be reprinted exactly.
- **Font:** the original letters use Aptos, and the letter is laid out to match them exactly, down to the line breaks. The two font files (`Aptos.ttf`, `Aptos-Bold.ttf`) are kept in `backend/app/letters/fonts/` and travel with the project, so a server needs no extra step. The backend also finds Aptos by itself if it is installed on the machine or in the cache Microsoft 365 keeps. If the files are ever missing, `python install_letter_fonts.py` on a PC with Microsoft 365 restores them; without Aptos the closest installed font is used and the screen says so. Keep this repository private: Aptos is licensed to your Microsoft 365 subscription.
- **The relieving letter** (`relieving`) is the company's original letter, identical for everybody: only the date, name, ID, designation and dates change. It is set in Calibri, like the original, and its two files (`Calibri.ttf`, `Calibri-Bold.ttf`) are kept in `backend/app/letters/fonts/` for the same reason (and the same licence note applies). Each letter type names its own font.
- **Automatic relieving letter:** on a resignation's last working day (or the first time anyone opens the directory after it) the letter is prepared once, dated the last working day, from the directory record. It is never prepared for a resignation that was revoked before that day. Characters a letter cannot print are dropped from the name and designation, and over-long values are shortened, so the letter is never refused. It appears on the person's profile under *Resignation & notice* and in their letters ("by System (automatic)"), and the audit log records that it was prepared. There is no background job: it is prepared when the directory is next opened, and always before anyone can look for it.
- The template engine also supports right-aligned lines, images (the signature), non-justified paragraphs and non-breaking dates, which the relieving letter uses.

## Resignations and the Exit Interview

How it follows the office process:

1. **Resignation.** A person tells HR. HR opens the employee, chooses *Record resignation*, and enters the day they informed HR plus either a notice period in days or the last working day (there is no default period). The person shows as *Serving notice* with the days left, and under the *Serving notice* tab. Dates can be changed, or the resignation withdrawn, until the exit interview is started.
2. **Last working day.** The exit interview opens on that day (and stays open afterwards). HR taps *Start exit interview*, which opens a full-screen form with no menus, and hands the tablet or laptop to the employee. Answers save as they go (step by step) and a page reload returns to the same form.
3. **Hand-back.** After the employee taps *Hand back*, the form is locked: the server stops sending the answers until HR types their own password. HR then sees what was written, can correct the reason for separation, adds HR comments and *Eligible for rehire*, and finalises.
4. **Print.** The filled form is drawn as a PDF that matches the company's Exit Interview document (3 pages for normal answers; boxes grow for long ones). HR prints it for the employee's signature. The finished form stays on the employee's profile and can be opened and printed again; reopening needs the *Record resignations* permission and HR's password again.
5. **Revoking.** If the person changes their mind, HR clicks *Revoke resignation* any time up to the last working day, even after the exit interview has started. An interview already started is kept in the database but can no longer be changed, and is listed under *Earlier exit interviews* on the profile. If they have already left, *Continue working here* (or *Working here again*) brings them back; the old resignation stays as history. A new resignation can be recorded later.
6. **After the last day** the resignation closes itself and the person is marked as no longer working here; their experience stops at the last working day.

What the employee and HR write is never put in lists or in the audit trail, only that something was saved, handed back, unlocked, finalised or printed. Wrong HR passwords are counted: five wrong tries lock that form for ten minutes.

- **Font:** the form is set in Verdana, like the original. `Verdana.ttf` and `Verdana-Bold.ttf` are kept in `backend/app/exit_interview/fonts/` and travel with the project. Keep this repository private: Verdana is licensed by Microsoft. If the files are missing the closest installed font is used and the screen says so.
- **Characters:** the printed form can only show characters the font has; anything else is refused with a clear message.
- **Limit of the hand-over lock:** it keeps the employee away from other employees' data on the screen, and the server withholds the answers until HR's password is typed. It is not a defence against someone who already controls HR's signed-in session.
- A portal login the person may have is not disabled automatically when they leave; HR does that in Administration.

## Organization Tree

Opened from the Dashboard. It is the company reporting line, separate from the Employee Directory.

- **Shape:** CEO → Executive → Manager → Team (with a Team Lead) → Members. Every team has a named team lead; opening a team shows the lead first, then the members.
- **Permissions** (`organizationTree`): *view* only browses; *create* / *edit* / *delete* show Add, Edit and Delete. View-only roles never see those buttons, and the API refuses the actions.
- **Same people as the Employee Directory.** Nobody is typed into the tree. *Add* offers only people who are in the Employee Directory, still work here, have an active department from Manage Departments, and are not already on the tree. Name, phone and department come from the directory and cannot be edited on the tree (change them in the directory and the tree follows); only the title, team name and photo are set on the tree. People entered on the tree before this rule stay (shown "Not in directory") until they are added to the directory and re-added.
- **Two-way connection with the directory.** The tree decides who someone reports to: adding or moving a person on the tree (*Edit → Reports to*) writes it into their directory "Reports to", which is then read-only there. The directory shows whether each person is on the tree and under whom. A person who leaves (resignation ended, absconded, deactivated) drops off the tree on its own and comes back if reactivated; if people still report to them they stay, marked *Left the company*, until those people are moved.
- **Departments.** *Manage Departments → View people* lists everyone in a department from both modules (and who is on the tree). A department with people still working in it cannot be deactivated; move them first.
- **The tree builds itself.** Creating a department in Manage Departments asks for its **team lead** (from the Employee Directory) and **who the lead reports to** (the CEO or an executive such as the COO or CTO). That is enough: the team is created in Team Management, the lead is placed under that executive, and everyone in the Employee Directory whose department is this one appears under the lead (new directory people and reactivated people too). Under the COO is Operations, everyone else is Tech, so the department's unit follows from the choice. Changing a department's lead or "reports to" moves the tree to match. Nobody is added to, moved in or deleted from the tree by hand, except C-level people (CEO / executives), who are added from the directory. What can be edited on the tree is a person's name, phone, title and photo (name and phone are saved in the Employee Directory too).
- **Moves and leavers.** Moving someone to another department in the Employee Directory needs no questions: they leave their old team and join the new department's team (as its team lead if it has none). If they led the old team, the most senior person left there takes over. When a **team lead is removed** (Absconded), the screen asks right there who the next team lead is (the most senior person is suggested); the team and its people stay. If a lead leaves any other way (a resignation that ends), the same most-senior person takes over by themselves. If an executive leaves, their departments report to the CEO until another person with the same title is added.
- **One person, more than one place.** A person can lead several teams (or be a manager and also lead a team): after their first place, they can be added again only as the *team lead* of another team. Their directory "Reports to" follows their main place (the highest level).
- **Teams.** A team lead on the tree runs a team created in **Team Management** (the same way departments come from Manage Departments): *Add team* offers only active teams in the lead's own department that have no lead on the tree yet. The team name, and the lead's department, then follow Team Management; a team cannot be renamed on the tree, changed to another department, deactivated or deleted while it has a lead on the tree. Team Management shows the tree's lead and people for each team (*Members*). A team's lead there is optional: when the tree's team lead also has a portal login (same Employee ID) they become the team's lead automatically.
- **Operations / Tech.** Everything under the COO is Operations, everything else is Tech. A department's unit follows the people placed in it on the tree, and so do the directory records in it. Departments are only ever created in Manage Departments.
- **Photos:** every person can have a photo when the role may edit. Files go to AWS S3 when `AWS_*` keys are set in `backend/.env`; otherwise they are kept under `backend/uploads/` (or `UPLOAD_DIR`). MySQL stores only the object key; the API returns a short-lived display URL (signed S3, or an authenticated local stream). JPEG / PNG / WebP, at most 2 MB.

## Project layout

```
backend/
  main.py                  app start-up, middleware, routers, serves frontend/dist
  app/
    api/routes/            auth, permissions, departments, teams, recruitment, reports,
                           employees, exits, letters, audit, org_hierarchy
    core/                  settings, database, security, RBAC, network/CORS guard, audit middleware
    models/  schemas/      database tables and request validation
    services/              business logic (permissions, audit, directory, reports, recruitment)
    letters/               template engine, fonts, templates, letterhead
    exit_interview/        the exit interview form definition, fonts, PDF drawing
  migrate_*.py             one-time table / permission setup (safe to repeat)
frontend/
  src/screens/             one file or folder per module (Administration, Ats, EvalForm, Reports,
                           People, directory/, TeamManagement, Communication, Dashboard)
  src/services/api.js      the only place that talks to the backend
  src/hooks/  utils/       shared logic
scripts/
  check_deployment_ready.py   scans for hardcoded hosts, secrets and unsafe settings
```

## Before deploying

```powershell
python scripts/check_deployment_ready.py
```

It must pass. For production set `ENVIRONMENT=production`, a long random `SECRET_KEY`, and explicit `ALLOWED_HOSTS` and `CORS_ORIGINS` (wildcards are for local development only). Details for every setting are in `backend/.env.example`.
