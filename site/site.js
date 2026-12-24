const sheet = document.querySelector('.sheet')
const viewButtons = document.querySelectorAll('.views button')
const gapButtons = document.querySelectorAll('.threshold button')
const entries = [...document.querySelectorAll('.entry')]
const DAY = 24 * 60 * 60 * 1000
let view = 'merged'
let shortestGap = 60

const press = (buttons, chosen) => {
  for (const button of buttons) button.setAttribute('aria-pressed', String(button === chosen))
}

const spaceByDays = shown => {
  shown.forEach((entry, index) => {
    const previous = shown[index - 1]
    const dateOf = item => Date.parse(item.querySelector('time').dateTime)
    const gapShown = entry.previousElementSibling?.matches('.gap:not([hidden])') && view === 'merged'
    const days = previous && !gapShown ? (dateOf(entry) - dateOf(previous)) / DAY : 0
    entry.style.setProperty('--days', days)
    entry.classList.toggle('last', index === shown.length - 1)
  })
}

const draw = () => {
  sheet.dataset.view = view
  for (const entry of entries) {
    entry.hidden = view !== 'merged' && !entry.dataset.in.split(' ').includes(view)
  }
  for (const gap of document.querySelectorAll('.gap')) {
    gap.hidden = Number(gap.dataset.days) < shortestGap
  }
  for (const output of document.querySelectorAll('[data-show]')) {
    const otherGap = output.dataset.gap && Number(output.dataset.gap) !== shortestGap
    output.hidden = output.dataset.show !== view || Boolean(otherGap)
  }
  document.querySelector('.alone').hidden = view === 'merged'
  spaceByDays(entries.filter(entry => !entry.hidden))
}

for (const button of viewButtons) {
  button.addEventListener('click', () => {
    view = button.dataset.view
    press(viewButtons, button)
    draw()
  })
}

for (const button of gapButtons) {
  button.addEventListener('click', () => {
    shortestGap = Number(button.dataset.gap)
    press(gapButtons, button)
    draw()
  })
}

for (const button of document.querySelectorAll('.copy')) {
  button.addEventListener('click', async () => {
    const code = document.getElementById(button.dataset.copy)
    try {
      await navigator.clipboard.writeText(code.textContent)
      button.textContent = 'Copied'
    } catch {
      getSelection().selectAllChildren(code)
      button.textContent = 'Selected'
    }
    setTimeout(() => { button.textContent = 'Copy' }, 2000)
  })
}

for (const button of document.querySelectorAll('.copy')) button.hidden = false
document.querySelector('.views').hidden = false
document.querySelector('.threshold').hidden = false
draw()
