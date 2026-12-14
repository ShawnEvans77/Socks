// Runs inside the window, on top of the same pages the web version shows.
// Only what a window does differently from a browser tab belongs here.
(() => {
  if (window.socksShell) return
  window.socksShell = true
  const shell = window.pywebview.api

  // "Open PDF" opens the saved file in the computer's own PDF program.
  document.addEventListener('click', (event) => {
    const link = event.target.closest?.('a[target="_blank"][href^="/timesheets/"]')
    if (!link) return
    event.preventDefault()
    shell.open_timesheet(decodeURIComponent(link.pathname.split('/').pop()))
  })

  // Right-click is for text: paste into a box, copy a selection.
  document.addEventListener('contextmenu', (event) => {
    if (!event.target.closest?.('input, textarea') && !String(getSelection())) event.preventDefault()
  })

  // The title bar takes the header's color, and the next start the page's, so
  // changing either in tokens.css is enough.
  const hex = (color) =>
    '#' + color.match(/\d+/g).slice(0, 3).map((part) => Number(part).toString(16).padStart(2, '0')).join('')
  let last = ''
  const report = () => {
    const header = document.querySelector('.top')
    if (!header) return
    const top = hex(getComputedStyle(header).backgroundColor)
    const page = hex(getComputedStyle(document.documentElement).backgroundColor)
    if (last === top + page) return
    last = top + page
    shell.look(top, page)
  }
  new MutationObserver(report).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', report)
  report()
})()
