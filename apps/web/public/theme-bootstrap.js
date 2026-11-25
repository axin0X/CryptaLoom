(function () {
  var theme = null;
  try {
    theme = window.localStorage.getItem('cryptaloom.theme');
  } catch (_) {
    theme = null;
  }
  if (theme !== 'light' && theme !== 'dark') {
    theme =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-color-scheme: dark)').matches
        ? 'dark'
        : 'light';
  }
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
})();
