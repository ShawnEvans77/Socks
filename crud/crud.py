from src.utils import wrapper
from src.utils.terminal import Color, color as c, pad
from src.utils.wrapper import QuitApp


_WIDTH = 44
_MENU_GROUPS = (
    ("CREATE", Color.GREEN, (
        ("1", "New Pay Period", "create_pay_period"),
        ("2", "New Invalid Date", "create_invalid_date"),
        ("3", "New Employee", "create_employee"),
    )),
    ("READ", Color.BLUE, (
        ("4", "View Pay Period Schedule", "read_pay_period_start_end"),
        ("5", "View Invalid Dates", "read_invalid_dates"),
        ("6", "View Employee Details & Pay Rates", "read_employee_names_and_emplids"),
        ("7", "View Employee Schedules", "read_employee_schedules"),
    )),
    ("UPDATE", Color.YELLOW, (
        ("8", "Update Pay Period", "update_pay_period"),
        ("9", "Update Invalid Date", "update_invalid_date"),
        ("10", "Update Employee Schedule", "update_employee_schedule"),
        ("11", "Update Employee Department", "update_employee_department"),
        ("12", "Update Employee Dept Number", "update_employee_dept_number"),
        ("13", "Update Employee Extension", "update_employee_extension"),
        ("14", "Update Employee Pay Rate", "update_employee_pay_rate"),
        ("15", "Update Employee EMPLID", "update_employee_emplid"),
        ("16", "Rename Employee", "rename_employee"),
    )),
    ("DELETE", Color.RED, (
        ("17", "Delete Pay Period(s)", "delete_pay_period"),
        ("18", "Delete Invalid Date(s)", "delete_invalid_date"),
        ("19", "Delete Employee", "delete_employee"),
    )),
    ("RESTORE", Color.GREEN, (
        ("20", "Restore Missing Pay Periods", "restore_pay_periods"),
        ("21", "Restore Missing Invalid Dates", "restore_invalid_dates"),
    )),
    ("TIMESHEETS", Color.BLUE, (
        ("22", "View Saved Timesheets", "read_timesheets"),
        ("23", "Delete Saved Timesheet", "delete_timesheet"),
    )),
)
_ACTIONS = {
    key: method
    for _, _, options in _MENU_GROUPS
    for key, _, method in options
}


def _row(content: str = "") -> str:
    return c("  ║ ", Color.CYAN) + pad(content, _WIDTH - 2) + c(" ║", Color.CYAN)


def _option(key: str, label: str, color: str) -> str:
    return c(f"  {key:>2}", color, Color.BOLD) + c(f"  {label}")


def menu() -> None:
    print(c("  ╔" + "═" * _WIDTH + "╗", Color.CYAN))
    print(_row(c("🧦  SOCKS CRUD INTERFACE", Color.BOLD, Color.CYAN)))
    print(_row(c("[b] back  [q] quit here  [exit()] quit all", Color.DIM)))

    for title, group_color, options in _MENU_GROUPS:
        print(c("  ╠" + "═" * _WIDTH + "╣", Color.CYAN))
        print(_row(c(f"  {title}", group_color, Color.BOLD)))
        for key, label, _ in options:
            print(_row(_option(key, label, group_color)))

    print(c("  ╠" + "═" * _WIDTH + "╣", Color.CYAN))
    print(_row(c("   m  Show menu", Color.DIM, Color.BOLD)))
    print(c("  ╚" + "═" * _WIDTH + "╝", Color.CYAN))
    print()


def main() -> bool:
    """Run the menu. True when the user typed exit(), which quits everything."""
    quit_all = True
    commands = wrapper.Wrapper()
    menu()

    while True:
        try:
            choice = input(c("  ▶ Selection: ", Color.CYAN)).strip().lower()
            if choice == "q":
                quit_all = False
                break
            if choice == "exit()":
                raise QuitApp
            if choice == "m":
                menu()
            elif choice in _ACTIONS:
                getattr(commands, _ACTIONS[choice])()
            elif choice:
                warning = c("⚠", Color.YELLOW)
                invalid_choice = c(repr(choice), Color.DIM)
                print(f"  {warning}  {invalid_choice} is not a valid option.\n")
        except QuitApp:
            break
        except KeyboardInterrupt:
            print()
            break

    print(f"\n  {c('🧦  Goodbye!', Color.CYAN, Color.BOLD)}\n")
    return quit_all


if __name__ == "__main__":
    main()
