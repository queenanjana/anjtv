// Cue points page (REQ-039): one media item's commercial-break cue points on a timeline. The admin
// edits the times (H:MM:SS.mmm) and saves them as an override, which scans keep, or removes the
// override and rescans the file. Opened from a Content row: /admin/cue-points?media_item_id=N.
// A scanned item also lists the fades and chapter markers its scan found; an unscanned one shows
// no times, only "Not scanned" and Scan now (SPEC-003 revision 4).
"use strict";

const CUE_SOURCE_NAMES = { chapters: "Chapters", black_silence: "Black + silence", manual: "Manual",
  none: "None", not_scanned: "Not scanned" };

function cueText(ms) {
  const pad = (n, width = 2) => String(n).padStart(width, "0");
  const hours = Math.floor(ms / 3600000);
  return `${hours}:${pad(Math.floor(ms / 60000) % 60)}:${pad(Math.floor(ms / 1000) % 60)}.${pad(ms % 1000, 3)}`;
}

function cueMs(text) {
  const match = /^\s*(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:\.(\d{1,3}))?\s*$/.exec(text);
  if (!match) return null;
  const [, h = "0", m, s, frac = "0"] = match;
  return ((Number(h) * 60 + Number(m)) * 60 + Number(s)) * 1000 + Number(frac.padEnd(3, "0"));
}

function cueTimeline(times, durationMs, fades = []) {
  const bar = el("div", { class: "timeline", role: "img",
    "aria-label": `${times.length} cue points and ${fades.length} fades along the episode` });
  if (!durationMs) return bar;
  const mark = (ms, cls) => {
    if (ms === null || ms <= 0 || ms >= durationMs) return;
    bar.append(el("span", { class: cls, style: `left: ${(100 * ms) / durationMs}%`, title: cueText(ms) }));
  };
  for (const ms of fades) mark(ms, "fade-mark");
  for (const ms of times) mark(ms, "cue-mark");
  return bar;
}

function foundList(name, times) {
  return el("div", {}, el("h2", {}, name),
    times.length ? el("ul", { class: "found", "aria-label": name }, ...times.map((ms) => el("li", {}, cueText(ms))))
      : el("p", { class: "muted" }, "None found."));
}

pages["cue-points"] = async (root) => {
  const id = new URLSearchParams(location.search).get("media_item_id");
  const path = `/v1/admin/media-items/${encodeURIComponent(id)}`;
  const message = el("p", { role: "status", class: "muted" });
  const show = (data) => {
    if (data.scan_status === "not_scanned") {
      showUnscanned(data);
      return;
    }
    const times = [...data.cue_times_ms];
    const title = data.show_title ? `${data.show_title} · ${data.title}` : data.title;
    const badges = el("p", { class: "tags" },
      el("span", { class: "tag" }, `Source: ${CUE_SOURCE_NAMES[data.source] || data.source}`),
      data.admin_override ? el("span", { class: "tag override" }, "Admin override") : "",
      data.file_changed ? el("span", { class: "tag warning" },
        data.admin_override ? "File changed since override" : "File changed since scan") : "");
    const timeline = el("div");
    const list = el("ol", { class: "cues" });
    const redraw = () => timeline.replaceChildren(cueTimeline(times, data.duration_ms, data.fade_times_ms));
    const drawList = () => {
      list.replaceChildren(...times.map((ms, index) => {
        const input = el("input", { type: "text", id: `cue-${index + 1}`, value: ms === null ? "" : cueText(ms),
          placeholder: "H:MM:SS.mmm", oninput: () => { times[index] = cueMs(input.value); redraw(); } });
        return el("li", {}, el("label", { for: input.id }, `Cue ${index + 1}`), " ", input, " ",
          el("button", { type: "button", class: "pure-button", "aria-label": `Remove time ${index + 1}`,
            onclick: () => { times.splice(index, 1); drawList(); redraw(); } }, "Remove"));
      }));
    };
    drawList();
    redraw();
    const busy = (button, work) => async () => {
      button.disabled = true;
      message.textContent = "";
      try {
        await work();
      } catch (problem) {
        message.textContent = problem.message;
      } finally {
        button.disabled = false;
      }
    };
    const refresh = (next, text) => { root.replaceChildren(); show(next); message.textContent = text; };
    const add = el("button", { type: "button", class: "pure-button" }, "Add cue");
    add.addEventListener("click", () => { times.push(null); drawList(); list.querySelector("li:last-child input").focus(); });
    const save = el("button", { type: "button", class: "pure-button pure-button-primary" }, "Save as override");
    save.addEventListener("click", busy(save, async () => {
      if (times.includes(null)) throw new Error("Write each cue time as H:MM:SS.mmm.");
      refresh(await api("PUT", `${path}/cue-points`, { cue_times_ms: [...times].sort((a, b) => a - b) }),
        "Saved. Schedules built from now on use these times.");
    }));
    const rescan = el("button", { type: "button", class: "pure-button" },
      data.admin_override ? "Remove override and rescan" : "Rescan now");
    rescan.addEventListener("click", busy(rescan, async () => {
      message.textContent = "Scanning the file…";
      refresh(await api("POST", `${path}/cue-scans`), "Scanned.");
    }));
    root.append(el("h1", {}, "Cue points"), el("p", {}, title),
      el("p", { class: "muted" }, `Length ${data.duration_ms ? cueText(data.duration_ms) : "unknown"} · ` +
        `last scanned ${timeText(data.scanned_at)}`),
      badges, timeline, list, el("p", { class: "actions" }, add, save, rescan), message,
      foundList("Fades", data.fade_times_ms), foundList("Chapters", data.chapter_times_ms),
      el("p", {}, el("a", { href: "/admin/content" }, "Back to Content")));
  };
  const showUnscanned = (data) => {
    const title = data.show_title ? `${data.show_title} · ${data.title}` : data.title;
    const scanNow = el("button", { type: "button", class: "pure-button pure-button-primary" }, "Scan now");
    scanNow.addEventListener("click", async () => {
      scanNow.disabled = true;
      message.textContent = "Scanning the file…";
      try {
        const next = await api("POST", `${path}/cue-scans`);
        root.replaceChildren();
        show(next);
        message.textContent = "Scanned.";
      } catch (problem) {
        message.textContent = problem.message;
        scanNow.disabled = false;
      }
    });
    root.append(el("h1", {}, "Cue points"), el("p", {}, title),
      el("p", { class: "tags" }, el("span", { class: "tag warning" }, "Not scanned")),
      el("p", { class: "muted" }, "This episode hasn't been scanned, so it has no cue points. " +
        "Its break time comes after the episode until it is scanned."),
      el("p", { class: "actions" }, scanNow), message,
      el("p", {}, el("a", { href: "/admin/content" }, "Back to Content")));
  };
  show(await api("GET", `${path}/cue-points`));
};
