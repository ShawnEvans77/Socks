# Socks

A timesheet generator for Brooklyn College part-time workers. Use it from the command line or from a local web app in your browser.

![Socks web app home page](docs/screenshots/home.png)

## Setup
```sh
git clone https://github.com/ShawnEvans77/Socks
cd Socks
pip install -r requirements.txt
```

Run every command from the `Socks` folder. Both versions share the same database and the same `timesheets` folder.

The first time you run either version, Socks creates `resources/database/socks.db` from `starter.db`, which comes with the 2026-27 pay periods and days off but no employees. Add yourself on the **Employees** page or with `py -m crud.crud`. Your `socks.db` and your timesheets stay on your computer and are never committed.

## Run the web app
```sh
py -m web
```
Your browser opens to http://127.0.0.1:5050/.

- Press `Ctrl+C` in the terminal to stop it.
- `py -m web --port 5051` uses a different port. `--no-browser` skips opening the browser.
- It only listens on this computer. There is no login, so don't expose it to a network.

### Make a timesheet
1. On the home page, click your name. The current pay period and its due date are at the top.
2. The whole pay period opens already filled in with your saved schedule. If you worked your usual hours, press **Make timesheet** and you are done.

![Timesheet page with a normal schedule](docs/screenshots/timesheet.png)

If something was different, change only those days. They turn gold.
- **Type the hours.** `9-5`, `930-12`, `1pm to 4pm` and `noon-4` all work. Use a comma for a split day: `12-2, 2:15-5:15`. The bar updates as you type. Enter moves to the next day.
- **Or use the bar.** Drag on an empty day to draw a shift, drag a bar to move it, or drag its edge to resize it. It snaps to 15 minutes.
- **Didn't work** takes a day off the timesheet. **Reset** puts the scheduled hours back.

![Timesheet page with changes](docs/screenshots/timesheet-changes.png)

You get your total hours, hours per week, the due date and the pay date, plus the PDF to download or open.

![Timesheet ready page](docs/screenshots/result.png)

Saved timesheets are listed on the home page, where you can open, download or delete them.

### Employees, pay periods and days off
These pages replace the CRUD menu.

- **Employees**: add an employee, or edit their EMPLID, budget, hourly pay rate and weekly schedule. Hours are entered the same way as on a timesheet, and **Copy** repeats one day's hours on other days.
- **Pay periods**: add, edit or delete pay periods. The next number and dates are filled in for you, and the end date is always the last of 14 days.
- **Days off**: a calendar of holidays and other days when nobody is paid for scheduled hours. Click a day to add it, or click a day off to remove it.

![Weekly schedule editor](docs/screenshots/schedule.png)

![Employees page](docs/screenshots/employees.png)

![Pay periods page](docs/screenshots/pay-periods.png)

![Days off calendar](docs/screenshots/days-off.png)

#### Pay period backup
`resources/database/starter.db` holds the standard pay periods (#4 to #26, 04/05/2026 to 02/20/2027). If pay periods get deleted by accident, a **Restore** button appears on the pay periods page and puts the missing ones back. It never changes pay periods you already have. Deleting a whole year sits at the bottom of the page and asks you to tick a box and confirm first.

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

  ✔  Saved  →  Evans_Timesheet_19.pdf
  ℹ  Timesheet is due on 11/16/2026. You will be paid on 12/10/2026.
  ──────────────────────────────────────────────────
  Thanks for using Socks, Shawn!
  ──────────────────────────────────────────────────
```

### Recording changes
Answer `y` to record missed days, missed split shifts and extra days. Dates are typed the way they're listed, such as `11/02`. Separate several with spaces.

```text
  ──────────────────────────────────────────────────
  [3/3]  Work Days
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Any notable changes to account for this week?: y
  (y / n)
  ▶ Did you miss any days this pay period?: y

  Available days:
  11/01 | 11/02 | 11/03 | 11/04 | 11/05 | 11/06 | 11/07 | 11/08 | 11/09 | 11/10 | 11/11 | 11/12 | 11/13 | 11/14

  ▶ Missed days (space-separated): 11/02
  ✔  1 missed day(s) recorded: 11/02
  (y / n)
  ▶ Did you miss your split schedule?: n
  ℹ  No split shifts missed.
  (y / n)
  ▶ Did you work an extra day or days this pay period?: y

  Dates in this pay period:
  11/01 | 11/02 | 11/03 | 11/04 | 11/05 | 11/06 | 11/07 | 11/08 | 11/09 | 11/10 | 11/11 | 11/12 | 11/13 | 11/14

  ▶ Extra work dates (space-separated): 11/07
  (y / n)
  ▶ Was the extra work on 11/07 a split schedule?: n
  (12-hour time, such as 9AM, 2:15PM, or 2:15 PM)
  ▶ start time for 11/07: 10AM
  (12-hour time, such as 9AM, 2:15PM, or 2:15 PM)
  ▶ end time for 11/07: 12PM
  ✔  Recorded extra work for 1 date(s).
```

- Type `b` at any prompt to go back a step, or `exit()` to quit.
- If an employee has no EMPLID saved yet, the app asks for it once and saves it. The web app does the same.
- If today isn't inside a saved pay period, answer `n` to auto-detect and type the pay period number.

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
  ║   DELETE                                   ║
  ║  13  Delete Pay Period(s)                  ║
  ║  14  Delete Invalid Date(s)                ║
  ╠════════════════════════════════════════════╣
  ║   m  Show menu                             ║
  ╚════════════════════════════════════════════╝
```

## Notes
- Data is stored in `resources/database/socks.db`, which git ignores. Delete it to start over from `starter.db`.
- The main app asks about schedule changes once. Answering `n` uses the saved schedule without asking about missed or extra days.
- Answering `y` lets employees record missed days, missed split intervals, and extra workdays.
- Changes are only for the timesheet being made. They never change the saved schedule.
- CRUD and the web app can add employees with required EMPLIDs, budgets, hourly pay rates, and seven-day schedules, including split shifts.
- Employees can have split shifts. Generated PDFs are flattened and include the EMPLID, Prepared by name, checked CA box, and department number `885-<budget>`.
- Existing employees default to budget `54`, producing department number `885-54`.
- Each employee has their own hourly pay rate, printed on their timesheet. Employees saved before pay rates existed start at `$19.12`; change it on the employees tab or with CRUD option 12.
- Shifts are checked everywhere they're entered: a shift can't end before it starts or at the same time it starts, and a split day's two shifts can't overlap or run back to back with no break. Split shifts can be typed in either order. Saved schedules are checked again each time a timesheet is made.
- Days off (invalid dates) are left off every timesheet, unless you record extra hours worked on that day.
- Timesheets are saved in `timesheets` as `<Last>_Timesheet_<period>.pdf`.

## Tests
```sh
py -m unittest
```

## Motivation
Filling out timesheets and remembering pay period dates was tough, so I built Socks to make it easier.
