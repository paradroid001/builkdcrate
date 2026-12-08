(() => {
  const storageKey = "buildcrate-theme";
  const selectors = [...document.querySelectorAll("[data-theme-select]")];
  const themes = new Set(
    selectors.flatMap((select) =>
      [...select.options].map((option) => option.value)
    )
  );
  const savedTheme = window.localStorage.getItem(storageKey);
  const theme = themes.has(savedTheme) ? savedTheme : "github-dark";

  document.documentElement.dataset.theme = theme;

  selectors.forEach((select) => {
    select.value = theme;
    select.addEventListener("change", () => {
      const nextTheme = select.value;
      if (!themes.has(nextTheme)) return;
      document.documentElement.dataset.theme = nextTheme;
      window.localStorage.setItem(storageKey, nextTheme);
    });
  });
})();
