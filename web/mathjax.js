// An inline formula wider than the page (on a phone) scrolls on its own line.
function scrollWideMath() {
  document.querySelectorAll("span.arithmatex").forEach((el) => {
    const box = el.closest("p, li, td, th, summary, div");
    if (box && el.getBoundingClientRect().width > box.clientWidth) el.classList.add("cm-wide-math");
  });
}

window.MathJax = {
  startup: {
    pageReady: () => MathJax.startup.defaultPageReady().then(scrollWideMath)
  },
  loader: { load: ["[tex]/boldsymbol"] },
  tex: {
    inlineMath: [["\\(", "\\)"]],
    displayMath: [["\\[", "\\]"]],
    processEscapes: true,
    processEnvironments: true,
    packages: { "[+]": ["boldsymbol"] }
  },
  // Persian inside \text{...} is drawn with the page font (Vazirmatn), so the
  // letters join correctly instead of being drawn one by one by MathJax.
  chtml: { mtextInheritFont: true },
  options: {
    ignoreHtmlClass: ".*|",
    processHtmlClass: "arithmatex"
  }
};

document$.subscribe(() => {
  if (!MathJax.startup || !MathJax.startup.output) return; // MathJax typesets the first page itself
  MathJax.startup.output.clearCache();
  MathJax.typesetClear();
  MathJax.texReset();
  MathJax.typesetPromise();
});
