// X-ray history: live search, grouping, multi-select and status changes.
(function () {
  const box = document.getElementById("xr-results");
  const form = document.getElementById("xr-filters");
  const selectAll = document.getElementById("xr-select-all");
  const bulkStatus = document.getElementById("xr-bulk-status");
  let currentUrl = location.href;

  const checked = () => [...box.querySelectorAll(".xr-check:checked")].map(c => c.value);
  const idsIn = el => [...el.querySelectorAll(".xr-check")].map(c => c.value);

  function refreshSelection() {
    const all = box.querySelectorAll(".xr-check");
    const count = checked().length;
    document.getElementById("xr-count").textContent = `${count} selected`;
    document.querySelectorAll("[data-bulk]").forEach(b => (b.disabled = !count));
    bulkStatus.disabled = !count;
    selectAll.checked = count > 0 && count === all.length;
    box.querySelectorAll(".xr-group").forEach(group => {
      const ids = group.querySelectorAll(".xr-check");
      const on = group.querySelectorAll(".xr-check:checked").length;
      const check = group.querySelector(".xr-group-check");
      check.checked = on === ids.length;
      check.indeterminate = on > 0 && on < ids.length;
    });
  }

  // Reload the list, keeping whichever groups and checkboxes the user had.
  async function load(url, keep = true) {
    const open = [...box.querySelectorAll('.xr-toggle[aria-expanded="true"]')].map(t => t.closest(".xr-group").dataset.key);
    const selected = new Set(keep ? checked() : []);
    const resp = await fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
    box.innerHTML = await resp.text();
    currentUrl = url;
    history.replaceState({}, "", url);
    box.querySelectorAll(".xr-group").forEach(group => {
      if (open.includes(group.dataset.key)) setOpen(group, true);
    });
    box.querySelectorAll(".xr-check").forEach(c => (c.checked = selected.has(c.value)));
    refreshSelection();
  }

  function setOpen(group, open) {
    group.querySelector(".xr-toggle").setAttribute("aria-expanded", open);
    group.querySelector(".xr-group-body").hidden = !open;
  }

  async function act(action, ids, status) {
    if (!ids.length) return;
    if (action === "delete" && !confirm(`Move ${ids.length} X-ray result(s) to Trash?`)) return;
    const body = new FormData();
    body.append("action", action);
    ids.forEach(id => body.append("ids", id));
    if (status) body.append("status", status);
    try {
      const resp = await fetch(box.dataset.bulkUrl, { method: "POST", headers: { "X-CSRFToken": getCsrfToken() }, body });
      if (!resp.ok) throw new Error((await resp.json()).error);
      if (action === "generate") {
        downloadPdf(await resp.blob(), fileNameFrom(resp, "X-ray result.pdf"));
        showToast(`Result generated for ${ids.length} patient(s).`);
      } else {
        showToast(action === "delete" ? "Moved to Trash." : "Status updated.");
      }
    } catch (err) {
      showToast("Failed: " + (err.message || "please try again."), "error");
    }
    await load(currentUrl);
  }

  function downloadPdf(blob, name) {
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank");
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
  }

  box.addEventListener("click", e => {
    const t = e.target;
    const page = t.closest(".pagination a");
    if (page) { e.preventDefault(); load(page.href, false); return; }
    if (t.closest(".xr-toggle")) {
      const toggle = t.closest(".xr-toggle");
      setOpen(toggle.closest(".xr-group"), toggle.getAttribute("aria-expanded") !== "true");
    } else if (t.closest(".xr-group-edit")) {
      const group = t.closest(".xr-group");
      const back = new URL(currentUrl, location.href);
      back.searchParams.set("open", group.dataset.key);
      location.href = `${box.dataset.editUrl}?` + new URLSearchParams({
        ids: idsIn(group).join(","), next: back.pathname + back.search,
      });
    } else if (t.closest(".xr-group-generate")) {
      act("generate", idsIn(t.closest(".xr-group")));
    } else if (t.closest(".xr-row-generate")) {
      act("generate", [t.closest(".xr-row-generate").dataset.id]);
    } else if (t.closest(".xr-row-delete")) {
      act("delete", [t.closest(".xr-row-delete").dataset.id]);
    } else if (!t.closest("a, button, select, input, label")) {
      // Clicking anywhere else on a row ticks it.
      const check = t.closest("tbody tr")?.querySelector(".xr-check");
      if (check) { check.checked = !check.checked; refreshSelection(); }
    }
  });

  box.addEventListener("change", e => {
    const t = e.target;
    if (t.matches(".xr-check")) refreshSelection();
    if (t.matches(".xr-group-check")) {
      t.closest(".xr-group").querySelectorAll(".xr-check").forEach(c => (c.checked = t.checked));
      refreshSelection();
    }
    if (t.matches(".xr-group-status") && t.value) act("status", idsIn(t.closest(".xr-group")), t.value);
    if (t.matches(".xr-row-status")) act("status", [t.dataset.id], t.value);
  });

  selectAll.addEventListener("change", () => {
    box.querySelectorAll(".xr-check").forEach(c => (c.checked = selectAll.checked));
    refreshSelection();
  });
  document.querySelectorAll("[data-bulk]").forEach(b =>
    b.addEventListener("click", () => act(b.dataset.bulk, checked())));
  bulkStatus.addEventListener("change", () => {
    const status = bulkStatus.value;
    bulkStatus.value = "";
    if (status) act("status", checked(), status);
  });

  const filterUrl = () => "?" + new URLSearchParams([...new FormData(form)].filter(([, v]) => v));
  let debounce;
  document.getElementById("xr-search").addEventListener("input", () => {
    clearTimeout(debounce);
    debounce = setTimeout(() => load(filterUrl(), false), 300);
  });
  // Dropdowns and dates reload the page so the sort options match the view.
  form.addEventListener("change", e => { if (e.target.id !== "xr-search") location.search = filterUrl(); });
  form.addEventListener("submit", e => { e.preventDefault(); load(filterUrl(), false); });
})();
