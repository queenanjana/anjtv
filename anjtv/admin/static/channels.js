// Channels page (REQ-029): list the line-up, add, edit, renumber, disable or delete a channel, and
// start a rebuild. Saves go to /v1/admin/channels and are validated there like config/anjtv.toml.
"use strict";

const LIST_FIELDS = [
  ["plex.genres", "Plex genres"], ["plex.labels", "Plex labels"], ["plex.titles", "Exact titles"],
  ["title_patterns", "Title patterns"], ["exclude_title_patterns", "Exclude title patterns"],
  ["folders", "Folders"], ["categories", "Categories"], ["exclude_categories", "Exclude categories"],
];

function splitList(text) {
  return text.split(/[,\n]/).map((part) => part.trim()).filter(Boolean);
}

function field(id, label, input, hint) {
  input.id = id;
  return el("div", { class: "field" }, el("label", { for: id }, label), input,
    hint ? el("small", { class: "muted" }, hint) : "");
}

function textInput(value, attributes = {}) {
  return el("input", { type: "text", value: value ?? "", ...attributes });
}

function select(value, options) {
  const node = el("select", {}, ...options.map(([v, text]) => el("option", { value: v }, text)));
  node.value = value;
  return node;
}

function getPath(channel, path) {
  return path.split(".").reduce((value, key) => (value ? value[key] : undefined), channel);
}

function windowsText(windows) {
  return windows.map((w) => `${w.start} to ${w.end}`).join("\n");
}

function parseWindows(text) {
  return text.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
    const [start, end] = line.split(/\s*(?:to|-|–)\s*(?=\d\d-\d\d$)/);
    return { start: (start || "").trim(), end: (end || "").trim() };
  });
}

function commercialsMode(commercials) {
  if (commercials === true) return "all";
  if (commercials === false) return "none";
  return "chosen";
}

function commercialsText(commercials) {
  if (Array.isArray(commercials)) return commercials.join(", ");
  if (commercials && typeof commercials === "object") {
    return Object.entries(commercials).map(([type, weight]) => `${type}=${weight}`).join(", ");
  }
  return "";
}

function parseCommercials(mode, text) {
  if (mode === "all") return true;
  if (mode === "none") return false;
  const parts = splitList(text);
  if (!parts.some((part) => part.includes("="))) return parts;
  return Object.fromEntries(parts.map((part) => {
    const [type, weight] = part.split("=").map((s) => s.trim());
    return [type, Number(weight || 1)];
  }));
}

function parseYears(text) {
  const match = text.trim().match(/^(\d{4})(?:\s*(?:-|–|to)\s*(\d{4}))?$/);
  if (!match) return text.trim() ? [text.trim()] : [];  // the server names the field
  return match[2] ? [Number(match[1]), Number(match[2])] : [Number(match[1])];
}

