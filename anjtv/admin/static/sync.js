// Commercials and Sync pages (REQ-029): commercial types with file counts (read-only; files live on
// disk), and recent Plex syncs and rebuilds, with buttons to start either. The Sync page also sets
// the background cue-point scan's budget and shows the backlog by cue source (REQ-038).
"use strict";

pages.commercials = async (root) => {
  const data = await api("GET", "/v1/admin/commercial-types");
  root.append(el("h1", {}, "Commercial types"),
    el("p", { class: "muted" }, data.commercials_dir
      ? `Each subfolder of ${data.commercials_dir} is a type. Add or remove videos there; they're picked up at the next rebuild.`
      : "ANJTV_COMMERCIALS_DIR isn't set, so breaks use bumps and filler."));
  if (!data.commercial_types.length) {
    root.append(el("p", { class: "muted" }, "No commercial types yet."));
    return;
  }
  root.append(el("table", { class: "pure-table" },
    el("thead", {}, el("tr", {}, el("th", {}, "Type"), el("th", {}, "Files"), el("th", {}, "Channels"))),
    el("tbody", {}, ...data.commercial_types.map((type) => el("tr", {},
      el("td", {}, type.type_name), el("td", {}, String(type.file_count)),
      el("td", {}, type.channel_numbers.join(", ") || "none"))))));
};

function runName(run) {
  if (run.kind !== "rebuild") return "Sync";
  const mode = (run.summary || {}).mode;
  if (mode === "breaks") return "Refresh breaks";
  return mode === "cues" ? "Move breaks to cue points" : "Rebuild";
}

function runSummary(run) {
  const summary = run.summary || {};
  if (summary.error) return summary.error;
  if (summary.mode === "breaks") return `breaks refreshed: ${summary.total} filler clips swapped`;
  if (summary.mode === "cues") return `breaks moved to cue points in ${summary.total} programs`;
  const channels = summary.channels || [];
  const onAir = channels.filter((c) => c.is_on_air).length;
  const parts = channels.length ? [`${onAir} of ${channels.length} channels on air`] : [];
  if (summary.stored_items !== undefined) parts.push(`${summary.stored_items} Plex items`);
  if ((summary.skipped || []).length) parts.push(`${summary.skipped.length} skipped`);
  return parts.join(", ");
}

const CUE_COUNT_LABELS = [["chapters", "Chapters"], ["black_silence", "Black + silence"],
  ["manual", "Manual"], ["none", "None"], ["not_scanned", "Not scanned"]];
const BUDGET_SOURCES = { console: "set here", env: "from the env file", default: "the default" };

function cueScanSection(settings) {
  const message = el("p", { role: "status", class: "muted" });
  const input = el("input", { type: "number", id: "cue-budget", min: "0", max: "1440", step: "1",
    required: "", value: String(settings.max_minutes) });
  const counts = (data) => el("table", { class: "pure-table" },
    el("thead", {}, el("tr", {}, el("th", {}, "Cue points"), el("th", {}, "Items"))),
    el("tbody", {}, ...CUE_COUNT_LABELS.map(([key, label]) => el("tr", {},
      el("td", {}, label), el("td", {}, String(data.cue_sources[key]))))));
  let table = counts(settings);
  const source = el("span", { class: "muted" }, ` (${BUDGET_SOURCES[settings.max_minutes_source]})`);
  const form = el("form", { class: "pure-form", onsubmit: async (event) => {
    event.preventDefault();
    try {
      const saved = await api("PUT", "/v1/admin/cue-scan-settings", { max_minutes: Number(input.value) });
      source.textContent = ` (${BUDGET_SOURCES[saved.max_minutes_source]})`;
      const fresh = counts(saved);
      table.replaceWith(fresh);
      table = fresh;
      message.textContent = "Saved. The next scan uses it.";
    } catch (problem) {
      message.textContent = problem.message;
    }
  } },
  el("label", { for: "cue-budget" }, "Nightly budget (minutes)"), " ", input, source, " ",
  el("button", { type: "submit", class: "pure-button" }, "Save budget"));
  return el("section", {}, el("h2", {}, "Cue-point scan"),
    el("p", { class: "muted" },
      "After each sync, new and changed files are scanned for natural break points, episodes on " +
      "the next 7 days of schedule first. Each run stops at this budget and continues next time; 0 pauses it."),
    form, message, table);
}

pages.sync = async (root) => {
  root.replaceChildren();
  const [{ sync_runs: runs }, latest, cueSettings] = await Promise.all([
    api("GET", "/v1/sync-runs"), api("GET", "/v1/sync-runs/latest"),
    api("GET", "/v1/admin/cue-scan-settings")]);
  const state = el("p", { role: "status", class: "muted" },
    `Next nightly sync: ${timeText(latest.next_scheduled_at)}. Runs so far: ${latest.run_count}.`);
  const start = (label, body) => {
    const button = el("button", { type: "button", class: "pure-button", onclick: async () => {
      button.disabled = true;
      state.textContent = `${label} started. This can take a few minutes; refresh to see it finish.`;
      try {
        await api("POST", "/v1/admin/rebuilds", body);
        setTimeout(() => pages.sync(root), 1500);
      } catch (problem) {
        state.textContent = problem.message;
        button.disabled = false;
      }
    } }, label);
    return button;
  };
  root.append(el("h1", {}, "Sync runs"),
    el("p", { class: "actions" }, start("Sync from Plex now", { sync: true }), start("Rebuild now", {}),
      start("Refresh breaks", { mode: "breaks" }), start("Move breaks to cue points", { mode: "cues" })),
    el("p", { class: "muted" },
      "Refresh breaks keeps today's schedule and only swaps the filler in its breaks (static becomes the " +
      "commercial placeholder); no show moves. Move breaks to cue points keeps the schedule too and moves " +
      "the breaks of programs not yet started to the cue points scanned so far. Rebuild now makes the " +
      "whole schedule again."),
    state,
    runs.length ? el("table", { class: "pure-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Started"), el("th", {}, "What"), el("th", {}, "Result"))),
      el("tbody", {}, ...runs.map((run) => el("tr", {},
        el("td", {}, timeText(run.started_at)),
        el("td", {}, `${runName(run)} (${run.trigger})`),
        el("td", {}, run.status, el("br"), el("span", { class: "muted" }, runSummary(run)))))))
      : el("p", { class: "muted" }, "No sync or rebuild has run yet."),
    cueScanSection(cueSettings));
};
