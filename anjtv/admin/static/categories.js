// Categories page (REQ-028): create and delete anjtv's own categories. Items are put into them on
// the Content page; channels pick them with `categories` / `exclude_categories`.
"use strict";

pages.categories = async (root) => {
  root.replaceChildren();
  const { categories } = await api("GET", "/v1/admin/categories");
  const message = el("p", { role: "status" });
  const name = el("input", { type: "text", id: "new-category", required: "", maxlength: "64",
    pattern: "[a-z0-9][a-z0-9_\\-]*", placeholder: "e.g. christmas-movie" });
  const create = el("form", { class: "pure-form", onsubmit: async (event) => {
    event.preventDefault();
    try {
      await api("POST", "/v1/admin/categories", { category_name: name.value.trim() });
      await pages.categories(root);
    } catch (problem) {
      message.textContent = problem.message;
      message.className = "error";
    }
  } }, el("label", { for: "new-category" }, "New category"), " ", name, " ",
    el("button", { type: "submit", class: "pure-button pure-button-primary" }, "Create"),
    el("small", { class: "muted", style: "display:block" }, "Lower-case letters, digits, - and _."));

  const rows = categories.map((category) => {
    const confirm = el("span", { hidden: "" }, " Remove it from every item? ",
      el("button", { type: "button", class: "pure-button danger", onclick: async () => {
        const result = await api("DELETE", `/v1/admin/categories/${encodeURIComponent(category.category_name)}`);
        await pages.categories(root);
        const used = result.affected_channel_numbers;
        root.prepend(el("p", { role: "status" }, `Deleted ${category.category_name}. ` + (used.length
          ? `Channels that named it: ${used.join(", ")}. Edit them on the Channels page.` : "No channel named it.")));
      } }, "Confirm"));
    return el("tr", {},
      el("td", {}, el("a", { href: `/admin/content?category=${encodeURIComponent(category.category_name)}` },
        category.category_name)),
      el("td", {}, `${category.media_item_count} items`),
      el("td", {}, el("button", { type: "button", class: "pure-button",
        "aria-label": `Delete ${category.category_name}`, onclick: () => { confirm.hidden = false; } }, "Delete"),
      confirm));
  });
  root.append(el("h1", {}, "Categories"), create, message,
    rows.length ? el("table", { class: "pure-table" }, el("tbody", {}, ...rows))
      : el("p", { class: "muted" }, "No categories yet."));
};
