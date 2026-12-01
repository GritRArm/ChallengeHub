/** One global tooltip for every [data-tip]: it lives outside scroll containers, so nothing clips it (grey-card reasons,
 *  latency dots, disabled-button reasons). Hover or focus on desktop, tap on touch. */
let el: HTMLDivElement | null = null;
let hideTimer: number | undefined;

function ensure(): HTMLDivElement {
  if (!el) {
    el = document.createElement('div');
    el.className = 'tip';
    el.setAttribute('role', 'tooltip');
    document.body.appendChild(el);
  }
  return el;
}
function show(target: HTMLElement) {
  const text = target.getAttribute('data-tip');
  if (!text) return;
  const t = ensure();
  t.textContent = text;
  t.classList.add('on');
  const r = target.getBoundingClientRect();
  const w = t.offsetWidth, h = t.offsetHeight;
  let x = r.left + r.width / 2 - w / 2;
  x = Math.max(8, Math.min(innerWidth - w - 8, x));
  let y = r.top - h - 8;
  if (y < 8) y = r.bottom + 8;
  t.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`;
}
function hide() {
  el?.classList.remove('on');
}
export function initTips() {
  document.addEventListener('mouseover', (e) => {
    const t = (e.target as HTMLElement).closest?.('[data-tip]') as HTMLElement | null;
    if (t) show(t); else hide();
  });
  document.addEventListener('focusin', (e) => {
    const t = (e.target as HTMLElement).closest?.('[data-tip]') as HTMLElement | null;
    if (t) show(t);
  });
  document.addEventListener('focusout', hide);
  document.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest?.('[data-tip]') as HTMLElement | null;
    if (t && matchMedia('(hover: none)').matches) {
      show(t);
      clearTimeout(hideTimer);
      hideTimer = window.setTimeout(hide, 2600);
    }
  });
  addEventListener('scroll', hide, { passive: true, capture: true });
}