// One form for add and edit; `channel` is null for a new one.
function channelForm(root, channel, onDone) {
  const c = channel || { enabled: true, when_inactive: "off_air", availability: [], plex: {},
    slot_minutes: 30, commercials: true };
  const inputs = {
    number: textInput(channel ? channel.channel_number : "", { inputmode: "numeric", required: "" }),
    name: textInput(c.name, { required: "", maxlength: "80" }),
    enabled: el("input", { type: "checkbox" }),
    when_inactive: select(c.when_inactive, [["off_air", "Show as off air"], ["hidden", "Hide from TVs"]]),
    availability: el("textarea", { rows: "2" }),
    library: textInput(getPath(c, "plex.library")),
    collection: textInput(getPath(c, "plex.collection")),
    years: textInput((getPath(c, "plex.years") || []).join("-")),
    slot: select(String(c.slot_minutes), [["15", "15 minutes"], ["30", "30 minutes"], ["60", "60 minutes"]]),
    commercials_mode: select(commercialsMode(c.commercials),
      [["all", "Every type"], ["chosen", "Chosen types"], ["none", "No commercials"]]),
    commercials: textInput(commercialsText(c.commercials)),
  };
  inputs.enabled.checked = c.enabled;
  inputs.availability.value = windowsText(c.availability || []);
  const lists = Object.fromEntries(LIST_FIELDS.map(([path]) =>
    [path, textInput((getPath(c, path) || []).join(", "))]));
  const error = el("div", { class: "error", role: "alert", hidden: "" });

  const body = () => {
    const plex = { ...(channel ? channel.plex : {}) };
    for (const [key, value] of [["library", inputs.library.value.trim()],
      ["collection", inputs.collection.value.trim()]]) {
      if (value) plex[key] = value; else delete plex[key];
    }
    const years = parseYears(inputs.years.value);
    if (years.length) plex.years = years; else delete plex.years;
    const out = {
      channel_number: /^\d+$/.test(inputs.number.value.trim()) ? Number(inputs.number.value) : inputs.number.value,
      name: inputs.name.value.trim(), enabled: inputs.enabled.checked, when_inactive: inputs.when_inactive.value,
      availability: parseWindows(inputs.availability.value), slot_minutes: Number(inputs.slot.value),
      commercials: parseCommercials(inputs.commercials_mode.value, inputs.commercials.value),
    };
    for (const [path] of LIST_FIELDS) {
      const values = splitList(lists[path].value);
      if (path.startsWith("plex.")) {
        const key = path.slice(5);
        if (values.length) plex[key] = values; else delete plex[key];
      } else out[path] = values;
    }
    out.plex = plex;
    return out;
  };

  const showError = (problem) => {
    error.replaceChildren(el("p", {}, "Not saved. Fix these and save again:"),
      el("ul", {}, ...(problem.errors || [{ message: problem.message }]).map((e) =>
        el("li", {}, e.field ? `${e.field}: ${e.message}` : e.message))));
    error.hidden = false;
    error.scrollIntoView({ block: "nearest" });
  };

  const form = el("form", { class: "pure-form pure-form-stacked channel-form", onsubmit: async (event) => {
    event.preventDefault();
    try {
      if (channel) await api("PATCH", `/v1/admin/channels/${channel.channel_number}`, body());
      else await api("POST", "/v1/admin/channels", body());
      onDone();
    } catch (problem) {
      showError(problem);
    }
  } },
    el("h2", {}, channel ? `Edit ${channel.channel_number} ${channel.name}` : "Add channel"),
    error,
    el("fieldset", {}, el("legend", {}, "Channel"),
      field("ch-number", "Number", inputs.number), field("ch-name", "Name", inputs.name),
      el("label", { class: "pure-checkbox", for: "ch-enabled" }, inputs.enabled, " Enabled"),
      field("ch-when-inactive", "When off season or disabled", inputs.when_inactive),
      field("ch-availability", "On-air windows", inputs.availability,
        "One per line, month-day, e.g. 11-15 to 12-31 (may wrap the new year). Empty: all year.")),
    el("fieldset", {}, el("legend", {}, "Content"),
      field("ch-library", "Plex library", inputs.library), field("ch-collection", "Plex collection", inputs.collection),
      field("ch-years", "Years", inputs.years, "e.g. 1985-1999"),
      ...LIST_FIELDS.map(([path, label]) => field(`ch-${path.replace(".", "-")}`, label, lists[path],
        "Comma-separated")),
      field("ch-slot", "Slot length", inputs.slot)),
    el("fieldset", {}, el("legend", {}, "Commercials"),
      field("ch-commercials-mode", "Commercials", inputs.commercials_mode),
      field("ch-commercials", "Commercial types and weights", inputs.commercials,
        "e.g. christmas=3, 90s=1 or 70s, 80s (equal weights)")),
    el("div", { class: "actions" },
      el("button", { type: "submit", class: "pure-button pure-button-primary" }, "Save"),
      el("button", { type: "button", class: "pure-button", onclick: onDone }, "Cancel")));
  inputs.enabled.id = "ch-enabled";

  if (channel) {
    const confirmDelete = el("span", { hidden: "" }, `Delete channel ${channel.channel_number} for good? `,
      el("button", { type: "button", class: "pure-button danger", onclick: async () => {
        try {
          await api("DELETE", `/v1/admin/channels/${channel.channel_number}`);
          onDone();
        } catch (problem) {
          showError(problem);
        }
      } }, "Confirm"));
    form.append(el("div", { class: "actions" },
      el("button", { type: "button", class: "pure-button", onclick: () => { confirmDelete.hidden = false; } },
        "Delete channel"), " ", confirmDelete));
  }
  root.replaceChildren(form);
  inputs.number.focus();
}

function channelState(channel) {
  if (channel.is_on_air === null) return "not built yet";
  if (channel.is_on_air) return "on air";
  return (channel.hidden ? "hidden: " : "off air: ") + (channel.off_air_reasons || []).join("; ");
}

async function rebuildSection() {
  const state = el("span", { class: "muted", role: "status" });
  const showLatest = async () => {
    const run = await api("GET", "/v1/sync-runs/latest");
    state.textContent = run.started_at
      ? `Last ${run.kind === "rebuild" ? "rebuild" : "sync"}: ${run.status}, started ${timeText(run.started_at)}`
      : "No sync or rebuild has run yet.";
    return run;
  };
  const button = el("button", { type: "button", class: "pure-button", onclick: async () => {
    button.disabled = true;
    state.textContent = "Rebuilding… this can take a few minutes.";
    try {
      await api("POST", "/v1/admin/rebuilds", { wait: true });
      await showLatest();
      await pages.channels(document.getElementById("page"));
    } catch (problem) {
      state.textContent = problem.message;
    } finally {
      button.disabled = false;
    }
  } }, "Rebuild now");
  await showLatest();
  return el("p", { class: "rebuild" }, button, " ", state);
}

pages.channels = async (root) => {
  root.replaceChildren();
  const { channels } = await api("GET", "/v1/admin/channels");
  const back = () => { history.replaceState(null, "", "/admin/channels"); pages.channels(root); };
  const edit = new URLSearchParams(location.search).get("edit");
  if (edit !== null) {
    const channel = channels.find((c) => String(c.channel_number) === edit);
    if (channel) return channelForm(root, channel, back);
  }
  const list = el("ul", { class: "channel-list" }, ...channels.map((channel) => el("li", {},
    el("a", { href: `/admin/channels?edit=${channel.channel_number}`, onclick: (event) => {
      event.preventDefault();
      history.pushState(null, "", `/admin/channels?edit=${channel.channel_number}`);
      channelForm(root, channel, back);
    } }, `${channel.channel_number} ${channel.name}`),
    el("span", { class: "muted" }, ` · ${channel.enabled ? "" : "disabled · "}${channelState(channel)}`))));
  root.append(el("h1", {}, "Channels"),
    el("p", {}, el("button", { type: "button", class: "pure-button pure-button-primary",
      onclick: () => channelForm(root, null, back) }, "Add channel")),
    await rebuildSection(),
    el("p", { class: "muted" }, "Changes reach the TVs after the next rebuild (daily, or Rebuild now)."),
    channels.length ? list : el("p", { class: "muted" }, "No channels yet."));
};
