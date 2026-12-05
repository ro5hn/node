const q = new URLSearchParams(location.search);
const route = location.pathname.replace(/\/+$/, '');
let page;
if (route === '/join') page = './dance/phone.js';
else if (route === '/dance') page = q.get('view') === 'control' ? './dance/control.js' : './dance/surface.js';
else {
  const mode = q.get('surface') || 'auto';
  page = mode === 'control' ? './control.js' : mode === 'input' ? './input.js' : './surface.js';
}
import(page).catch((e) => {
  document.body.innerHTML = `<div id="error">Could not start: ${e.message}</div>`;
  console.error(e);
});
