// node --test tests/shifts.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import Shifts from "../web/static/shifts.js";

const { parseShifts, formatShifts, formatCompact, toInput, fromInput } = Shifts;

const read = (text) => {
  const { shifts, error } = parseShifts(text);
  assert.equal(error, "", `${JSON.stringify(text)} gave: ${error}`);
  return formatShifts(shifts);
};

const cases = (title, table) => test(title, () => {
  for (const [text, expected] of table) assert.equal(read(text), expected, JSON.stringify(text));
});

cases("guesses AM and PM from working hours", [
  ["9-5", "9 AM to 5 PM"],
  ["1-4", "1 PM to 4 PM"],
  ["12-3", "12 PM to 3 PM"],
  ["7-11", "7 AM to 11 AM"],
  ["8-12", "8 AM to 12 PM"],
  ["11-12", "11 AM to 12 PM"],
  ["10-2", "10 AM to 2 PM"],
  ["10-7", "10 AM to 7 PM"],
  ["6-9", "6 PM to 9 PM"],
  ["5-8:45", "5 PM to 8:45 PM"],
  ["8-8", "8 AM to 8 PM"],
  ["9-9:30", "9 AM to 9:30 AM"],
  ["12-12:30", "12 PM to 12:30 PM"],
  ["6-2", "6 AM to 2 PM"], // 6 PM has no 2 o'clock left that day
]);

cases("reads minutes in any common shape", [
  ["9:30-12", "9:30 AM to 12 PM"],
  ["930-1230", "9:30 AM to 12:30 PM"],
  ["0930-1230", "9:30 AM to 12:30 PM"],
  ["9.30 - 12.30", "9:30 AM to 12:30 PM"],
  ["115-415", "1:15 PM to 4:15 PM"],
  ["1:07-4:52", "1:07 PM to 4:52 PM"],
]);

cases("an explicit AM or PM always wins", [
  ["9a-5p", "9 AM to 5 PM"],
  ["9am to 5pm", "9 AM to 5 PM"],
  ["9 A.M. - 5 P.M.", "9 AM to 5 PM"],
  ["9AMto5PM", "9 AM to 5 PM"],
  ["5am-7am", "5 AM to 7 AM"],
  ["1am-4am", "1 AM to 4 AM"],
  ["7pm-10pm", "7 PM to 10 PM"],
  ["12am-1am", "12 AM to 1 AM"],
  ["1PM-4PM", "1 PM to 4 PM"],
]);

cases("one AM or PM informs the other side", [
  ["9am-5", "9 AM to 5 PM"],
  ["9am-11", "9 AM to 11 AM"],
  ["1am-4", "1 AM to 4 AM"],
  ["7pm-9", "7 PM to 9 PM"],
  ["9-5pm", "9 AM to 5 PM"],
  ["7-10pm", "7 PM to 10 PM"],
  ["7-8:30p", "7 PM to 8:30 PM"],
  ["11-12pm", "11 AM to 12 PM"],
  ["12-5pm", "12 PM to 5 PM"],
  ["6-2pm", "6 AM to 2 PM"],
  ["9-11am", "9 AM to 11 AM"],
  ["5-7am", "5 AM to 7 AM"],
]);

cases("24-hour times", [
  ["13:00-16:00", "1 PM to 4 PM"],
  ["09:00-17:00", "9 AM to 5 PM"],
  ["7:00-20:00", "7 AM to 8 PM"],
  ["06:00-14:30", "6 AM to 2:30 PM"],
  ["0600-1430", "6 AM to 2:30 PM"],
  ["1300-1600", "1 PM to 4 PM"],
  ["9-17", "9 AM to 5 PM"],
  ["00:30-02:00", "12:30 AM to 2 AM"],
]);

cases("words, dashes and spacing", [
  ["noon-4", "12 PM to 4 PM"],
  ["9 to noon", "9 AM to 12 PM"],
  ["12 noon - 4", "12 PM to 4 PM"],
  ["9 – 5", "9 AM to 5 PM"],
  ["9—5", "9 AM to 5 PM"],
  ["  9   -5 ", "9 AM to 5 PM"],
  ["from 9 until 5", "9 AM to 5 PM"],
  ["9 till 5", "9 AM to 5 PM"],
  ["9to5", "9 AM to 5 PM"],
  ["9 5", "9 AM to 5 PM"],
]);

test("two shifts, however they are joined", () => {
  const expected = "12 PM to 2 PM, 2:15 PM to 5:15 PM";
  for (const joint of [",", ", ", " and ", " & ", "/", " + ", "; ", " then ", ", and ", " "]) {
    assert.equal(read(`12-2${joint}2:15-5:15`), expected, JSON.stringify(joint));
  }
});

