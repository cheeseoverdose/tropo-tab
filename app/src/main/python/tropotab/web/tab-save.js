// tab-save.js - a file that a page makes itself and gives to the browser to save (a blob): Android's browser part drops those,
// so in the app's window they go to the app, which puts them in the tablet's Downloads
(() => {
  "use strict";
  if (!window.TropoTab || window.tropoSaves) return;
  window.tropoSaves = true;
  const blobs = new Map(), make = URL.createObjectURL.bind(URL), drop = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = b => { const u = make(b); if (b instanceof Blob) blobs.set(u, b); return u; };
  URL.revokeObjectURL = u => { setTimeout(() => blobs.delete(u), 60000); drop(u); };
  const save = a => {
    const b = a.hasAttribute("download") && blobs.get(a.href);
    if (!b) return false;
    const r = new FileReader();
    r.onload = () => window.TropoTab.save(a.getAttribute("download") || "file", b.type, String(r.result).split(",").pop());
    r.readAsDataURL(b);
    return true;
  };
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () { if (!save(this)) click.call(this); };
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[download]");
    if (a && save(a)) e.preventDefault();
  }, true);
})();
