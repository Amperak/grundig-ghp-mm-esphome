// Vyraznejsi grafy prubehu hodnot (sparkline <esp-entity-chart>) ve webu ESPHome v3.
// Puvodne tenka (1 px) svetle modra cara, ktera je spatne videt na svetlem
// i tmavem pozadi. Styl se pridava do shadow DOM komponenty grafu.
(() => {
  const css = `
    polyline {
      stroke: #ff6d00 !important;      /* oranzova: dobre videt na bilem i cernem */
      stroke-width: 2.5px !important;
    }
    .axis { font-weight: 600; opacity: 0.9; }
  `;
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(css);

  const patch = () => {
    const Chart = customElements.get("esp-entity-chart");
    if (!Chart) return false;
    // nove instance (Lit bere styly z elementStyles pri vytvoreni shadow root)
    if (Array.isArray(Chart.elementStyles) && !Chart.elementStyles.includes(sheet)) {
      Chart.elementStyles.push(sheet);
    }
    // uz vykreslene instance (hledani i ve vnorenych shadow root)
    const walk = (root) => {
      root.querySelectorAll("*").forEach((el) => {
        if (el.localName === "esp-entity-chart" && el.shadowRoot &&
            !el.shadowRoot.adoptedStyleSheets.includes(sheet)) {
          el.shadowRoot.adoptedStyleSheets = [...el.shadowRoot.adoptedStyleSheets, sheet];
        }
        if (el.shadowRoot) walk(el.shadowRoot);
      });
    };
    walk(document);
    return true;
  };

  if (!patch()) customElements.whenDefined("esp-entity-chart").then(patch);
  // grafy vznikaji postupne, jak prichazeji entity - par kontrol po nacteni
  [1000, 3000, 8000].forEach((t) => setTimeout(patch, t));
})();
