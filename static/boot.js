/* Boot: apply the saved theme and options before first paint (no flash). Tiny, no dependencies.
   It is a separate file, loaded synchronously from <head>, because the hub's content-security policy
   (script-src 'self') does not allow inline scripts. */
(function () {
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
  document.head.appendChild(l);
  var lang = q.get('lang') || p.lang || ''; try { lang = lang || localStorage.getItem('chub.lang') || ''; } catch (e) {}
  if (!/^[a-z]{2}(-[A-Za-z]+)?$/.test(lang)) lang = '';
  window.CHUB_LANG = lang;
  var f = document.createElement('link');
  f.rel = 'preload'; f.as = 'fetch'; f.crossOrigin = 'anonymous'; f.href = '/static/texts/' + (lang || 'en') + '.json';
  document.head.appendChild(f);
})();
