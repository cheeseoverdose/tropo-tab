// tab-head.js - before the page is laid out: how wide it is. Upright the tablet's own width; sideways at least WIDE, which is
// where the page puts its tabs down the side and two things beside each other (an 8-inch tablet is a little under that).
(() => {
  "use strict";
  const WIDE = 1000, meta = document.querySelector("meta[name=viewport]");
  // (the screen's own shape, not the window's: the keyboard takes half of that)
  const fit = () => {
    const w = screen.width, h = screen.height, want = w > h && w >= 840 && w < WIDE ? "width=" + WIDE :
      "width=device-width, initial-scale=1";
    if (meta.content !== want) meta.content = want;
  };
  if (window.TropoTab && meta) {
    fit(); addEventListener("resize", fit);
    // (should the window have its new size before the page knows the screen's)
    if (screen.orientation && screen.orientation.addEventListener) screen.orientation.addEventListener("change", fit);
  }
  document.documentElement.classList.toggle("tab-app", !!window.TropoTab);
})();
