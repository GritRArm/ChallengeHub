/* Boot: apply the saved theme and options before first paint (no flash). Tiny, no dependencies.
   It is a separate file, loaded synchronously from <head>, because the hub's content-security policy
   (script-src 'self') does not allow inline scripts. */
/* O-32: browsers older than Chrome/Edge 90, Firefox 115 or Safari 15 (and IE) get a plain page instead of a
   half-working app. Written in old JavaScript on purpose so even IE11 can run it. The words are here (not in
   texts/) because the app and its texts never load in such a browser. */
(function () {
  var ua = navigator.userAgent || '', m, old = false;
  if (/Trident\/|MSIE /.test(ua)) old = true;
  else if ((m = /Edg\/(\d+)/.exec(ua))) old = +m[1] < 90;
  else if ((m = /Firefox\/(\d+)/.exec(ua))) old = +m[1] < 115;
  else if ((m = /(?:Chrome|CriOS)\/(\d+)/.exec(ua))) old = +m[1] < 90;
  else if (/Safari\//.test(ua) && (m = /Version\/(\d+)/.exec(ua))) old = +m[1] < 15;
  if (!old && !('noModule' in document.createElement('script'))) old = true;     // no ES modules at all
  if (!old) return;
  window.CHUB_UNSUPPORTED = true;
  function show() {
    var b = document.body;
    while (b.firstChild) b.removeChild(b.firstChild);
    var box = document.createElement('div');
    box.style.cssText = 'max-width:34em;margin:12vh auto;padding:24px;font:16px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:#222;';
    var h = document.createElement('h1');
    h.style.cssText = 'font-size:1.5em;margin:0 0 .5em';
    h.appendChild(document.createTextNode('This browser is not supported'));
    var t = document.createElement('p');
    t.appendChild(document.createTextNode('Challenge Hub needs a newer browser: Chrome or Edge 90 or newer, Firefox 115 or newer, or Safari 15 or newer. Please update your browser, or use another computer, then open this page again.'));
    box.appendChild(h); box.appendChild(t); b.appendChild(box);
    document.documentElement.style.background = '#fff';
  }
  if (document.body) show(); else document.addEventListener('DOMContentLoaded', show);
})();

(function () {
  if (window.CHUB_UNSUPPORTED) return;
  var d = document.documentElement, p = {}, q = new URLSearchParams(location.search);
  try { p = JSON.parse(localStorage.getItem('chub.prefs') || '{}') || {}; } catch (e) {}
  var tv = location.pathname.indexOf('/tv/') === 0;
  var theme = q.get('theme') || (tv ? 'projector' : p.theme) || 'midnight';
  if (!/^[a-z0-9-]+$/.test(theme)) theme = 'midnight';
  var rm = false; try { rm = matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
  d.setAttribute('data-theme', theme);
  if (p.accent && !q.get('theme') && !tv) d.setAttribute('data-accent', p.accent);
  if (q.get('accent')) d.setAttribute('data-accent', q.get('accent'));
  d.setAttribute('data-density', q.get('density') || p.density || 'comfortable');
  d.setAttribute('data-size', q.get('size') || p.size || 'm');
  d.setAttribute('data-motion', q.get('motion') || p.motion || (rm ? 'reduced' : 'full'));
  if (q.get('mock') === '1') window.CHUB_MOCK = true;
  var fc = document.createElement('link');
  fc.rel = 'stylesheet'; fc.href = '/static/fonts/fonts.css';
  document.head.appendChild(fc);
  var l = document.createElement('link');
  l.rel = 'stylesheet'; l.id = 'theme-css'; l.setAttribute('data-theme-css', theme);
  l.href = '/static/themes/' + theme + '/theme.css';
  // O-52: a theme that does not exist (deleted folder, typo in ?theme=) falls back to the default look
  l.onerror = function () {
    if (theme === 'midnight') return;
    window.CHUB_BAD_THEME = theme;
    d.setAttribute('data-theme', 'midnight'); d.removeAttribute('data-accent');
    l.setAttribute('data-theme-css', 'midnight'); l.onerror = null;
    l.href = '/static/themes/midnight/theme.css';
  };
  document.head.appendChild(l);
  var lang = q.get('lang') || p.lang || ''; try { lang = lang || localStorage.getItem('chub.lang') || ''; } catch (e) {}
  if (!/^[a-z]{2}(-[A-Za-z]+)?$/.test(lang)) lang = '';
  window.CHUB_LANG = lang;
  var f = document.createElement('link');
  f.rel = 'preload'; f.as = 'fetch'; f.crossOrigin = 'anonymous'; f.href = '/static/texts/' + (lang || 'en') + '.json';
  document.head.appendChild(f);
})();