cases("the second shift follows the first", [
  ["9-12, 1-5", "9 AM to 12 PM, 1 PM to 5 PM"],
  ["1-5, 7-9", "1 PM to 5 PM, 7 PM to 9 PM"],
  ["9-11, 11:30-1", "9 AM to 11 AM, 11:30 AM to 1 PM"],
  ["8-10, 11-1pm", "8 AM to 10 AM, 11 AM to 1 PM"],
  ["9-12, 7-10pm", "9 AM to 12 PM, 7 PM to 10 PM"],
  ["9-12, 13:00-15:00", "9 AM to 12 PM, 1 PM to 3 PM"],
  ["1-5, 9-12", "9 AM to 12 PM, 1 PM to 5 PM"], // typed out of order
  ["2pm-5pm, 9am-12pm", "9 AM to 12 PM, 2 PM to 5 PM"],
  ["9-12,", "9 AM to 12 PM"],
]);

test("not working", () => {
  for (const text of ["", "  ", "off", "OFF", "x", "X", "none", "-", "–"]) {
    assert.deepEqual(parseShifts(text), { shifts: [], error: "" }, JSON.stringify(text));
  }
});

test("problems are specific", () => {
  for (const [text, message] of [
    ["soon", /Can't read "soon"/],
    ["9-5 maybe", /Can't read "9-5 maybe"/],
    [",", /Can't read ","/],
    ["9", /ends/],
    ["9-", /end time after 9/],
    ["9 AM to", /end time after 9 AM/],
    ["-5", /start time before 5/],
    ["to 5 PM", /start time before 5 PM/],
    ["9:75-11", /"9:75" isn't a time/],
    ["9:3-11", /"9:3" isn't a full time/],
    ["25-26", /"25" isn't a time/],
    ["13pm-4pm", /"13pm" isn't a time/],
    ["9am-9am", /starts and ends at 9 AM/],
    ["5pm-9am", /5 PM to 9 AM ends before it starts/],
    ["8pm-midnight", /ends before it starts/],
    ["9-12, 11-2", /9 AM to 12 PM and 11 AM to 2 PM overlap/],
    ["9-11, 10-11", /overlap/],
    ["9-12, 12-2", /no break between these. Enter one shift, 9 AM to 2 PM/],
    ["9-10, 11-12, 1-2", /two shifts at most/],
  ]) {
    assert.match(parseShifts(text).error, message, JSON.stringify(text));
  }
});

test("a half-typed second shift keeps the first one readable", () => {
  for (const text of ["12-2, ", "12-2, 2", "12-2, 2:", "12-2, 2:15-", "12-2 and foo"]) {
    assert.equal(formatShifts(parseShifts(text).shifts), "12 PM to 2 PM", JSON.stringify(text));
  }
});

test("its own writing reads back unchanged, for every quarter hour", () => {
  for (let start = 0; start < 1440; start += 15) {
    for (let end = start + 15; end < 1440; end += 15) {
      const { shifts, error } = parseShifts(formatShifts([{ start, end }]));
      assert.equal(error, "");
      assert.deepEqual(shifts, [{ start, end }]);
      assert.deepEqual(parseShifts(`${toInput(start)}-${toInput(end)}`).shifts.length, 1);
    }
  }
});

test("split days read back unchanged", () => {
  for (let a = 0; a < 1380; a += 45) {
    for (let b = a + 20; b < 1400; b += 95) {
      for (let c = b + 5; c < 1420; c += 115) {
        for (let d = c + 10; d < 1440; d += 155) {
          const shifts = [{ start: a, end: b }, { start: c, end: d }];
          assert.deepEqual(parseShifts(formatShifts(shifts)), { shifts, error: "" });
        }
      }
    }
  }
});

test("typing never throws", () => {
  const keys = "0159: -,apmto.&/x–".split("");
  let seed = 7;
  const next = () => (seed = (seed * 48271) % 2147483647);
  for (let run = 0; run < 20000; run += 1) {
    const text = Array.from({ length: next() % 12 }, () => keys[next() % keys.length]).join("");
    const { shifts, error } = parseShifts(text);
    for (const { start, end } of shifts) {
      assert.ok(Number.isInteger(start) && Number.isInteger(end), JSON.stringify(text));
      assert.ok(error || start < end, JSON.stringify(text));
    }
  }
});

test("compact writing names AM or PM only where it changes", () => {
  for (const [text, expected] of [
    ["1-4", "1–4 PM"],
    ["9-1", "9 AM–1 PM"],
    ["12-2, 2:15-5:15", "12–2, 2:15–5:15 PM"],
    ["9-12:30, 1:30-4", "9 AM–12:30, 1:30–4 PM"],
    ["9-11, 1-4", "9–11 AM, 1–4 PM"],
  ]) {
    assert.equal(formatCompact(parseShifts(text).shifts), expected);
  }
});

test("form values", () => {
  assert.equal(toInput(555), "09:15");
  assert.equal(fromInput("14:15"), 855);
  assert.equal(fromInput("14:15:00"), 855);
  assert.equal(fromInput("soon"), null);
  assert.equal(fromInput("24:00"), null);
});
