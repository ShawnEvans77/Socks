(() => {
  "use strict";

  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  // Pay period forms: show the end date as soon as a start date is picked.
  document.querySelectorAll("[data-period-start]").forEach((input) => {
    const out = input.form.querySelector("[data-period-end]");
    const empty = out.textContent;
    const update = () => {
      const [y, m, d] = input.value.split("-").map(Number);
      if (!y) { out.textContent = empty; return; }
      const end = new Date(Date.UTC(y, m - 1, d + 13));
      out.textContent = `${MONTHS[end.getUTCMonth()]} ${end.getUTCDate()}, ${end.getUTCFullYear()}`;
    };
    input.addEventListener("input", update);
  });

  // Calendar: one tab stop for the whole year, arrow keys move between days.
  const calendar = document.querySelector("[data-calendar]");
  if (!calendar) return;
  const buttons = [...calendar.querySelectorAll(".day-btn")];
  const months = [...calendar.querySelectorAll(".month")].map((month) => [...month.querySelectorAll(".day-btn")]);
  let active = buttons.find((b) => b.id === location.hash.slice(1))
    || buttons.find((b) => b.hasAttribute("aria-current"))
    || buttons[0];
  const activate = (button, focus) => {
    active.tabIndex = -1;
    active = button;
    active.tabIndex = 0;
    if (focus) active.focus();
  };
  buttons.forEach((b) => { b.tabIndex = -1; });
  activate(active, active.id === location.hash.slice(1));

  calendar.addEventListener("focusin", (event) => {
    if (event.target.matches(".day-btn") && event.target !== active) activate(event.target, false);
  });
  calendar.addEventListener("keydown", (event) => {
    if (!event.target.matches(".day-btn") || event.altKey || event.ctrlKey || event.metaKey) return;
    const at = buttons.indexOf(event.target);
    const month = months.findIndex((days) => days.includes(event.target));
    const day = at - buttons.indexOf(months[month][0]);
    const toMonth = (m) => {
      const days = months[Math.max(0, Math.min(months.length - 1, m))];
      return days[Math.min(day, days.length - 1)];
    };
    const target = {
      ArrowLeft: buttons[at - 1], ArrowRight: buttons[at + 1],
      ArrowUp: buttons[at - 7], ArrowDown: buttons[at + 7],
      PageUp: toMonth(month - 1), PageDown: toMonth(month + 1),
      Home: months[month][0], End: months[month].at(-1),
    }[event.key];
    if (!target) return;
    event.preventDefault();
    activate(target, true);
  });
})();
