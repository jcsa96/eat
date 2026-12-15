(function () {
  function csrfToken() {
    const input = document.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }

  // "Fill from link" on the add/edit form.
  const lookupButton = document.getElementById("lookup-button");
  if (lookupButton) {
    const status = document.getElementById("lookup-status");
    const urlInput = document.getElementById("id_google_maps_url");
    const fields = { name: "id_name", address: "id_address", city: "id_city", latitude: "id_latitude", longitude: "id_longitude" };

    lookupButton.addEventListener("click", async function () {
      const url = urlInput.value.trim();
      if (!url) { urlInput.focus(); return; }
      lookupButton.disabled = true;
      status.className = "small muted";
      status.textContent = "Looking up the place…";
      try {
        const response = await fetch(lookupButton.dataset.url + "?url=" + encodeURIComponent(url), { headers: { Accept: "application/json" } });
        const data = await response.json();
        if (!data.ok) throw new Error(data.error);
        for (const [key, id] of Object.entries(fields)) {
          const value = data.place[key];
          if (value !== null && value !== "") document.getElementById(id).value = value;
        }
        const missing = Object.keys(fields).filter((k) => !data.place[k]);
        status.className = "small ok";
        status.textContent = "Filled in " + data.place.name + "." + (missing.length ? " Couldn't find: " + missing.join(", ") + "." : "");
      } catch (error) {
        status.className = "small fail";
        status.textContent = error.message || "Lookup failed. You can fill the details by hand.";
      } finally {
        lookupButton.disabled = false;
      }
    });
  }

  // Cuisine chips: click to add or remove a cuisine in the comma-separated field.
  const cuisineInput = document.getElementById("id_cuisine_names");
  const chips = document.getElementById("cuisine-chips");
  if (cuisineInput && chips) {
    const current = () => cuisineInput.value.split(/[,;/]/).map((s) => s.trim()).filter(Boolean);
    const sync = () => {
      const names = current().map((n) => n.toLowerCase());
      for (const chip of chips.querySelectorAll(".chip")) {
        const on = names.includes(chip.textContent.toLowerCase());
        chip.classList.toggle("on", on);
        chip.setAttribute("aria-pressed", String(on));
      }
    };
    chips.addEventListener("click", (event) => {
      const chip = event.target.closest(".chip");
      if (!chip) return;
      const name = chip.textContent;
      let names = current();
      if (names.some((n) => n.toLowerCase() === name.toLowerCase())) {
        names = names.filter((n) => n.toLowerCase() !== name.toLowerCase());
      } else {
        names.push(name);
      }
      cuisineInput.value = names.join(", ");
      sync();
    });
    cuisineInput.addEventListener("input", sync);
    sync();
  }

  // Star pickers: click (or drag) for half-star steps; the number box takes exact values like 4.3.
  const tried = document.getElementById("id_tried");
  for (const box of document.querySelectorAll(".star-input")) {
    const input = box.querySelector("input[type=number]");
    const bar = box.querySelector(".star-bar");
    const fill = box.querySelector(".star-bar-fill");
    const show = (value) => {
      const v = Math.min(Math.max(Number(value) || 0, 0), 5);
      fill.style.width = (v / 5) * 100 + "%";
    };
    const valueAt = (event) => {
      const rect = bar.getBoundingClientRect();
      const ratio = (event.clientX - rect.left) / rect.width;
      return Math.min(Math.max(Math.ceil(ratio * 10) / 2, 0.5), 5);
    };
    const set = (value) => {
      input.value = value === "" ? "" : Number(value).toFixed(1);
      show(input.value);
      if (value !== "" && tried) tried.checked = true;
    };
    let dragging = false;
    const picker = box.querySelector(".star-picker");
    picker.addEventListener("pointerdown", (event) => {
      dragging = true;
      picker.setPointerCapture(event.pointerId);
      set(valueAt(event));
    });
    picker.addEventListener("pointermove", (event) => {
      if (dragging) set(valueAt(event));
      else if (event.pointerType === "mouse") show(valueAt(event));
    });
    picker.addEventListener("pointerup", () => { dragging = false; });
    picker.addEventListener("pointerleave", () => { if (!dragging) show(input.value); });
    box.querySelector(".star-clear").addEventListener("click", () => set(""));
    input.addEventListener("input", () => {
      show(input.value);
      if (input.value !== "" && tried) tried.checked = true;
    });
    show(input.value);
  }

  // Invites: copy a link to the clipboard.
  for (const button of document.querySelectorAll(".copy-button")) {
    button.addEventListener("click", async () => {
      const input = button.parentElement.querySelector("input");
      input.select();
      try {
        await navigator.clipboard.writeText(input.value);
      } catch (error) {
        document.execCommand("copy");
      }
      button.textContent = "Copied";
      setTimeout(() => { button.textContent = "Copy"; }, 2000);
    });
  }

  // Bulk import: look up each link in turn.
  const table = document.getElementById("import-table");
  const start = document.getElementById("import-start");
  if (table && start) {
    start.addEventListener("click", async function () {
      start.disabled = true;
      const rows = Array.from(table.querySelectorAll("tr[data-link]")).filter((r) => r.dataset.exists !== "1");
      let created = 0;
      for (const row of rows) {
        const cell = row.querySelector(".result");
        cell.textContent = "Looking up…";
        const body = new URLSearchParams({ url: row.dataset.link, recommended_by: table.dataset.recommendedBy || "" });
        try {
          const response = await fetch(table.dataset.url, {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken(), "Content-Type": "application/x-www-form-urlencoded" },
            body: body,
          });
          const data = await response.json();
          cell.className = "result " + data.status;
          cell.textContent = data.status === "created" ? "Added: " + data.message : data.message;
          if (data.status === "failed") {
            const link = document.createElement("a");
            link.href = cell.dataset.addUrl;
            link.textContent = " Add by hand";
            cell.append(link);
          }
          if (data.status === "created") created += 1;
        } catch (error) {
          cell.className = "result failed";
          cell.textContent = "Network error, try again.";
        }
      }
      start.textContent = "Done, " + created + " added";
    });
  }
})();
