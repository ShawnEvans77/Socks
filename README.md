# Socks

Socks fills in the Brooklyn College timesheet PDF for part-time workers. You save your weekly schedule once, and after that a timesheet takes a couple of clicks.

You can use it as a Windows app or from the command line. Both programs make the same PDF and share the same data.

![The Socks start page](docs/screenshots/home.png)

## Install

You need Windows 10 or 11. You don't need Python or an administrator password.

The easiest way to get Socks is from its website, [socks-download.vercel.app](https://socks-download.vercel.app/).

![The Socks download website](docs/screenshots/download-site.png)

1. Open [socks-download.vercel.app](https://socks-download.vercel.app/) and press **Download for Windows**.
2. Open **SocksSetup.exe** when it finishes downloading.
3. If Windows shows a blue "Windows protected your PC" box, press **More info**, then **Run anyway**. Windows shows the box because Socks doesn't have a paid certificate.
4. Press **Install**, then **Finish**, and Socks opens.

You now have two programs in your Start menu:

| Program | What it is |
| --- | --- |
| **Socks** | The app in its own window |
| **Socks Command Line** | The same app in a terminal |

If you don't want an installer, open the website's [download page](https://socks-download.vercel.app/download), pick **Portable folder** and download **Socks.zip**. Unzip the whole folder, then open `Socks.exe` or `SocksCmd.exe` inside it.

You can also get both files from GitHub. Open the [latest release](https://github.com/ShawnEvans77/Socks/releases/latest) and download **SocksSetup.exe** or **Socks.zip** under **Assets**. The website gives you the same files.

Socks updates itself after this. See [Updates](#updates).

To remove Socks, open **Settings > Apps** in Windows, find Socks and uninstall it. Your data and timesheets stay on your computer until you delete them.

### Where your files are

| What | Where |
| --- | --- |
| Timesheets | `Documents\Socks Timesheets` |
| Employees, pay periods and days off | `%LOCALAPPDATA%\Socks\socks.db` |

Everything stays on your computer. Socks comes with pay periods and days off, and it comes with no employees.

## Use the app

### Add yourself

The first time you press **start**, Socks welcomes you. Press **add employee** there, or open **employees** and press **Add employee**.

![The welcome screen, with the add employee button](docs/screenshots/welcome.png)

Type your name, EMPLID, hourly pay, department, department number and extension. Then click the days you work, and type your hours.

You can type times the short way. For example, `9` and `5` become `9 AM` and `5 PM`, and `930`, `2:15p`, `14:00` and `noon` also work. Press **Second shift** if you work two shifts in one day.

![Adding a weekly schedule](docs/screenshots/schedule.png)

### Make a timesheet

1. Press **start**, then pick your name. If the last pay period's timesheet can still be handed in on time, Socks reminds you here. Press **Make that one** to make it.

   ![Picking whose timesheet to make](docs/screenshots/start.png)

2. Check the pay period. Socks picks the current one. Press **Change pay period** to use a different one.
3. Answer **Did anything change?** If you worked your usual hours, press **no** and your timesheet is made.

   ![The question "Did anything change?"](docs/screenshots/timesheet.png)

4. If something changed, press **yes** and click the days that were different.
   - For a day you usually work, press **Missed it** or **Different hours**. If you work two shifts that day, you can also mark only one of them as missed.
   - For a day you are usually off, type the hours you worked.

   ![Picking the days that were different](docs/screenshots/timesheet-changes.png)

5. Press **Make my timesheet**. The next page shows the timesheet, your hours for each week, when it is due and when you get paid. Press **Download PDF** or **Open PDF** to get the file.

   ![The finished timesheet](docs/screenshots/result.png)

If you made a mistake, press **Change something** to go back to your answers. Press **Make another** to start a new timesheet.

Changes only apply to the timesheet you are making. Your saved schedule stays the same.

### The other pages

**timesheets** lists every timesheet you saved. You can open, download or delete each one.

![The list of saved timesheets](docs/screenshots/timesheets.png)

**employees** lists everyone saved in Socks. Click a person to change their details or delete them.

![The employees page](docs/screenshots/employees.png)

**pay periods** lists each period with its due date and payday. Socks comes with #22 of 2026 to #4 of 2027, which run from December 13, 2026 to April 17, 2027. When you add a new one, Socks fills in the next number and dates for you. Press **Edit** to change or delete a period. The buttons at the bottom delete a whole year at once.

![The pay periods page](docs/screenshots/pay-periods.png)

**days off** is a calendar of days the college is closed. Socks already comes with the college's closed days as days off, so you don't have to add those. If your office is closed on another day, add it here before you make that pay period's timesheet, so Socks knows not to count it. Click a day to add or remove it. Scheduled hours on a day off are left off the timesheet, unless you record that you worked that day.

![The days off calendar](docs/screenshots/days-off.png)

If you delete a standard pay period or day off by accident, a **Restore** button appears at the bottom of that page.

### Updates

When a new version is out, a gold **update** button appears in the header. Press it, and Socks downloads the new version, installs it and opens again. Finish the timesheet you are making first. Your employees, pay periods and timesheets stay.

The gear next to it shows your version, the latest release and what's new in it. Press **Check for updates** to ask again right away.

![The gear, with a new version ready](docs/screenshots/gear.png)

Socks only looks for updates when it starts and when you press the gear's button. Without internet, it works as usual and shows no update button. You can also download the new `SocksSetup.exe` from [socks-download.vercel.app](https://socks-download.vercel.app/) or the [latest release](https://github.com/ShawnEvans77/Socks/releases/latest) and open it.

New pay periods and days off that come with an update are not added on their own. Open the **pay periods** and **days off** pages, and if there is a **Restore** button at the bottom, press it to add them.

### Dark mode

Press the moon at the top right to switch to dark colors, and the sun to switch back. Socks remembers your choice. Until you press it, Socks uses the same setting as your computer.

![The employees page in dark mode](docs/screenshots/dark.png)

### The Socks window

The window remembers its size, and whether it was maximized. Opening Socks again brings the open window forward instead of opening a second one. **Open PDF** opens the timesheet in your computer's PDF program.

## Use the command line program

Open **Socks Command Line** from the Start menu. It shows this menu:

```text
  ══════════════════════════════════════════════════
  SOCKS  1.6.0
  ══════════════════════════════════════════════════
  1  Make a timesheet
  2  Employees, pay periods and days off
  3  Open my timesheets folder
  q  Quit

  ▶ Type a number and press Enter:
```

When a new version is out, the menu also shows `u  Update to` and the new number. Type `u` to update. Socks Command Line opens again when it is done.

The first time, type `2`, then `3`, to add yourself. After that, type `1` to make a timesheet.

While making a timesheet, you can type `b` to go back a step or `exit()` to quit.

### Make a timesheet

Type your name, choose the pay period, and answer whether anything changed. Answer `n` to use your saved schedule.

```text
  ──────────────────────────────────────────────────
  [1/3]  Employee
  ──────────────────────────────────────────────────

  ▶ First name: ada
  ▶ Last name: lovelace
  ✔  Welcome, Ada Lovelace!
  ℹ  Using the EMPLID saved for this employee.

  ──────────────────────────────────────────────────
  [2/3]  Pay Period
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Auto-detect current pay period?: n
   22  12/13/2026  →  12/26/2026
   23  12/27/2026  →  01/09/2027
   24  01/10/2027  →  01/23/2027
   25  01/24/2027  →  02/06/2027
   26  02/07/2027  →  02/20/2027
    1  02/21/2027  →  03/06/2027
    2  03/07/2027  →  03/20/2027
    3  03/21/2027  →  04/03/2027
    4  04/04/2027  →  04/17/2027

  (Its number, or any date in it such as 12/3)
  ▶ Pay period: 24
  ✔  Pay period 24 selected.

  ──────────────────────────────────────────────────
  [3/3]  Work Days
  ──────────────────────────────────────────────────

  (y / n)
  ▶ Did anything change this pay period?: n
  ℹ  No schedule changes. Using the saved schedule.

  ══════════════════════════════════════════════════
  Generating timesheet...
  ══════════════════════════════════════════════════

  ✔  34 hours  (week 1: 17, week 2: 17)
  ✔  Saved  →  Ada_Lovelace_Timesheet_24_2027.pdf
  ℹ  Timesheet is due on 01/25/2027. You will be paid on 02/18/2027.
```

Answer `y` to record missed days, missed shifts, and extra or different hours. Type dates the way they are listed, and put a space between them if there is more than one.

```text
  ▶ Did anything change this pay period?: y
  (y / n)
  ▶ Did you miss any days this pay period?: y

  Days you were scheduled:
  01/11 | 01/13 | 01/15 | 01/18 | 01/20 | 01/22

  ▶ Missed days (space-separated): 01/15
  ✔  1 missed day(s) recorded: 01/15
  (y / n)
  ▶ Did you miss one shift of a split day?: y

  Split shifts in this pay period:
  1. Mon 01/11  9AM - 12PM
  2. Mon 01/11  1PM - 5PM
  3. Mon 01/18  9AM - 12PM
  4. Mon 01/18  1PM - 5PM

  ▶ Number(s) of missed shifts (space-separated): 2
  ✔  1 missed split shift(s) recorded for this timesheet.
  (y / n)
  ▶ Did you work an extra day, or different hours on any day?: y

  Dates in this pay period:
  01/10 | 01/11 | 01/12 | 01/13 | 01/14 | 01/15 | 01/16 | 01/17 | 01/18 | 01/19 | 01/20 | 01/21 | 01/22 | 01/23

  ▶ Dates with extra or different hours (space-separated): 01/16
  (y / n)
  ▶ Did you work two shifts on 01/16?: n
  (such as 9, 930, 2:15p or noon)
  ▶ start time for 01/16: 10
  (such as 9, 930, 2:15p or noon)
  ▶ end time for 01/16: 2
  ✔  01/16: 10 AM to 2 PM, 4 hours
  ✔  Recorded extra work for 1 date(s).

  ══════════════════════════════════════════════════
  Generating timesheet...
  ══════════════════════════════════════════════════

  ✔  28 hours  (week 1: 11, week 2: 17)
  ✔  Saved  →  Ada_Lovelace_Timesheet_24_2027.pdf
  ℹ  Timesheet is due on 01/25/2027. You will be paid on 02/18/2027.
```

### Change employees, pay periods and days off

Type `2` in the start menu to open this menu. "Invalid dates" are the days off.

```text
  ╔════════════════════════════════════════════╗
  ║ 🧦  SOCKS CRUD INTERFACE                   ║
  ║ [b] back  [q] quit here  [exit()] quit all ║
  ╠════════════════════════════════════════════╣
  ║   CREATE                                   ║
  ║    1  New Pay Period                       ║
  ║    2  New Invalid Date                     ║
  ║    3  New Employee                         ║
  ╠════════════════════════════════════════════╣
  ║   READ                                     ║
  ║    4  View Pay Period Schedule             ║
  ║    5  View Invalid Dates                   ║
  ║    6  View Employee Details & Pay Rates    ║
  ║    7  View Employee Schedules              ║
  ╠════════════════════════════════════════════╣
  ║   UPDATE                                   ║
  ║    8  Update Pay Period                    ║
  ║    9  Update Invalid Date                  ║
  ║   10  Update Employee Schedule             ║
  ║   11  Update Employee Department           ║
  ║   12  Update Employee Dept Number          ║
  ║   13  Update Employee Extension            ║
  ║   14  Update Employee Pay Rate             ║
  ║   15  Update Employee EMPLID               ║
  ║   16  Rename Employee                      ║
  ╠════════════════════════════════════════════╣
  ║   DELETE                                   ║
  ║   17  Delete Pay Period(s)                 ║
  ║   18  Delete Invalid Date(s)               ║
  ║   19  Delete Employee                      ║
  ╠════════════════════════════════════════════╣
  ║   RESTORE                                  ║
  ║   20  Restore Missing Pay Periods          ║
  ║   21  Restore Missing Invalid Dates        ║
  ╠════════════════════════════════════════════╣
  ║   TIMESHEETS                               ║
  ║   22  View Saved Timesheets                ║
  ║   23  Delete Saved Timesheet               ║
  ╠════════════════════════════════════════════╣
  ║    m  Show menu                            ║
  ╚════════════════════════════════════════════╝
```

Where a prompt says `Enter for ...`, press Enter to use that value.

## Run it from the code

You need [Git](https://git-scm.com) and [Python](https://www.python.org/downloads/). Socks is tested with Python 3.14.

```sh
git clone https://github.com/ShawnEvans77/Socks
cd Socks
py -m pip install -r requirements.txt
```

Run every command from the `Socks` folder. If you don't have `py`, use `python` or `python3`.

| Command | What it opens |
| --- | --- |
| `py -m web` | The app in your browser, at http://127.0.0.1:5050 |
| `py -m app.menu` | The command line program and its start menu |
| `py -m app.main` | Only the questions that make a timesheet |
| `py -m crud.crud` | Only the menu for employees, pay periods and days off |
| `py -m desktop` | The app in its own window. Windows only, and it first needs `py -m pip install -r release/requirements.txt` |

Press `Ctrl+C` in the terminal to stop `py -m web`. Add `--port 5051` to use another port, or `--no-browser` to keep the browser closed. The app has no login and only accepts visits from your own computer, so don't put it on a network.

This copy keeps its own data, separate from the installed app. Employees, pay periods and days off are in `resources/database/socks.db`, and timesheets are in `timesheets`. Git ignores both, so your information is never committed. To start over, delete `socks.db`. To keep the data and timesheets somewhere else, set the `SOCKS_HOME` environment variable to a folder.

## What Socks checks

- A shift can't end before it starts, and two shifts on one day can't overlap or run back to back.
- A time it can't read says which field it is and what was typed, such as *End time "4pmm" isn't a time.* Every wrong field turns red at once, not just the first one.
- Pay period numbers go from 1 to 26, and a number can't be added twice.
- Every employee needs an EMPLID before a timesheet can be made. Socks asks for it if it's missing.
- Each employee has their own hourly pay, department, department number and extension, and all of them are printed on the timesheet.
- Timesheets are named after the person, the pay period and its year, such as `Ada_Lovelace_Timesheet_24_2027.pdf`. Making the same one again replaces it.

## Work on the code

The server is Flask, the pages are React and TypeScript, and the data is in SQLite. Socks fills in the PDF with pypdf and ReportLab. The Windows app shows the same pages in its own window with pywebview.

Run the tests with:

```sh
py -m unittest
```

You need [Node.js](https://nodejs.org) only to change the pages. Keep `py -m web` running in another terminal while you work.

```sh
cd frontend
npm install
npm run dev
npm test
npm run build
```

`npm run dev` shows your edits as you make them. `npm run build` puts the finished pages in `web/dist`, which is what Socks shows.

To build `SocksSetup.exe` and `Socks.zip` into `release/out`, install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run:

```sh
py -m pip install -r release/requirements.txt
py release/build.py
```

To try the built programs, unzip `Socks.zip` and run `py release/smoke_test.py <folder>` with the folder that has `Socks.exe` in it. It adds an employee and makes a timesheet in both programs, and it never touches your own data.

Pushing a version tag such as `v1.6.0` makes GitHub build, test and publish a release. The steps are in [PROGRESS.md](PROGRESS.md).

## Why I made it

Filling out timesheets and remembering pay period dates was tough, so I built Socks to make it easier.
