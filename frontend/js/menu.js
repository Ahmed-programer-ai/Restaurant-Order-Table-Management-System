(function () {
  const R = window.Restaurant;
  let categories = [];
  let products = [];
  let editingId = null;
  const productModal = document.getElementById("product-modal");
  const categoryModal = document.getElementById("category-modal");

  function categorySelects() {
    const options = categories.map(function (category) {
      return '<option value="' + category.id + '">' + R.escapeHtml(category.name) + "</option>";
    }).join("");
    document.getElementById("category-filter").innerHTML = '<option value="">All categories</option>' + options;
    document.getElementById("product-category").innerHTML = options;
    document.getElementById("category-parent").innerHTML = '<option value="">Top-level category</option>' + options;
  }

  function visibleProducts() {
    const query = document.getElementById("menu-search").value.trim().toLowerCase();
    const category = document.getElementById("category-filter").value;
    const values = products.filter(function (product) {
      return (!query || product.name.toLowerCase().includes(query)) &&
        (!category || String(product.category_id) === category);
    });
    document.getElementById("menu-count").textContent = values.length + " products";
    const tbody = document.getElementById("menu-list");
    tbody.innerHTML = values.length ? values.map(function (product) {
      return "<tr><td><span class=\"order-id\">" + R.escapeHtml(product.name) + "</span></td><td>" +
        R.escapeHtml(product.category) + "</td><td>" + R.money(product.price) + "</td><td>" +
        (product.available ? '<span class="badge status-ready">Available</span>' : '<span class="badge badge-neutral">Hidden</span>') +
        '</td><td><div class="row-actions"><button class="icon-action edit-product" data-id="' + product.id +
        '">Edit</button><button class="icon-action toggle-product" data-id="' + product.id + '" data-available="' +
        product.available + '">' + (product.available ? "Hide" : "Show") +
        '</button><button class="icon-action delete-product" data-id="' + product.id + '">Delete</button></div></td></tr>';
    }).join("") : '<tr><td colspan="5" class="empty-cell">No products in this category.</td></tr>';

    tbody.querySelectorAll(".edit-product").forEach(function (button) {
      button.addEventListener("click", function () {
        const product = products.find(function (item) { return item.id === Number(button.dataset.id); });
        editingId = product.id;
        document.getElementById("product-modal-title").textContent = "Edit product";
        document.getElementById("product-name").value = product.name;
        document.getElementById("product-price").value = product.price;
        document.getElementById("product-category").value = product.category_id;
        productModal.showModal();
      });
    });
    tbody.querySelectorAll(".toggle-product").forEach(function (button) {
      button.addEventListener("click", async function () {
        const product = products.find(function (item) { return item.id === Number(button.dataset.id); });
        try {
          await R.api("/api/menu/" + product.id, { method: "PUT", body: { available: !product.available } });
          R.notify(product.available ? "Product hidden from ordering." : "Product is available for ordering.");
          await load();
        } catch (error) { R.notify(error.message, "error"); }
      });
    });
    tbody.querySelectorAll(".delete-product").forEach(function (button) {
      button.addEventListener("click", async function () {
        const product = products.find(function (item) { return item.id === Number(button.dataset.id); });
        if (!window.confirm("Delete " + product.name + " from the menu?")) return;
        try {
          await R.api("/api/menu/" + product.id, { method: "DELETE" });
          R.notify("Product deleted.");
          await load();
        } catch (error) { R.notify(error.message, "error"); }
      });
    });
  }

  function renderTree(tree) {
    const roots = tree.filter(function (node) { return node.parent_id === null; });
    document.getElementById("category-tree").innerHTML = roots.map(function (root) {
      const children = tree.filter(function (node) { return node.parent_id === root.id; });
      return '<div class="tree-root"><strong>' + R.escapeHtml(root.name) + '</strong><div class="tree-children">' +
        (children.length ? children.map(function (child) {
          const grandchildren = tree.filter(function (node) { return node.parent_id === child.id; });
          return '<div class="tree-child">' + R.escapeHtml(child.name) +
            (grandchildren.length ? " · " + grandchildren.map(function (item) { return R.escapeHtml(item.name); }).join(", ") : "") +
            "</div>";
        }).join("") : '<span class="muted small">No subcategories</span>') + "</div></div>";
    }).join("") || "No categories yet.";
  }

  async function load() {
    try {
      const results = await Promise.all([R.api("/api/menu"), R.api("/api/menu/categories"), R.api("/api/menu/tree")]);
      products = results[0];
      categories = results[1];
      categorySelects();
      visibleProducts();
      renderTree(results[2]);
    } catch (error) { R.notify(error.message, "error"); }
  }

  document.getElementById("menu-search").addEventListener("input", visibleProducts);
  document.getElementById("category-filter").addEventListener("change", visibleProducts);
  document.getElementById("add-product-button").addEventListener("click", function () {
    editingId = null;
    document.getElementById("product-modal-title").textContent = "Add product";
    document.getElementById("product-form").reset();
    productModal.showModal();
  });
  document.getElementById("close-product-modal").addEventListener("click", function () { productModal.close(); });
  document.getElementById("product-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const body = {
      name: document.getElementById("product-name").value,
      price: Number(document.getElementById("product-price").value),
      category_id: Number(document.getElementById("product-category").value)
    };
    try {
      await R.api(editingId ? "/api/menu/" + editingId : "/api/menu", {
        method: editingId ? "PUT" : "POST",
        body: body
      });
      productModal.close();
      R.notify(editingId ? "Product updated." : "Product added.");
      await load();
    } catch (error) { R.notify(error.message, "error"); }
  });
  document.getElementById("add-category-button").addEventListener("click", function () { categoryModal.showModal(); });
  document.getElementById("close-category-modal").addEventListener("click", function () { categoryModal.close(); });
  document.getElementById("category-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const parent = document.getElementById("category-parent").value;
    try {
      await R.api("/api/menu/categories", {
        method: "POST",
        body: { name: document.getElementById("category-name").value, parent_id: parent || null }
      });
      categoryModal.close();
      event.target.reset();
      R.notify("Category added to the menu tree.");
      await load();
    } catch (error) { R.notify(error.message, "error"); }
  });
  load();
}());
