(function () {
  const R = window.Restaurant;
  let tables = [];
  let adjacency = {};
  const modal = document.getElementById("table-modal");

  function statusClass(status) {
    return status.toLowerCase();
  }

  function renderTables() {
    document.getElementById("table-cards").innerHTML = tables.map(function (table) {
      return '<article class="floor-card"><div class="floor-card-top"><div><h3>' + R.escapeHtml(table.name) +
        '</h3><p>Seats ' + table.capacity + " · " + table.active_orders + " active orders</p></div><i class=\"legend-dot " +
        statusClass(table.status) + '\"></i></div><div class="floor-card-bottom"><span class="muted small">Table #' + table.id +
        '</span><button class="badge table-status-button ' + statusClass(table.status) + '" data-id="' + table.id +
        '" data-status="' + R.escapeHtml(table.status) + '">' + R.escapeHtml(table.status) + " ↻</button></div></article>";
    }).join("") || '<div class="empty-card">No tables are configured.</div>';
    document.querySelectorAll(".table-status-button").forEach(function (button) {
      button.addEventListener("click", async function () {
        const cycle = { Available: "Occupied", Occupied: "Reserved", Reserved: "Available" };
        try {
          await R.api("/api/tables/" + button.dataset.id, { method: "PUT", body: { status: cycle[button.dataset.status] } });
          R.notify("Table status updated.");
          await load();
        } catch (error) { R.notify(error.message, "error"); }
      });
    });
  }

  function renderGraph() {
    const choices = tables.map(function (table) {
      return '<option value="' + table.id + '">' + R.escapeHtml(table.name) + "</option>";
    }).join("");
    ["graph-start", "graph-end"].forEach(function (id) {
      const select = document.getElementById(id);
      const current = select.value;
      select.innerHTML = choices;
      if (current) select.value = current;
    });
    document.getElementById("graph-map").innerHTML = tables.map(function (table) {
      const neighbors = adjacency[String(table.id)] || [];
      const labels = neighbors.map(function (id) {
        const neighbor = tables.find(function (candidate) { return candidate.id === id; });
        return neighbor ? neighbor.name : "Table " + id;
      });
      return '<div class="graph-node"><strong>' + R.escapeHtml(table.name) + "</strong><span>Edges: " +
        (labels.length ? labels.map(R.escapeHtml).join(" · ") : "No walkways") + "</span></div>";
    }).join("");
  }

  async function load() {
    try {
      const results = await Promise.all([R.api("/api/tables"), R.api("/api/graph")]);
      tables = results[0];
      adjacency = results[1].adjacency;
      renderTables();
      renderGraph();
    } catch (error) {
      R.notify(error.message, "error");
      document.getElementById("table-cards").innerHTML = '<div class="empty-card">Could not load tables.</div>';
    }
  }

  async function traverse(kind) {
    const start = document.getElementById("graph-start").value;
    if (!start) return;
    try {
      const result = await R.api("/api/graph/" + kind + "/" + start);
      document.getElementById("graph-result").textContent = kind.toUpperCase() + " visit order: " +
        result.order.map(function (id) { return tables.find(function (table) { return table.id === id; }).name; }).join(" → ");
    } catch (error) { R.notify(error.message, "error"); }
  }

  document.getElementById("run-bfs").addEventListener("click", function () { traverse("bfs"); });
  document.getElementById("run-dfs").addEventListener("click", function () { traverse("dfs"); });
  document.getElementById("find-path").addEventListener("click", async function () {
    const start = document.getElementById("graph-start").value;
    const end = document.getElementById("graph-end").value;
    if (!start || !end) return;
    try {
      const result = await R.api("/api/graph/path/" + start + "/" + end);
      document.getElementById("graph-result").textContent = "Shortest path: " +
        result.path.map(function (id) { return tables.find(function (table) { return table.id === id; }).name; }).join(" → ");
    } catch (error) { R.notify(error.message, "error"); }
  });
  document.getElementById("connect-tables").addEventListener("click", async function () {
    const first = document.getElementById("graph-start").value;
    const second = document.getElementById("graph-end").value;
    if (!first || !second) return;
    try {
      await R.api("/api/graph/edges", { method: "POST", body: { from: Number(first), to: Number(second) } });
      R.notify("Walkway added between tables.");
      await load();
    } catch (error) { R.notify(error.message, "error"); }
  });
  document.getElementById("add-table-button").addEventListener("click", function () { modal.showModal(); });
  document.getElementById("close-table-modal").addEventListener("click", function () { modal.close(); });
  document.getElementById("table-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    try {
      await R.api("/api/tables", {
        method: "POST",
        body: { name: document.getElementById("table-name").value, capacity: Number(document.getElementById("table-capacity").value) }
      });
      modal.close();
      event.target.reset();
      R.notify("Table added.");
      await load();
    } catch (error) { R.notify(error.message, "error"); }
  });
  load();
}());
