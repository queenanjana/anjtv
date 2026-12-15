// Content page (REQ-029, REQ-028): search and filter synced media, select items and add or remove
// a category for all of them at once. Selections survive a new search until applied or cleared.
// Each item shows where its commercial breaks go (cue source, REQ-038, REQ-039) and whether it has
// been scanned (SPEC-003 revision 4).
"use strict";

const PAGE_SIZE = 50;
const CUE_SOURCES = [
  ["chapters", "Chapters"], ["black_silence", "Black + silence"], ["manual", "Manual"],
  ["none", "None"], ["not_scanned", "Not scanned"]];
const cueLabel = (source) => (CUE_SOURCES.find(([value]) => value === source) || [source, source])[1];

function contentFilters(categories, channels) {
  const params = new URLSearchParams(location.search);
  const option = (value, text) => el("option", { value }, text);
  const inputs = {
    query: el("input", { type: "search", id: "c-query", value: params.get("query") || "",
      placeholder: "Title or show" }),
    year: el("input", { type: "text", id: "c-year", inputmode: "numeric", value: params.get("year") || "" }),
    collection: el("input", { type: "text", id: "c-collection", value: params.get("collection") || "" }),
    genre: el("input", { type: "text", id: "c-genre", value: params.get("genre") || "" }),
    category: el("select", { id: "c-category" }, option("", "Any"),
      ...categories.map((c) => option(c.category_name, c.category_name))),
    channel_number: el("select", { id: "c-channel" }, option("", "Any"),
      ...channels.map((c) => option(String(c.channel_number), `${c.channel_number} ${c.name}`))),
    cue_source: el("select", { id: "c-cue" }, option("", "Any"),
      option("none,not_scanned", "None or not scanned (breaks at end)"),
      ...CUE_SOURCES.map(([value, text]) => option(value, text))),
    scan_status: el("select", { id: "c-scan" }, option("", "All"), option("scanned", "Scanned"),
      option("not_scanned", "Unscanned")),
  };
  inputs.category.value = params.get("category") || "";
  inputs.channel_number.value = params.get("channel_number") || "";
  inputs.cue_source.value = params.get("cue_source") || "";
  inputs.scan_status.value = params.get("scan_status") || "";
  const labelled = (id, text, input) => el("div", { class: "field" }, el("label", { for: id }, text), input);
  const form = el("form", { class: "pure-form pure-form-stacked filters", onsubmit: (e) => e.preventDefault() },
    labelled("c-query", "Search", inputs.query),
    el("details", {}, el("summary", {}, "Filters"),
      labelled("c-year", "Year", inputs.year), labelled("c-collection", "Plex collection", inputs.collection),
      labelled("c-genre", "Plex genre", inputs.genre), labelled("c-category", "Category", inputs.category),
      labelled("c-channel", "Channel", inputs.channel_number),
      labelled("c-cue", "Cue points", inputs.cue_source), labelled("c-scan", "Scan", inputs.scan_status)));
  const values = () => Object.fromEntries(Object.entries(inputs)
    .map(([key, input]) => [key, input.value.trim()]).filter(([, value]) => value));
  return { form, inputs, values };
}

function itemLabel(item) {
  if (item.media_type === "episode") {
    const code = `S${String(item.season_number ?? 0).padStart(2, "0")}E${String(item.episode_number ?? 0).padStart(2, "0")}`;
    return `${item.show_title} ${code} · ${item.title}`;
  }
  return item.year ? `${item.title} (${item.year})` : item.title;
}

pages.content = async (root) => {
  const [{ categories }, { channels }] = await Promise.all([
    api("GET", "/v1/admin/categories"), api("GET", "/v1/admin/channels")]);
  const filters = contentFilters(categories, channels);
  const selected = new Set();
  let page = 1;
  const results = el("div", { "aria-live": "polite" });
  const count = el("span", { class: "muted" });
  const message = el("p", { role: "status", class: "muted" });
  const categoryOptions = (label) => [el("option", { value: "" }, label),
    ...categories.map((c) => el("option", { value: c.category_name }, c.category_name))];
  const addSelect = el("select", { id: "c-add" }, ...categoryOptions("—"));
  const removeSelect = el("select", { id: "c-remove" }, ...categoryOptions("—"));
  const showCount = () => { count.textContent = `${selected.size} selected`; };

  const load = async () => {
    const params = new URLSearchParams({ ...filters.values(), page, page_size: PAGE_SIZE });
    const data = await api("GET", `/v1/admin/media-items?${params}`);
    const rows = data.media_items.map((item) => {
      const box = el("input", { type: "checkbox", "aria-label": `Select item: ${itemLabel(item)}`,
        onchange: () => { if (box.checked) selected.add(item.media_item_id); else selected.delete(item.media_item_id);
          showCount(); } });
      box.checked = selected.has(item.media_item_id);
      const scanned = item.scan_status === "scanned";
      return el("li", {}, el("label", {}, box, " ", itemLabel(item)),
        el("span", { class: scanned ? "tag" : "tag warning" }, scanned ? "Scanned" : "Unscanned"),
        el("span", { class: "cue muted", title: "Where its commercial breaks go" }, `Cue points: ${cueLabel(item.cue_source)}`),
        el("a", { href: `/admin/cue-points?media_item_id=${item.media_item_id}`, class: "cue-link" }, "Cue points"),
        item.categories.length ? el("span", { class: "tags" }, ...item.categories.map((c) => el("span", { class: "tag" }, c))) : "");
    });
    const pager = el("p", { class: "actions" },
      el("span", { class: "muted" }, `${data.total} items · page ${data.page}`),
      page > 1 ? el("button", { type: "button", class: "pure-button", onclick: () => { page -= 1; load(); } }, "Previous") : "",
      data.has_more ? el("button", { type: "button", class: "pure-button", onclick: () => { page += 1; load(); } }, "Next") : "");
    results.replaceChildren(rows.length ? el("ul", { class: "items" }, ...rows)
      : el("p", { class: "muted" }, "Nothing matches. Run a Plex sync if items are missing."), pager);
  };

  let timer;
  const reload = () => { clearTimeout(timer); timer = setTimeout(() => { page = 1; load(); }, 250); };
  for (const input of Object.values(filters.inputs)) input.addEventListener("input", reload);

  const apply = el("button", { type: "button", class: "pure-button pure-button-primary", onclick: async () => {
    if (!selected.size || (!addSelect.value && !removeSelect.value)) {
      message.textContent = "Select items and a category to add or remove.";
      return;
    }
    try {
      await api("POST", "/v1/admin/category-assignments", { media_item_ids: [...selected],
        add: addSelect.value ? [addSelect.value] : [], remove: removeSelect.value ? [removeSelect.value] : [] });
      message.textContent = `Updated ${selected.size} items.`;
      selected.clear();
      showCount();
      await load();
    } catch (problem) {
      message.textContent = problem.message;
    }
  } }, "Apply");
  const clear = el("button", { type: "button", class: "pure-button", onclick: () => {
    selected.clear(); showCount(); load(); } }, "Clear selection");
  showCount();
  root.append(el("h1", {}, "Content"), filters.form,
    el("div", { class: "bulk pure-form" }, count,
      el("label", { for: "c-add" }, "Add category"), addSelect,
      el("label", { for: "c-remove" }, "Remove category"), removeSelect, apply, clear),
    message, results);
  await load();
};
