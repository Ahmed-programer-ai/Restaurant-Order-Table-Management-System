(function () {
  const R = window.Restaurant;
  function row(order) {
    return "<tr><td><span class=\"order-id\">" + R.escapeHtml(order.order_id) + (order.urgent ? '<span class="urgent-label">URGENT</span>' : "") +
      "</span></td><td>" + R.escapeHtml(order.table_name || "—") + "</td><td><span class=\"item-summary\">" + R.formatItems(order) +
      "</span></td><td>" + R.time(order.created_at) + "</td><td>" + R.money(order.total) + "</td><td>" + R.badge(order.status) + "</td></tr>";
  }
  async function load() {
    try {
      const [data, priority] = await Promise.all([R.api("/api/dashboard"), R.api("/api/priority-queue")]);
      document.getElementById("total-orders").textContent = data.total_orders;
      ["Pending", "Preparing", "Ready", "Delivered"].forEach(function (status) {
        document.getElementById("count-" + status.toLowerCase()).textContent = data.orders_by_status[status] || 0;
      });
      document.getElementById("available-tables").textContent = data.available_tables;
      document.getElementById("occupied-tables").textContent = data.occupied_tables;
      document.getElementById("urgent-count").textContent = priority.length;
      document.getElementById("recent-orders").innerHTML = data.recent_orders.length ?
        data.recent_orders.map(row).join("") : '<tr><td colspan="6" class="empty-cell">No orders yet. Create your first order.</td></tr>';
    } catch (error) {
      R.notify(error.message, "error");
      document.getElementById("recent-orders").innerHTML = '<tr><td colspan="6" class="empty-cell">Could not load dashboard data.</td></tr>';
    }
  }
  load();
  window.setInterval(load, 15000);
}());
