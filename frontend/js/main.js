(function () {
  const statusClasses = {
    Pending: "status-pending",
    Preparing: "status-preparing",
    Ready: "status-ready",
    Delivered: "status-delivered"
  };

  async function api(path, options) {
    const config = Object.assign({ headers: {} }, options || {});
    if (config.body && typeof config.body !== "string") {
      config.headers["Content-Type"] = "application/json";
      config.body = JSON.stringify(config.body);
    }
    const response = await fetch(path, config);
    const payload = await response.json().catch(function () { return {}; });
    if (!response.ok) throw new Error(payload.error || "Request failed (" + response.status + ").");
    return payload;
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (character) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character];
    });
  }

  function money(value) {
    return "$" + Number(value || 0).toFixed(2);
  }

  function time(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function badge(status) {
    return '<span class="badge ' + (statusClasses[status] || "badge-neutral") + '">' + escapeHtml(status) + "</span>";
  }

  function notify(message, type) {
    const region = document.getElementById("toast-region");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = "toast" + (type === "error" ? " error" : "");
    toast.textContent = message;
    region.appendChild(toast);
    window.setTimeout(function () { toast.remove(); }, 3500);
  }

  function formatItems(order) {
    return (order.items || []).map(function (item) {
      return escapeHtml(item.name) + " × " + item.quantity;
    }).join(", ");
  }

  document.querySelectorAll(".side-nav .nav-link").forEach(function (link) {
    if (link.getAttribute("href") === window.location.pathname) link.classList.add("active");
  });

  window.Restaurant = { api, escapeHtml, money, time, badge, notify, formatItems };
}());
