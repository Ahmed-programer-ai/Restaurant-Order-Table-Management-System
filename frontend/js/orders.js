(function () {
  const R = window.Restaurant;
  const modal = document.getElementById("order-modal");
  const form = document.getElementById("order-form");
  let menu = [];
  let tables = [];
  let allOrders = [];

  function itemOptions(selected) {
    return '<option value="">Choose product</option>' + menu.map(function (item) {
      return '<option value="' + item.id + '"' + (String(item.id) === String(selected) ? " selected" : "") + ">" +
        R.escapeHtml(item.name) + " · " + R.money(item.price) + "</option>";
    }).join("");
  }

  function addLine(itemId, quantity) {
    const row = document.createElement("div");
    row.className = "order-line";
    row.innerHTML = '<select class="line-product" required>' + itemOptions(itemId) +
      '</select><input class="line-quantity" type="number" min="1" max="99" value="' + (quantity || 1) + '" aria-label="Quantity">' +
      '<button class="remove-line" type="button" aria-label="Remove item">×</button>';
    row.querySelector(".remove-line").addEventListener("click", function () {
      row.remove();
      updateTotal();
    });
    row.querySelector(".line-product").addEventListener("change", updateTotal);
    row.querySelector(".line-quantity").addEventListener("input", updateTotal);
    document.getElementById("order-item-rows").appendChild(row);
  }

  function updateTotal() {
    let total = 0;
    document.querySelectorAll(".order-line").forEach(function (row) {
      const selected = menu.find(function (item) { return String(item.id) === row.querySelector(".line-product").value; });
      total += selected ? selected.price * Number(row.querySelector(".line-quantity").value || 0) : 0;
    });
    document.getElementById("order-total").textContent = R.money(total);
  }

  async function loadOptions() {
    try {
      const results = await Promise.all([R.api("/api/menu"), R.api("/api/tables")]);
      menu = results[0].filter(function (item) { return item.available; });
      tables = results[1];
      document.getElementById("order-table").innerHTML = '<option value="">No table selected</option>' +
        tables.map(function (table) {
          return '<option value="' + table.id + '">' + R.escapeHtml(table.name) + " · " + table.status + "</option>";
        }).join("");
    } catch (error) {
      R.notify(error.message, "error");
    }
  }

  function renderOrders(values) {
    const tbody = document.getElementById("orders-list");
    document.getElementById("orders-total").textContent = values.length + (values.length === 1 ? " order" : " orders");
    if (!values.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">No orders match your search.</td></tr>';
      return;
    }
    tbody.innerHTML = values.map(function (order) {
      const options = ["Pending", "Preparing", "Ready", "Delivered"].map(function (status) {
        return "<option" + (order.status === status ? " selected" : "") + ">" + status + "</option>";
      }).join("");
      return "<tr><td><span class=\"order-id\">" + R.escapeHtml(order.order_id) +
        (order.urgent ? '<span class="urgent-label">URGENT</span>' : "") + "</span></td><td>" +
        R.escapeHtml(order.table_name || "—") + "</td><td><span class=\"item-summary\">" + R.formatItems(order) +
        "</span></td><td>" + R.time(order.created_at) + "</td><td>" + R.money(order.total) +
        '</td><td><select class="mini-select status-change" data-id="' + R.escapeHtml(order.order_id) + '">' + options +
        '</select></td><td><div class="row-actions">' +
        (order.status === "Pending" && !order.urgent ? '<button class="icon-action urgent-action" data-id="' + R.escapeHtml(order.order_id) + '" title="Mark urgent">⚑</button>' : "") +
        '<button class="icon-action delete-action" data-id="' + R.escapeHtml(order.order_id) + '" title="Delete order">⌫</button></div></td></tr>';
    }).join("");
    tbody.querySelectorAll(".status-change").forEach(function (select) {
      select.addEventListener("change", async function () {
        try {
          await R.api("/api/orders/" + encodeURIComponent(select.dataset.id), { method: "PUT", body: { status: select.value } });
          R.notify("Order status updated.");
          await refresh();
        } catch (error) { R.notify(error.message, "error"); await refresh(); }
      });
    });
    tbody.querySelectorAll(".urgent-action").forEach(function (button) {
      button.addEventListener("click", async function () {
        try {
          await R.api("/api/priority-queue", { method: "POST", body: { order_id: button.dataset.id } });
          R.notify("Order added to the urgent Min Heap.");
          await refresh();
        } catch (error) { R.notify(error.message, "error"); }
      });
    });
    tbody.querySelectorAll(".delete-action").forEach(function (button) {
      button.addEventListener("click", async function () {
        if (!window.confirm("Delete order " + button.dataset.id + "? You can undo this action.")) return;
        try {
          await R.api("/api/orders/" + encodeURIComponent(button.dataset.id), { method: "DELETE" });
          R.notify("Order deleted. Use Undo to restore it.");
          await refresh();
        } catch (error) { R.notify(error.message, "error"); }
      });
    });
  }

  async function refresh() {
    try {
      const results = await Promise.all([R.api("/api/orders"), R.api("/api/queue"), R.api("/api/priority-queue")]);
      allOrders = results[0];
      const query = document.getElementById("order-search").value.trim().toLowerCase();
      const status = document.getElementById("status-filter").value;
      renderOrders(allOrders.filter(function (order) {
        return (!query || order.order_id.toLowerCase().includes(query)) && (!status || order.status === status);
      }));
      document.getElementById("fifo-count").textContent = results[1].length + " regular orders";
      document.getElementById("heap-count").textContent = results[2].length + " urgent orders";
    } catch (error) {
      R.notify(error.message, "error");
      document.getElementById("orders-list").innerHTML = '<tr><td colspan="7" class="empty-cell">Could not load orders.</td></tr>';
    }
  }

  document.getElementById("open-order-modal").addEventListener("click", async function () {
    await loadOptions();
    if (!menu.length) { R.notify("Add an available menu product before creating an order.", "error"); return; }
    document.getElementById("order-item-rows").innerHTML = "";
    document.getElementById("order-urgent").checked = false;
    addLine();
    modal.showModal();
  });
  document.getElementById("close-order-modal").addEventListener("click", function () { modal.close(); });
  document.getElementById("add-order-item").addEventListener("click", function () { addLine(); });
  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    const items = Array.from(document.querySelectorAll(".order-line")).map(function (row) {
      return { menu_item_id: Number(row.querySelector(".line-product").value), quantity: Number(row.querySelector(".line-quantity").value) };
    });
    if (items.some(function (item) { return !item.menu_item_id; })) {
      R.notify("Choose a product for every order line.", "error"); return;
    }
    try {
      await R.api("/api/orders", {
        method: "POST",
        body: {
          table_id: document.getElementById("order-table").value || null,
          urgent: document.getElementById("order-urgent").checked,
          items: items
        }
      });
      modal.close();
      R.notify("Order created and added to the appropriate queue.");
      await refresh();
    } catch (error) { R.notify(error.message, "error"); }
  });
  document.getElementById("order-search").addEventListener("input", refresh);
  document.getElementById("status-filter").addEventListener("change", refresh);
  document.getElementById("undo-button").addEventListener("click", async function () {
    try {
      const result = await R.api("/api/undo", { method: "POST", body: {} });
      R.notify(result.message);
      await refresh();
    } catch (error) { R.notify(error.message, "error"); }
  });
  document.getElementById("dispatch-button").addEventListener("click", async function () {
    try {
      const result = await R.api("/api/queue/dequeue", { method: "POST", body: {} });
      R.notify(result.order.order_id + " moved to Preparing.");
      await refresh();
    } catch (error) { R.notify(error.message, "error"); }
  });
  loadOptions();
  refresh();
}());
