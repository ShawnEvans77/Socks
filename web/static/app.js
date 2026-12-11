(() => {
  "use strict";

  // Page scripts keep empty error slots around, so only ones on show count.
  const firstProblem = (root) => [...root.querySelectorAll(".has-error, .field-error")]
    .find((element) => element.checkVisibility() && element.textContent.trim());

  // ── Success messages ──
  // Re-inserted after load: a live region only announces text that arrives later.
  const toasts = document.querySelector(".toasts");
  const waiting = [...toasts.children];
  toasts.replaceChildren();

  const showToast = (toast) => {
    toasts.append(toast);
    let timer;
    const leave = () => {
      toast.classList.add("leaving");
      setTimeout(() => toast.remove(), 200);
    };
    const wait = () => { timer = setTimeout(leave, 6000); };
    const hold = () => clearTimeout(timer);
    toast.querySelector("button").addEventListener("click", leave);
    toast.addEventListener("pointerenter", hold);
    toast.addEventListener("focusin", hold);
    toast.addEventListener("pointerleave", wait);
    toast.addEventListener("focusout", wait);
    wait();
  };
  setTimeout(() => waiting.forEach(showToast), 100);

  // ── Confirm before deleting ──
  // <form data-confirm="Delete every day off in {year}?" data-confirm-action="Delete">
  // {year} is filled in from the form field with that name.
  const dialog = document.querySelector("dialog.confirm");
  const [cancel, proceed] = dialog.querySelectorAll("button");
  let pending = null;
  let confirmed = null;

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (event.defaultPrevented || !form.matches("[data-confirm]")) return;
    if (form === confirmed) { confirmed = null; return; }
    event.preventDefault();
    pending = { form, submitter: event.submitter };
    dialog.querySelector("h2").textContent = form.dataset.confirm.replace(
      /\{(\w+)\}/g, (whole, name) => form.elements[name]?.value ?? whole,
    );
    dialog.querySelector("p").textContent = form.dataset.confirmNote || "This can't be undone.";
    proceed.textContent = form.dataset.confirmAction || "Delete";
    dialog.showModal();
    cancel.focus();
  });

  cancel.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener("close", () => { pending = null; });
  proceed.addEventListener("click", () => {
    const { form, submitter } = pending;
    dialog.close();
    confirmed = form;
    form.requestSubmit(submitter);
  });

  // ── Unsaved edits ──
  const guarded = [...document.querySelectorAll("form[data-dirty-guard]")];
  if (guarded.length) {
    const read = (form) => new URLSearchParams(new FormData(form)).toString();
    const saved = new Map();
    let leavingByForm = false;

    // Wait for load so a page script can tidy its own fields first. A form that
    // came back with errors holds edits the server never saved.
    window.addEventListener("load", () => {
      guarded.forEach((form) => saved.set(form, firstProblem(form) ? null : read(form)));
    });
    window.addEventListener("submit", (event) => {
      if (!event.defaultPrevented && guarded.includes(event.target)) leavingByForm = true;
    });
    window.addEventListener("pageshow", () => { leavingByForm = false; });
    window.addEventListener("beforeunload", (event) => {
      if (!leavingByForm && guarded.some((form) => saved.has(form) && saved.get(form) !== read(form))) {
        event.preventDefault();
      }
    });
  }

  // ── Go to the first problem ──
  const problem = firstProblem(document.querySelector("main"));
  if (problem) {
    const control = [...problem.querySelectorAll("input:not([type=hidden]), select, textarea, button")]
      .find((element) => element.checkVisibility());
    problem.scrollIntoView({ block: "center" });
    control?.focus({ preventScroll: true });
  }
})();
