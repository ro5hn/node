const mode = new URLSearchParams(location.search).get('surface') || 'auto';
const page = mode === 'control' ? './control.js' : mode === 'input' ? './input.js' : './surface.js';
import(page).catch((e) => {
  document.body.innerHTML = `<div id="error">Could not start: ${e.message}</div>`;
  console.error(e);
});
