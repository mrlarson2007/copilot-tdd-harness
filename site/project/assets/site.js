(() => {
  const group = document.querySelector('[data-filter]');
  if (!group) return;
  document.documentElement.classList.add('js');
  const buttons = [...group.querySelectorAll('button[data-choice]')];
  const panels = [...document.querySelectorAll('[data-panel]')];
  function select(name) {
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.choice === name));
    for (const panel of panels) panel.hidden = panel.dataset.panel !== name;
  }
  for (const button of buttons) button.addEventListener('click', () => select(button.dataset.choice));
  select(buttons[0].dataset.choice);
})();
