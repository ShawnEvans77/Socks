// Reads hours the way a person types them, and keeps each day's text field,
// draggable track and hidden HH:MM inputs saying the same thing.
// The server checks everything again, so nothing here is trusted.

const Shifts = (() => {
  "use strict";

  const STEP = 15;
  const DAY_OPEN = 7 * 60;
  const DAY_CLOSE = 22 * 60;
  const LAST_MINUTE = 24 * 60 - STEP;
  const EXAMPLE = "Try 9-5, or 12-2, 3-5 for a split day.";

  const OFF = /^(?:|off|x|none|no|n\/a|0|-+)$/;
  const TIME = String.raw`\d{1,4}(?:[:.]\d{0,2})?\s*(?:am|pm|a|p)?`;
  const RANGE = new RegExp(String.raw`^(${TIME})?\s*-\s*(${TIME})?$`);
  const TWO_TIMES = new RegExp(String.raw`^(${TIME})\s+(${TIME})$`);
  const TWO_RANGES = new RegExp(String.raw`^(${TIME}\s*-\s*${TIME})\s+(${TIME}\s*-\s*${TIME})$`);

  // ── Writing times ──

  const formatTime = (minutes) => {
    const hour = Math.floor(minutes / 60);
    const minute = minutes % 60;
    return `${hour % 12 || 12}${minute ? `:${String(minute).padStart(2, "0")}` : ""} ${hour < 12 ? "AM" : "PM"}`;
  };

  const formatShift = ({ start, end }) => `${formatTime(start)} to ${formatTime(end)}`;
  const formatShifts = (shifts) => shifts.map(formatShift).join(", ");

  // "12–2, 2:15–5:15 PM": AM or PM only where it changes, for small buttons.
  const formatCompact = (shifts) => {
    const times = shifts.flatMap(({ start, end }) => [start, end]);
    const words = times.map((time, index) => {
      const [clock, half] = formatTime(time).split(" ");
      const next = times[index + 1];
      return next !== undefined && (next < 720) === (time < 720) ? clock : `${clock} ${half}`;
    });
    return shifts.map((_, index) => `${words[index * 2]}–${words[index * 2 + 1]}`).join(", ");
  };

  const formatHours = (minutes) => String(Math.round((minutes / 60) * 100) / 100);

  const toInput = (minutes) =>
    `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

  const fromInput = (value) => {
    const match = /^([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$/.exec(value.trim());
    return match ? Number(match[1]) * 60 + Number(match[2]) : null;
  };

  const totalMinutes = (shifts) => shifts.reduce((sum, { start, end }) => sum + end - start, 0);
  const sameShifts = (a, b) =>
    a.length === b.length && a.every(({ start, end }, i) => start === b[i].start && end === b[i].end);

  // ── Reading times ──

  // Every minute of the day the text could mean: one if AM or PM is certain, else two.
  const readTime = (text) => {
    const [, digits, dotted, meridiem] = /^(\d+)(?:[:.](\d*))?\s*(am|pm|a|p)?$/.exec(text.trim());
    let hour;
    let minute;
    if (dotted !== undefined) {
      if (dotted.length !== 2) return { error: `"${text.trim()}" isn't a full time.` };
      [hour, minute] = [digits, dotted];
    } else if (digits.length > 2) {
      [hour, minute] = [digits.slice(0, -2), digits.slice(-2)];
    } else {
      [hour, minute] = [digits, "0"];
    }
    const leadingZero = hour.length === 2 && hour[0] === "0";
    [hour, minute] = [Number(hour), Number(minute)];
    if (hour > 23 || minute > 59 || (meridiem && (hour < 1 || hour > 12))) {
      return { error: `"${text.trim()}" isn't a time of day.` };
    }
    if (meridiem) {
      return { options: [(hour % 12) * 60 + minute + (meridiem[0] === "p" ? 720 : 0)] };
    }
    if (hour > 12 || hour === 0) return { options: [hour * 60 + minute], clock24: true };
    if (leadingZero && hour >= 6) return { options: [hour * 60 + minute] };
    return { options: [(hour % 12) * 60 + minute, (hour % 12) * 60 + minute + 720] };
  };

  // 7 to 11 is morning, 12 to 6 is afternoon.
  const likelyStart = (options) =>
    options.find((time) => time >= DAY_OPEN && time < DAY_OPEN + 720) ?? options[0];

  const resolve = (from, to, after) => {
    const endFor = (start) => to.options.find((end) => end > start);
    const fits = from.options.filter((start) => endFor(start) !== undefined);
    if (!fits.length) return { start: likelyStart(from.options), end: to.options.at(-1) };

    let start = fits.includes(likelyStart(from.options)) ? likelyStart(from.options) : fits[0];
    if (fits.length > 1) {
      const next = fits.find((time) => time >= after && endFor(time) <= DAY_CLOSE);
      if (after !== null && next !== undefined) {
        start = next;
      } else if (to.clock24) {
        if (from.options[0] >= 6 * 60) start = from.options[0];
      } else if (to.options.length === 1) {
        start = fits.at(-1); // "7-10pm" is an evening, "9-5pm" still starts at 9 AM
      }
    }
    return { start, end: endFor(start) };
  };

  // The server's rules. Returns the problem, or "" when the shifts are fine.
  const checkShifts = (shifts) => {
    if (shifts.length > 2) return "A day can have two shifts at most.";
    for (const shift of shifts) {
      if (shift.start === shift.end) return `This shift starts and ends at ${formatTime(shift.start)}.`;
      if (shift.end < shift.start) {
        return `${formatShift(shift)} ends before it starts. A shift has to end the same day.`;
      }
    }
    const [first, second] = [...shifts].sort((a, b) => a.start - b.start);
    if (second && second.start < first.end) {
      return `${formatShift(first)} and ${formatShift(second)} overlap.`;
    }
    if (second && second.start === first.end) {
      return `There's no break between these. Enter one shift, ${formatTime(first.start)} to ${formatTime(second.end)}.`;
    }
    return "";
  };

  // Returns { shifts, error }. `shifts` holds whatever is readable so far, so the
  // track can follow along while someone is still typing.
  const parseShifts = (raw) => {
    const text = raw.toLowerCase()
      .replace(/[‐-―−~]/g, "-")
      .replace(/\b([ap])\.\s?m\b\.?/g, "$1m")
      .replace(/\b(?:12\s*)?noon\b/g, "12pm")
      .replace(/\b(?:12\s*)?midnight\b/g, "12am")
      .replace(/\b(?:to|till|til|until|through|thru)\b/g, "-")
      .replace(/(\d|[ap]m?)to(?=\d)/g, "$1-")
      .replace(/^from\b/, "")
      .trim();
    if (OFF.test(text)) return { shifts: [], error: "" };

    let parts = text.split(/\s*(?:[,;&+/\n]|\band\b|\bthen\b)\s*/).filter(Boolean);
    parts = parts.flatMap((part) => TWO_RANGES.exec(part)?.slice(1) ?? [part]);

    const shifts = [];
    let error = "";
    const fail = (message) => { error ||= message; };
    if (!parts.length) fail(`Can't read "${raw.trim()}". ${EXAMPLE}`);

    for (const part of parts) {
      const match = RANGE.exec(part) ?? TWO_TIMES.exec(part);
      if (!match) {
        if (new RegExp(`^${TIME}$`).test(part)) {
          const time = readTime(part);
          fail(time.error ?? `Add when the shift starting at ${part} ends, like ${part} to 5.`);
        } else {
          fail(`Can't read "${part}". ${EXAMPLE}`);
        }
        continue;
      }
      const [from, to] = [match[1], match[2]].map((time) => time && readTime(time));
      if (from?.error || to?.error) {
        fail(from?.error ?? to.error);
      } else if (!from || !to) {
        const known = (match[1] ?? match[2] ?? "").trim().toUpperCase();
        fail(from ? `Add an end time after ${known}.` : to ? `Add a start time before ${known}.` : `Can't read "${part}". ${EXAMPLE}`);
      } else {
        shifts.push(resolve(from, to, shifts.at(-1)?.end ?? null));
      }
    }

    error ||= checkShifts(shifts);
    return { shifts: shifts.sort((a, b) => a.start - b.start), error };
  };

  return {
    STEP, DAY_OPEN, DAY_CLOSE, LAST_MINUTE, parseShifts, checkShifts, formatTime, formatShift,
    formatShifts, formatCompact, formatHours, toInput, fromInput, totalMinutes, sameShifts,
  };
})();

