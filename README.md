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

If you used the installer, Socks updates itself after this. See [Updates](#updates).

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

If you use **Socks.zip**, the button opens the download page instead. Download the new **Socks.zip** there and unzip it in place of the old folder.

Press the gear to see which version you have. If a new one is out, it also shows what's new in it. Press **Check for updates** to look again right away.

Socks only looks for updates when it starts and when you press **Check for updates**. Without internet, it works as usual and shows no update button. You can also download the new `SocksSetup.exe` from [socks-download.vercel.app](https://socks-download.vercel.app/) or the [latest release](https://github.com/ShawnEvans77/Socks/releases/latest) and open it.

New pay periods and days off that come with an update are not added on their own. Open the **pay periods** and **days off** pages, and if there is a **Restore** button at the bottom, press it to add them.

### Settings

The gear opens **Settings**. Under your version, choose how the timesheet prints the pay period. **Number and dates** prints `22: 12/13/26 - 12/26/26`, and **Number only** prints `22`. Socks starts with the number and dates. Timesheets you already made don't change.

![Settings, with a new version ready](docs/screenshots/gear.png)

### Dark mode

Press the moon at the top right to switch to dark colors, and the sun to switch back. Socks remembers your choice. Until you press it, Socks uses the same setting as your computer.

![The employees page in dark mode](docs/screenshots/dark.png)

### The Socks window

The window remembers its size, and whether it was maximized. Opening Socks again brings the open window forward instead of opening a second one. **Open PDF** opens the timesheet in your computer's PDF program.

## Use the command line program

Open **Socks Command Line** from the Start menu. Type a number and press Enter.

![The start menu of Socks Command Line](docs/screenshots/cli-menu.png)

| Type | What it does |
| --- | --- |
| `1` | Makes a timesheet |
| `2` | Adds, changes and deletes employees, pay periods and days off |
| `3` | Opens the folder with your timesheets |
| `4` | Chooses how the timesheet prints the pay period, the same as in [Settings](#settings) |
| `u` | Updates Socks and opens it again. It only shows when a new version is out |
| `q` | Quits |

The first time, type `2`, then `3`, to add yourself. After that, type `1` to make a timesheet.

### Make a timesheet from the command line

Type your name, choose the pay period, and answer whether anything changed. Answer `n` to use your saved schedule, and your timesheet is made.

![Making a timesheet from the command line](docs/screenshots/cli-timesheet.png)

To make one for a different pay period, answer `n` to **Auto-detect current pay period?** Socks lists the pay periods, and you type a number or any date in the one you want, such as `1/12`.

You can type `b` at any question to go back a step, or `exit()` to quit.

If something changed, answer `y`. Socks asks about missed days, then missed shifts, then extra or different hours. Type dates the way they are listed, and put a space between them if there is more than one.

![Recording a missed day, a missed shift and an extra day](docs/screenshots/cli-changes.png)

### Change employees, pay periods and days off

Type `2` in the start menu to open this menu. "Invalid dates" are the days off.

<img src="docs/screenshots/cli-records.png" alt="The menu for employees, pay periods and days off" width="560">

For example, `6` lists everyone's details and `4` lists the pay periods.

![The employees and pay periods as tables](docs/screenshots/cli-tables.png)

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
- Pay period numbers go from 1 to 26 and start over every year. A new or changed pay period has to start on a Sunday, to match the timesheet, and it can't cover the same days as another one.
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

Every push is tested on GitHub. Pushing a version tag such as `v1.8.1` also makes GitHub build and publish a release. The steps are in [PROGRESS.md](PROGRESS.md).

## Why I made it

Filling out timesheets and remembering pay period dates was tough, so I built Socks to make it easier.
