/* Раздел «Савитри»: тема (светлая/тёмная) и вариант перевода (белый стих / рифмованный / оба).
   Выбор хранится в localStorage; без него страница работает по умолчанию: тема системы,
   на широком экране оба варианта рядом, на узком — белый стих. */
(function () {
  var root = document.documentElement;
  function save(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }

  var themeBtn = document.querySelector('[data-theme-toggle]');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var dark = root.dataset.theme ? root.dataset.theme === 'dark'
        : window.matchMedia('(prefers-color-scheme: dark)').matches;
      root.dataset.theme = dark ? 'light' : 'dark';
      save('savitri-theme', root.dataset.theme);
    });
  }

  var buttons = document.querySelectorAll('[data-set-mode]');
  if (!buttons.length) return;
  var wide = window.matchMedia('(min-width: 900px)');
  function effective() {
    var m = root.dataset.mode;
    return (m === 'white' || m === 'rhymed' || m === 'both') ? m : (wide.matches ? 'both' : 'white');
  }
  function paint() {
    var m = effective();
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.setMode === m)); });
  }
  buttons.forEach(function (b) {
    b.addEventListener('click', function () {
      /* держим на месте стих, который сейчас у верхнего края окна */
      var anchor = null, top = 0, rows = document.querySelectorAll('.poem .v[id]');
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i].getBoundingClientRect();
        if (r.bottom > 60) { anchor = rows[i]; top = r.top; break; }
      }
      root.dataset.mode = b.dataset.setMode;
      save('savitri-mode', root.dataset.mode);
      paint();
      if (anchor && window.scrollY > 0) window.scrollBy(0, anchor.getBoundingClientRect().top - top);
    });
  });
  if (wide.addEventListener) wide.addEventListener('change', paint);
  paint();
})();