if (typeof module !== "undefined") module.exports = Shifts;

if (typeof document !== "undefined") (() => {
  "use strict";

  const { STEP, DAY_OPEN, DAY_CLOSE, LAST_MINUTE } = Shifts;
  const PAUSE = STEP; // back-to-back shifts are one shift, so leave a gap

  const make = (tag, className, text = "") => {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  };
  const makeButton = (className, text = "") => {
    const button = make("button", className, text);
    button.type = "button";
    return button;
  };
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const snap = (minutes) => Math.round(minutes / STEP) * STEP;
  const copyOf = (shifts) => shifts.map((shift) => ({ ...shift }));

  // ── One day ──

  class Row {
    constructor(editor, element) {
      this.editor = editor;
      this.element = element;
      this.name = element.dataset.day;
      this.text = element.querySelector(".shift-text");
      this.lane = element.querySelector(".shift-lane");
      this.hours = element.querySelector(".shift-hours");
      this.actions = element.querySelector(".shift-actions");
      this.error = element.querySelector(".field-error");
      this.times = [...element.querySelectorAll("input[type=time]")];
      this.mode = element.querySelector("select");
      this.skips = [...element.querySelectorAll("input[type=checkbox]")];
      this.closed = "closed" in element.dataset;
      this.scheduled = this.mode
        ? JSON.parse(element.dataset.scheduled).map(([start, end]) => ({ start, end }))
        : null;
      this.usual = this.scheduled && !this.closed ? this.scheduled : [];
      this.shifts = [];
      this.problem = "";
      this.undo = null;
      this.bars = [];
      this.readInputs();
      this.listen();
      this.makeActions();
    }

    get changed() {
      return Boolean(this.mode) && (Boolean(this.problem) || !Shifts.sameShifts(this.shifts, this.usual));
    }

    // Start from what the server sent, half-filled shifts included.
    readInputs() {
      const mode = this.mode?.value ?? "custom";
      if (mode === "normal") {
        this.shifts = this.usual.filter((_, index) => !this.skips[index]?.checked);
      } else if (mode === "custom") {
        const [start1, end1, start2, end2] = this.times.map((input) => {
          const typed = input.getAttribute("value") ?? "";
          const minutes = Shifts.fromInput(typed);
          return minutes === null ? typed : Shifts.formatTime(minutes);
        });
        const typed = [[start1, end1], [start2, end2]]
          .filter((pair) => pair.some(Boolean))
          .map(([start, end]) => `${start} to ${end}`.trim())
          .join(", ");
        const { shifts, error } = Shifts.parseShifts(typed);
        this.shifts = shifts;
        this.problem = error;
        this.text.value = typed;
        if (error && this.error.hidden) this.showProblem();
      }
      if (!this.problem) this.text.value = Shifts.formatShifts(this.shifts);
    }

    writeInputs() {
      const times = this.shifts.flatMap(({ start, end }) => [start, end]);
      this.times.forEach((input, index) => {
        input.value = index < times.length ? Shifts.toInput(times[index]) : "";
      });
      if (!this.mode) return;
      this.skips.forEach((box) => { box.checked = false; });
      this.mode.value = !this.changed ? "normal" : this.shifts.length ? "custom" : "missed";
    }

    showProblem() {
      this.error.textContent = this.problem;
      this.error.hidden = !this.problem;
      this.element.classList.toggle("has-error", Boolean(this.problem));
      this.text.setAttribute("aria-invalid", String(Boolean(this.problem)));
    }

    // Every edit that isn't typing ends here, so the field always follows.
    set(shifts, { announce = true } = {}) {
      this.shifts = copyOf(shifts);
      this.problem = Shifts.checkShifts(this.shifts);
      this.text.value = Shifts.formatShifts(this.shifts);
      this.showProblem();
      this.editor.update();
      if (announce) this.editor.say(`${this.name}, ${this.text.value || "not working"}`);
    }

    clear() {
      const before = copyOf(this.shifts);
      this.set([]);
      this.undo = before;
      this.paintActions();
    }

    listen() {
      const { text } = this;
      let justFocused = false;
      text.addEventListener("focus", () => { justFocused = true; text.select(); });
      text.addEventListener("click", () => {
        if (justFocused && text.selectionStart === text.selectionEnd) text.select();
        justFocused = false;
      });
      text.addEventListener("input", () => {
        const { shifts, error } = Shifts.parseShifts(text.value);
        this.shifts = shifts;
        this.problem = error;
        this.undo = null;
        if (!error) this.showProblem();
        this.editor.update();
      });
      text.addEventListener("blur", () => this.settle());
      text.addEventListener("keydown", (event) => {
        if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
        const step = { Enter: event.shiftKey ? -1 : 1, ArrowDown: 1, ArrowUp: -1 }[event.key];
        if (!step) return;
        event.preventDefault();
        this.settle();
        if (event.key === "Enter" && this.problem) return;
        this.editor.moveFrom(this, step);
      });
      this.lane.addEventListener("pointerdown", (event) => this.grab(event));
    }

    settle() {
      if (this.problem) this.showProblem();
      else this.text.value = Shifts.formatShifts(this.shifts);
    }

    // ── Dragging ──

    grab(event) {
      if (event.button !== 0 || event.target.closest("button")) return;
      const { editor, lane } = this;
      const [low, high] = editor.axis;
      const box = lane.getBoundingClientRect();
      const timeAt = (x) => low + ((x - box.left) / box.width) * (high - low);
      const bar = this.bars.find(({ root }) => root.contains(event.target));
      const index = bar ? this.bars.indexOf(bar) : -1;
      const before = { shifts: copyOf(this.shifts), text: this.text.value, problem: this.problem };
      const from = timeAt(event.clientX);
      const touch = event.pointerType === "touch";

      let kind = "draw";
      let floor = low;
      let ceiling = Math.min(high, LAST_MINUTE);
      if (bar) {
        const size = bar.root.getBoundingClientRect();
        const edge = Math.min(touch ? 18 : 10, size.width / 3);
        kind = event.clientX - size.left < edge ? "start" : size.right - event.clientX < edge ? "end" : "move";
        if (index > 0) floor = before.shifts[index - 1].end + PAUSE;
        if (index < before.shifts.length - 1) ceiling = before.shifts[index + 1].start - PAUSE;
      } else {
        if (before.shifts.length > 1) {
          if (!touch) this.text.focus();
          return;
        }
        for (const shift of before.shifts) {
          if (shift.end <= from) floor = Math.max(floor, shift.end + PAUSE);
          else ceiling = Math.min(ceiling, shift.start - PAUSE);
        }
        if (ceiling - floor < STEP) return;
      }

      let dragging = false;
      const move = (moved) => {
        if (moved.pointerId !== event.pointerId) return;
        if (!dragging) {
          if (Math.abs(moved.clientX - event.clientX) < 4) return;
          dragging = true;
          lane.setPointerCapture(event.pointerId);
          editor.frozen = true;
          this.element.classList.add("is-dragging");
          this.undo = null;
        }
        const now = timeAt(moved.clientX);
        const shifts = copyOf(before.shifts);
        let active = index;
        if (kind === "draw") {
          let start = clamp(snap(Math.min(from, now)), floor, ceiling);
          let end = clamp(snap(Math.max(from, now)), floor, ceiling);
          if (end - start < STEP) {
            if (now < from && start - STEP >= floor) start = end - STEP;
            else if (start + STEP <= ceiling) end = start + STEP;
            else start = end - STEP;
          }
          const drawn = { start, end };
          shifts.push(drawn);
          shifts.sort((a, b) => a.start - b.start);
          active = shifts.indexOf(drawn);
        } else {
          const shift = shifts[index];
          const by = now - from;
          if (kind === "move") {
            const length = shift.end - shift.start;
            shift.start = clamp(snap(shift.start + by), floor, Math.max(floor, ceiling - length));
            shift.end = shift.start + length;
          } else if (kind === "start") {
            shift.start = clamp(snap(shift.start + by), floor, Math.max(floor, shift.end - STEP));
          } else {
            shift.end = clamp(snap(shift.end + by), Math.min(ceiling, shift.start + STEP), ceiling);
          }
        }
        this.set(shifts, { announce: false });
        this.bars.forEach(({ root }, i) => root.classList.toggle("is-active", i === active));
        this.placeTip(this.bars[active]);
      };
      const finish = (keep) => {
        lane.removeEventListener("pointermove", move);
        lane.removeEventListener("pointerup", up);
        lane.removeEventListener("pointercancel", cancel);
        document.removeEventListener("keydown", escape);
        editor.frozen = false;
        this.element.classList.remove("is-dragging");
        const active = this.bars.find(({ root }) => root.classList.contains("is-active"));
        this.bars.forEach(({ root }) => root.classList.remove("is-active"));
        if (!dragging) {
          if (bar) bar.slider.focus({ preventScroll: true });
          else if (keep && !touch) this.text.focus();
          return;
        }
        if (keep) {
          this.set(this.shifts);
          active?.slider.focus({ preventScroll: true });
        } else {
          Object.assign(this, { shifts: before.shifts, problem: before.problem });
          this.text.value = before.text;
          this.showProblem();
          editor.update();
        }
      };
      const up = (ended) => { if (ended.pointerId === event.pointerId) finish(true); };
      const cancel = (ended) => { if (ended.pointerId === event.pointerId) finish(false); };
      const escape = (pressed) => { if (pressed.key === "Escape") finish(false); };
      lane.addEventListener("pointermove", move);
      lane.addEventListener("pointerup", up);
      lane.addEventListener("pointercancel", cancel);
      document.addEventListener("keydown", escape);
      // A press shouldn't start selecting text or pull focus out of the row.
      if (!touch) event.preventDefault();
    }

    makeBar() {
      const root = make("div", "shift-bar");
      const slider = make("div", "track-bar");
      slider.tabIndex = 0;
      slider.setAttribute("role", "slider");
      slider.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Shift+ArrowLeft Shift+ArrowRight Delete");
      const tip = make("div", "bar-tip");
      const label = make("span", "bar-tip-time");
      const remove = makeButton("bar-tip-remove", "Remove");
      remove.tabIndex = -1;
      tip.append(label, remove);
      root.append(slider, tip);
      const bar = { root, slider, tip, label, remove };
      remove.addEventListener("click", () => this.removeShift(this.bars.indexOf(bar)));
      slider.addEventListener("keydown", (event) => this.nudge(event, this.bars.indexOf(bar)));
      slider.addEventListener("focus", () => this.placeTip(bar));
      root.addEventListener("pointerenter", () => this.placeTip(bar));
      return bar;
    }

    nudge(event, index) {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === "Delete" || event.key === "Backspace") {
        event.preventDefault();
        this.removeShift(index);
        return;
      }
      const by = { ArrowLeft: -STEP, ArrowDown: -STEP, ArrowRight: STEP, ArrowUp: STEP }[event.key];
      if (!by) return;
      event.preventDefault();
      const shifts = copyOf(this.shifts);
      const shift = shifts[index];
      const floor = index ? shifts[index - 1].end + PAUSE : 0;
      const ceiling = index < shifts.length - 1 ? shifts[index + 1].start - PAUSE : LAST_MINUTE;
      shift.end += by;
      if (!event.shiftKey) shift.start += by;
      if (shift.start < floor || shift.end > ceiling || shift.end - shift.start < STEP) return;
      this.set(shifts, { announce: false }); // the slider speaks its own value
      this.placeTip(this.bars[index]);
    }

    removeShift(index) {
      const rest = this.shifts.filter((_, i) => i !== index);
      if (rest.length) this.set(rest);
      else this.clear();
      (this.bars[0]?.slider ?? this.text).focus({ preventScroll: true });
    }

    // Keep the floating times inside the track, so they never leave a phone's screen.
    placeTip({ root, tip }) {
      const lane = this.lane.getBoundingClientRect();
      const bar = root.getBoundingClientRect();
      const middle = bar.left + bar.width / 2 - lane.left;
      const half = tip.offsetWidth / 2;
      tip.style.setProperty("--nudge", `${clamp(middle, half, Math.max(half, lane.width - half)) - middle}px`);
    }

    // ── Painting ──

    paint([low, high]) {
      const place = (element, { start, end }) => {
        element.style.left = `${((start - low) / (high - low)) * 100}%`;
        element.style.width = `${(Math.max(0, end - start) / (high - low)) * 100}%`;
      };
      this.lane.style.setProperty("--hours", (high - low) / 60);

      while (this.bars.length < this.shifts.length) {
        const bar = this.makeBar();
        this.bars.push(bar);
        this.lane.append(bar.root);
      }
      while (this.bars.length > this.shifts.length) this.bars.pop().root.remove();
      this.shifts.forEach((shift, index) => {
        const { root, slider, label, remove } = this.bars[index];
        place(root, shift);
        const words = Shifts.formatShift(shift);
        label.textContent = words;
        remove.setAttribute("aria-label", `Remove ${words}`);
        slider.setAttribute("aria-label", `${this.name}, ${this.shifts.length > 1 ? `shift ${index + 1}` : "shift"}`);
        slider.setAttribute("aria-valuemin", 0);
        slider.setAttribute("aria-valuemax", LAST_MINUTE);
        slider.setAttribute("aria-valuenow", shift.start);
        slider.setAttribute("aria-valuetext", words);
      });

      if (this.scheduled) {
        this.ghosts ??= this.scheduled.map(() => {
          const ghost = make("div", "track-ghost");
          this.lane.prepend(ghost);
          return ghost;
        });
        this.ghosts.forEach((ghost, index) => {
          place(ghost, this.scheduled[index]);
          ghost.hidden = !this.changed && !this.closed;
        });
      }

      this.element.classList.toggle("is-changed", this.changed);
      this.element.classList.toggle("is-empty", !this.shifts.length);
      this.lane.classList.toggle("is-full", this.shifts.length > 1);
      const total = this.problem ? 0 : Shifts.totalMinutes(this.shifts);
      this.hours.textContent = total ? Shifts.formatHours(total) : "";
      this.writeInputs();
      this.paintActions();
    }

    makeActions() {
      if (this.mode) {
        this.reset = makeButton("btn quiet small shift-reset");
        this.reset.append(make("span", ""), make("span", "shift-reset-hours"));
        this.reset.addEventListener("click", () => this.set(this.changed ? this.usual : []));
        this.actions.append(this.reset);
        return;
      }
      this.copy = makeButton("btn quiet small", "Copy");
      this.copy.setAttribute("aria-label", `Copy ${this.name}'s hours`);
      this.copy.setAttribute("aria-haspopup", "dialog");
      this.copy.addEventListener("click", () => this.editor.openCopy(this));
      this.wipe = makeButton("btn quiet small");
      this.wipe.addEventListener("click", () => {
        if (this.undo) {
          const before = this.undo;
          this.undo = null;
          this.set(before);
        } else {
          this.clear();
        }
      });
      this.actions.append(this.copy, this.wipe);
    }

    paintActions() {
      if (this.mode) {
        const [verb, hours] = this.reset.children;
        const none = this.closed ? "closed" : "off";
        this.reset.hidden = !this.changed && !this.usual.length;
        verb.textContent = !this.changed ? "Didn't work" : this.usual.length ? "Reset to" : `Reset to ${none}`;
        hours.textContent = this.changed ? Shifts.formatCompact(this.usual) : "";
        this.reset.setAttribute("aria-label", this.changed
          ? `Reset ${this.name} to ${this.usual.length ? Shifts.formatShifts(this.usual) : none}`
          : `Didn't work ${this.name}`);
        this.text.placeholder = this.usual.length ? "Didn't work"
          : this.scheduled.length ? `Usually ${Shifts.formatCompact(this.scheduled)}` : "Off";
        return;
      }
      if (this.shifts.length) this.undo = null;
      this.copy.hidden = !this.shifts.length || Boolean(this.problem);
      this.wipe.hidden = !this.shifts.length && !this.undo;
      this.wipe.textContent = this.undo ? "Undo" : "Clear";
      this.wipe.setAttribute("aria-label", this.undo ? `Undo clearing ${this.name}` : `Clear ${this.name}`);
    }
  }

  // ── All the days in one form ──

  class Editor {
    constructor(form) {
      this.form = form;
      this.frozen = false;
      this.axis = [DAY_OPEN, DAY_CLOSE];
      this.status = make("div", "sr-only");
      this.status.setAttribute("role", "status");
      form.append(this.status);
      this.rulers = [...form.querySelectorAll(".shift-ruler")];
      this.rows = [...form.querySelectorAll("[data-shift-row]")].map((row) => new Row(this, row));
      this.update();

      form.addEventListener("submit", (event) => {
        const wrong = this.rows.filter((row) => row.problem);
        if (!wrong.length) return;
        event.preventDefault();
        wrong.forEach((row) => row.showProblem());
        wrong[0].text.focus({ preventScroll: true });
        wrong[0].element.scrollIntoView({ block: "center" });
      });
    }

    update() {
      if (!this.frozen) this.fitAxis();
      this.rows.forEach((row) => row.paint(this.axis));
      this.paintTotals();
    }

    fitAxis() {
      const shown = this.rows.flatMap((row) => [...row.shifts, ...(row.scheduled ?? [])])
        .filter(({ start, end }) => start < end);
      const low = Math.min(DAY_OPEN, ...shown.map(({ start }) => Math.floor(start / 60) * 60));
      const high = Math.max(DAY_CLOSE, ...shown.map(({ end }) => Math.ceil(end / 60) * 60));
      if (this.rulers[0]?.childElementCount && low === this.axis[0] && high === this.axis[1]) return;
      this.axis = [low, high];
      const every = high - low > 18 * 60 ? 180 : 120;
      for (const ruler of this.rulers) {
        ruler.replaceChildren();
        let half = "";
        for (let time = Math.ceil(low / every) * every; time <= high; time += every) {
          const [clock, meridiem] = Shifts.formatTime(time % 1440).split(" ");
          const edge = time === low ? "at-start" : time === high ? "at-end" : "";
          const mark = make("span", edge, meridiem === half ? clock : `${clock} ${meridiem}`);
          mark.style.left = `${((time - low) / (high - low)) * 100}%`;
          ruler.append(mark);
          half = meridiem;
        }
      }
    }

    paintTotals() {
      const sum = (rows) => rows.reduce((all, row) => all + (row.problem ? 0 : Shifts.totalMinutes(row.shifts)), 0);
      for (const element of this.form.querySelectorAll("[data-total]")) {
        const week = element.dataset.total;
        const rows = week ? this.rows.slice(week * 7, week * 7 + 7) : this.rows;
        element.textContent = Shifts.formatHours(sum(rows));
      }
      const changed = this.form.querySelector("[data-changed]");
      if (changed) {
        const count = this.rows.filter((row) => row.changed).length;
        changed.hidden = !count;
        changed.textContent = count === 1 ? "1 day changed" : `${count} days changed`;
      }
    }

    say(words) { this.status.textContent = words; }

    moveFrom(row, step) {
      const next = this.rows.indexOf(row) + step;
      if (next < 0) return;
      const target = this.rows[next]?.text ?? this.form.querySelector("button.primary");
      target.focus();
    }

    // ── Copying a day ──

    // Each day is a switch: on copies the hours there, off puts back what it had.
    openCopy(source) {
      this.copyPanel ??= this.makeCopyPanel();
      const { panel, title, days } = this.copyPanel;
      this.copySource = source;
      this.copyBefore = this.rows.map((row) => ({ shifts: copyOf(row.shifts), text: row.text.value, problem: row.problem }));
      title.textContent = `Copy ${Shifts.formatShifts(source.shifts)} to`;
      this.paintCopy();
      panel.showPopover();
      const anchor = source.copy.getBoundingClientRect();
      const size = panel.getBoundingClientRect();
      const below = anchor.bottom + 4;
      panel.style.left = `${clamp(anchor.right - size.width, 8, innerWidth - size.width - 8)}px`;
      panel.style.top = `${below + size.height < innerHeight - 8 ? below : Math.max(8, anchor.top - size.height - 4)}px`;
      days.find((day) => !day.disabled).focus();
    }

    makeCopyPanel() {
      const panel = make("div", "copy-panel");
      panel.popover = "auto";
      panel.setAttribute("role", "dialog");
      const title = make("p", "copy-title");
      title.id = "copy-title";
      panel.setAttribute("aria-labelledby", title.id);
      const list = make("div", "copy-days");
      const days = this.rows.map((row, index) => {
        const day = makeButton("copy-day", row.name.slice(0, 3));
        day.setAttribute("aria-label", row.name);
        day.addEventListener("click", () => this.toggleCopy(index));
        list.append(day);
        return day;
      });
      const foot = make("div", "copy-foot");
      const workweek = makeButton("btn small", "Mon to Fri");
      workweek.addEventListener("click", () => {
        this.rows.slice(1, 6).forEach((row) => {
          if (row !== this.copySource) row.set(this.copySource.shifts, { announce: false });
        });
        this.say("Copied to Monday to Friday");
        this.paintCopy();
      });
      const done = makeButton("btn quiet small", "Done");
      done.addEventListener("click", () => panel.hidePopover());
      foot.append(workweek, done);
      panel.append(title, list, foot);
      panel.addEventListener("toggle", (event) => {
        if (event.newState === "closed" && panel.contains(document.activeElement)) this.copySource.copy.focus();
      });
      // Inside the form the panel inherits its place in the tab order.
      this.form.append(panel);
      return { panel, title, days };
    }

    toggleCopy(index) {
      const row = this.rows[index];
      const { shifts, text, problem } = this.copyBefore[index];
      if (!Shifts.sameShifts(row.shifts, this.copySource.shifts) || row.problem) {
        row.set(this.copySource.shifts);
      } else if (Shifts.sameShifts(shifts, this.copySource.shifts)) {
        row.set([]);
      } else {
        row.set(shifts);
        if (problem) { row.text.value = text; row.problem = problem; row.showProblem(); this.update(); }
      }
      this.paintCopy();
    }

    paintCopy() {
      this.copyPanel.days.forEach((day, index) => {
        const row = this.rows[index];
        day.disabled = row === this.copySource;
        day.setAttribute("aria-pressed", String(!row.problem && Shifts.sameShifts(row.shifts, this.copySource.shifts)));
      });
    }
  }

  for (const form of document.querySelectorAll("form")) {
    if (form.querySelector("[data-shift-row]")) new Editor(form);
  }

  // Picking a pay period goes there at once. If the browser's unsaved changes
  // question is answered with "stay", the menu has to show this page's period again.
  const picker = document.querySelector("[data-period-picker] select");
  picker?.addEventListener("change", () => {
    const shown = [...picker.options].findIndex((option) => option.defaultSelected);
    picker.form.submit();
    picker.selectedIndex = shown;
  });
})();
