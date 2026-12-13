/* GAMEFLOW — small vanilla JS helpers (no framework). */
(function () {
  "use strict";

  const PALETTE = ["#3D1273", "#7A2CF0", "#7B1E93", "#CC2A9D", "#F75175", "#FC665E", "#FD9146", "#FFB245"];

  // Mosaic band: tiles coloured along the violet -> orange gradient, with random sparkle
  document.querySelectorAll(".mosaic").forEach((band) => {
    const cols = parseInt(getComputedStyle(band).getPropertyValue("--cols"), 10) || 48;
    const rows = 3;
    const frag = document.createDocumentFragment();
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const t = c / (cols - 1);
        let idx = Math.min(PALETTE.length - 1, Math.max(0, Math.round(t * (PALETTE.length - 1) + (Math.random() - 0.5) * 2.2)));
        const tile = document.createElement("i");
        tile.style.background = Math.random() < 0.06 ? "#F4EEFF" : PALETTE[idx];
        tile.style.opacity = (0.55 + Math.random() * 0.45).toFixed(2);
        tile.style.setProperty("--d", c + r * 3);
        frag.appendChild(tile);
      }
    }
    band.style.gridTemplateRows = `repeat(${rows}, 1fr)`;
    band.appendChild(frag);
  });

  // Login invader built from mosaic tiles
  const invader = document.querySelector(".invader");
  if (invader) {
    const shape = [
      "..a.....a..",
      "...a...a...",
      "..bbbbbbb..",
      ".bb.bbb.bb.",
      "ccccccccccc",
      "c.ccccccc.c",
      "d.d.....d.d",
      "...ee.ee...",
    ];
    const colours = { a: "#7A2CF0", b: "#CC2A9D", c: "#F75175", d: "#FC665E", e: "#FD9146" };
    let n = 0;
    shape.forEach((row) => [...row].forEach((ch) => {
      const tile = document.createElement("i");
      if (ch === ".") tile.className = "off";
      else tile.style.background = colours[ch];
      tile.style.setProperty("--d", n++);
      invader.appendChild(tile);
    }));
  }

  // Whole table rows act as links
  document.querySelectorAll("tr[data-href]").forEach((tr) => {
    tr.classList.add("clickable");
    tr.addEventListener("click", (e) => {
      if (e.target.closest("a, button, form, input, select")) return;
      window.location = tr.dataset.href;
    });
  });

  // Confirmation before destructive actions
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });

  // Dynamic lines (orders and supplies): add/remove, price autofill, live total
  const lines = document.querySelector("[data-lines]");
  if (lines) {
    const template = document.getElementById("line-template");
    const totalEl = document.getElementById("live-total");
    const fmt = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
    const priceKey = lines.dataset.priceKey || "price";

    const recompute = () => {
      let total = 0;
      lines.querySelectorAll(".line").forEach((row) => {
        const q = parseFloat(row.querySelector("[name=quantite]").value) || 0;
        const p = parseFloat((row.querySelector("[name=prix]").value || "0").replace(",", ".")) || 0;
        const sub = q * p;
        row.querySelector(".line-total").textContent = fmt.format(sub);
        total += sub;
      });
      if (totalEl) totalEl.textContent = fmt.format(total);
    };
    const bind = (row) => {
      const select = row.querySelector("[name=idProduit]");
      select.addEventListener("change", () => {
        const opt = select.selectedOptions[0];
        if (opt && opt.dataset[priceKey]) row.querySelector("[name=prix]").value = opt.dataset[priceKey];
        const info = row.querySelector(".line-info");
        if (info) info.textContent = opt && opt.dataset.stock !== undefined ? `stock : ${opt.dataset.stock}` : "";
        recompute();
      });
      row.querySelectorAll("input").forEach((i) => i.addEventListener("input", recompute));
      row.querySelector(".remove-line").addEventListener("click", () => {
        if (lines.querySelectorAll(".line").length > 1) row.remove();
        recompute();
      });
    };
    const addLine = () => {
      const row = template.content.firstElementChild.cloneNode(true);
      lines.appendChild(row);
      bind(row);
    };
    document.getElementById("add-line").addEventListener("click", addLine);
    addLine();
  }

  // Light SQL highlighting
  document.querySelectorAll("pre.sql").forEach((pre) => {
    const kw = /\b(SELECT|FROM|WHERE|AND|OR|IN|AS|ORDER BY|GROUP BY|HAVING|BETWEEN|DESC|ASC|COUNT|SUM|AVG|MIN|MAX|ROUND|INSERT|INTO|VALUES|UPDATE|SET|DELETE|NOT|NULL)\b/g;
    const escaped = pre.textContent.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    pre.innerHTML = escaped
      .replace(/'[^']*'/g, (m) => `<span class="str">${m}</span>`)
      .replace(kw, (m) => `<span class="kw">${m}</span>`);
  });
})();
