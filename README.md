# Socks

A timesheet generator for Brooklyn College part-time workers. Use it as a Windows app, in your browser, or from the command line.

![The Socks start page](docs/screenshots/home.png)

## Download
On Windows 10 or 11, get **SocksSetup.exe** from the [latest release](https://github.com/ShawnEvans77/Socks/releases/latest) and open it. You don't need Python. Your timesheets are saved in **Documents > Socks Timesheets**.

To run Socks from the code instead, follow the steps below. That copy keeps its own separate data.

## Setup
```sh
git clone https://github.com/ShawnEvans77/Socks
cd Socks
pip install -r requirements.txt
```

Run every command from the `Socks` folder. The web app and the command line app do the same things, make the same PDF, and share the same database and `timesheets` folder.

The first time you run either one, Socks creates `resources/database/socks.db` from `starter.db`, which comes with the 2026-27 pay periods and days off but no employees. Add yourself on the **Employees** page or with `py -m crud.crud`. Your `socks.db` and your timesheets stay on your computer and are never committed.

## Run the web app
```sh
py -m web
```
Your browser opens to http://127.0.0.1:5050/.

- Press `Ctrl+C` in the terminal to stop it.
- `py -m web --port 5051` uses a different port. `--no-browser` skips opening the browser.
- You only need Python for this. The pages come already built in `web/dist`.
- It only listens on this computer. There is no login, so don't expose it to a network.

### Make a timesheet
1. Press **start**, then pick your name. If the last pay period's timesheet is still due, a gold bar offers to make that one.
2. Check the pay period. To use another one, press **Change pay period** and type its number or any date in it, or pick from the list that drops down. If your EMPLID isn't saved yet, the app asks for it once.
3. Answer **Did anything change?** If you worked your usual hours, press **no** and your timesheet is made.

![Picking whose timesheet to make](docs/screenshots/start.png)

![The question "Did anything change?"](docs/screenshots/timesheet.png)

If something did change, press **yes** and click the days that were different. Only those days ask you anything.
- **A day you usually work:** press **Missed it** or **Different hours**. On a split day you can also mark just one of the two shifts as missed.
- **A day you are usually off:** type the start and end time.

Type times the short way. `9` and `5` become `9 AM` and `5 PM`, and `930`, `2:15p`, `14:00` and `noon` work too. The total updates as you go. The **✕** on a row closes the second shift if there is one, and otherwise puts that day back to normal.

![Picking the days that were different](docs/screenshots/timesheet-changes.png)

You get your total hours, hours per week, the due date, the pay date and a list of what changed, plus the PDF to download or open. **Change something** goes back with your answers still filled in.

![Timesheet ready page](docs/screenshots/result.png)

The **timesheets** page lists every saved timesheet by pay period, where you can open, download or delete them.

![The list of saved timesheets](docs/screenshots/timesheets.png)

### Employees, pay periods and days off
These pages replace the CRUD menu.

- **Employees**: add an employee, or edit their EMPLID, hourly pay, department and weekly schedule, all on one page. Click the days they work and type the hours. **Same for** copies one day's hours to the days that are still empty.
- **Pay periods**: add, edit or delete pay periods. The next number and dates are filled in for you, and the end date is always the last of 14 days.
- **Days off**: a calendar of holidays and other days when nobody is paid for scheduled hours. Click a day to add it, or click a day off to remove it.

![Weekly schedule editor](docs/screenshots/schedule.png)

![Employees page](docs/screenshots/employees.png)

![Pay periods page](docs/screenshots/pay-periods.png)

![Days off calendar](docs/screenshots/days-off.png)

#### Backup
`resources/database/starter.db` holds the standard pay periods (#4 to #26, 04/05/2026 to 02/20/2027) and the 13 standard days off. If any get deleted by accident, a **Restore** button appears at the bottom of the Pay periods or Days off page and puts the missing ones back. It never changes the ones you already have. In the terminal, use CRUD options 16 and 17. Deleting a whole year is in the same place and asks you to confirm first.

## Run the command line app
```sh
py -m app.main
```

### Main app
Answer `n` to the last question to use your saved schedule.

```text
  ███████╗  ██████╗  ██████╗██╗  ██╗███████╗
  ██╔════╝ ██╔═══██╗██╔════╝██║ ██╔╝██╔════╝
  ███████╗ ██║   ██║██║     █████╔╝ ███████╗
  ╚════██║ ██║   ██║██║     ██╔═██╗ ╚════██║
  ███████║ ╚██████╔╝╚██████╗██║  ██╗███████║
  ╚══════╝  ╚═════╝  ╚═════╝╚═╝  ╚═╝╚══════╝

  ══════════════════════════════════════════════════
  [exit()] at any prompt to quit. [b] to go back
  ══════════════════════════════════════════════════

  ──────────────────────────────────────────────────
  [1/3]  Employee
  ──────────────────────────────────────────────────

  ▶ First name: shawn
  ▶ Last name: evans
  ✔  Welcome, Shawn Evans!
  ℹ  Using the EMPLID saved for this employee.

  ──────────────────────────────────────────────────
  [2/3]  Pay Period
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Auto-detect current pay period?: y
  ℹ  Detected pay period 19  11/01  →  11/14

  ──────────────────────────────────────────────────
  [3/3]  Work Days
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Any notable changes to account for this week?: n
  ℹ  No schedule changes. Using the saved schedule.

  ══════════════════════════════════════════════════
  Generating timesheet...
  ══════════════════════════════════════════════════

  ✔  30 hours  (week 1: 15, week 2: 15)
  ✔  Saved  →  Evans_Timesheet_19.pdf
  ℹ  Timesheet is due on 11/16/2026. You will be paid on 12/10/2026.
  ──────────────────────────────────────────────────
  Thanks for using Socks, Shawn!
  ──────────────────────────────────────────────────
```

### Recording changes
Answer `y` to record missed days, missed split shifts, and extra days or different hours. Dates are typed the way they're listed, such as `11/02`. Separate several with spaces. Times can be typed the same short ways as in the web app.

```text
  ──────────────────────────────────────────────────
  [3/3]  Work Days
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Any notable changes to account for this week?: y
  (y / n)
  ▶ Did you miss any days this pay period?: y

  Days you were scheduled:
  11/02 | 11/03 | 11/04 | 11/05 | 11/09 | 11/10 | 11/11 | 11/12

  ▶ Missed days (space-separated): 11/02
  ✔  1 missed day(s) recorded: 11/02
  (y / n)
  ▶ Did you miss your split schedule?: n
  ℹ  No split shifts missed.
  (y / n)
  ▶ Did you work an extra day, or different hours on any day?: y

  Dates in this pay period:
  11/01 | 11/02 | 11/03 | 11/04 | 11/05 | 11/06 | 11/07 | 11/08 | 11/09 | 11/10 | 11/11 | 11/12 | 11/13 | 11/14

  ▶ Dates with extra or different hours (space-separated): 11/07
  (y / n)
  ▶ Was 11/07 a split schedule?: n
  (such as 9, 930, 2:15p or noon)
  ▶ start time for 11/07: 10
  (such as 9, 930, 2:15p or noon)
  ▶ end time for 11/07: 12
  ✔  11/07: 10 AM to 12 PM, 2 hours
  ✔  Recorded extra work for 1 date(s).
```

- Type `b` at any prompt to go back a step, or `exit()` to quit.
- If an employee has no EMPLID saved yet, the app asks for it once and saves it. The web app does the same.
- If today isn't inside a saved pay period, or you want a different one, answer `n` to auto-detect. Socks lists every pay period, and you type its number or any date in it, such as `12/3`.
- At the end you see your total hours, the hours per week and what changed, like the web app's result page.

## CRUD
```sh
py -m crud.crud
```

```text
  ╔════════════════════════════════════════════╗
  ║  SOCKS CRUD INTERFACE                      ║
  ║ [b] back  [q] quit here  [exit()] quit all ║
  ╠════════════════════════════════════════════╣
  ║   CREATE                                   ║
  ║   1  New Pay Period                        ║
  ║   2  New Invalid Date                      ║
  ║   3  New Employee                          ║
  ║   READ                                     ║
  ║   4  View Pay Period Schedule              ║
  ║   5  View Invalid Dates                    ║
  ║   6  View Employee Details & Pay Rates     ║
  ║   7  View Employee Schedules               ║
  ║   UPDATE                                   ║
  ║   8  Update Pay Period                     ║
  ║   9  Update Invalid Date                   ║
  ║  10  Update Employee Schedule              ║
  ║  11  Update Employee Budget                ║
  ║  12  Update Employee Pay Rate              ║
  ║  13  Update Employee EMPLID                ║
  ║   DELETE                                   ║
  ║  14  Delete Pay Period(s)                  ║
  ║  15  Delete Invalid Date(s)                ║
  ║   RESTORE                                  ║
  ║  16  Restore Missing Pay Periods           ║
  ║  17  Restore Missing Invalid Dates         ║
  ║   TIMESHEETS                               ║
  ║  18  View Saved Timesheets                 ║
  ║  19  Delete Saved Timesheet                ║
  ╠════════════════════════════════════════════╣
  ║   m  Show menu                             ║
  ╚════════════════════════════════════════════╝
```

Invalid dates are the days off in the web app. Where a prompt says `Enter for ...`, press Enter to take that value.

## Notes
- Data is stored in `resources/database/socks.db`, which git ignores. Delete it to start over from `starter.db`.
- The main app asks about schedule changes once. Answering `n` uses the saved schedule without asking about missed or extra days.
- Answering `y` lets employees record missed days, missed split intervals, and extra workdays.
- Changes are only for the timesheet being made. They never change the saved schedule.
- CRUD and the web app can add employees with required EMPLIDs, budgets, hourly pay rates, and seven-day schedules, including split shifts.
- Employees can have split shifts. Generated PDFs are flattened and include the EMPLID, Prepared by name, checked CA box, and department number `885-<budget>`.
- Existing employees default to budget `54`, producing department number `885-54`.
- Each employee has their own hourly pay rate, printed on their timesheet. Employees saved before pay rates existed start at `$19.12`; change it on the Employees page or with CRUD option 12.
- Shifts are checked everywhere they're entered: a shift can't end before it starts or at the same time it starts, and a split day's two shifts can't overlap or run back to back with no break. Split shifts can be typed in either order. Saved schedules are checked again each time a timesheet is made.
- Days off (invalid dates) are left off every timesheet, unless you record extra hours worked on that day.
- Timesheets are saved in `timesheets` as `<Last>_Timesheet_<period>.pdf`.

## Changing the web app's design
Flask does the work and serves the data. The pages are a React and TypeScript app in `frontend`. You need [Node.js](https://nodejs.org) only if you want to change them.

```sh
cd frontend
npm install
npm run dev
```
Keep `py -m web` running in another terminal. `npm run dev` gives you an address that updates as you edit. When you are done, `npm run build` puts the finished pages in `web/dist`, which is what `py -m web` shows.

## Tests
```sh
py -m unittest
```
To test how the web app reads typed times, run `npm test` in `frontend`.

## Motivation
Filling out timesheets and remembering pay period dates was tough, so I built Socks to make it easier.
