// anjtv admin console (REQ-029). Plain JS: one shell page; each page script adds a render function to `pages`.
"use strict";

const pages = {};

async function api(method, path, body) {
  const options = { method, headers: {}, credentials: "same-origin" };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (response.status === 401) {
    location.href = "/admin/login?next=" + encodeURIComponent(location.pathname);
    throw new Error("signed out");
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const error = new Error(problem.detail || problem.title || response.statusText);
    error.errors = problem.errors;  // [{field, message}] for a refused save
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  node.append(...children);
  return node;
}

function timeText(stamp) {
  return stamp ? new Date(stamp).toLocaleString() : "never";
}

// Devices (REQ-021, REQ-022): approve TVs waiting to pair, and revoke paired ones; invite email (REQ-034).
pages.devices = async (root) => {
  root.append(el("h1", {}, "Devices"));
  const pendingSection = el("section", { "aria-labelledby": "pending-heading" },
    el("h2", { id: "pending-heading" }, "Waiting to pair"));
  const devicesSection = el("section", { "aria-labelledby": "devices-heading" },
    el("h2", { id: "devices-heading" }, "Paired TVs"));
  root.append(pendingSection, devicesSection);

  const [{ pairings }, { devices }] = await Promise.all([
    api("GET", "/v1/device-pairings"), api("GET", "/v1/devices")]);
  const refresh = () => { root.replaceChildren(); return pages.devices(root); };

  if (!pairings.length) {
    pendingSection.append(el("p", { class: "muted" },
      "No TV is waiting. Open anjtv on the TV, enter this server's address, and its code appears here."));
  }
  for (const pairing of pairings) {
    const name = el("input", { type: "text", required: "", maxlength: "80", value: "Living room TV",
      id: `name-${pairing.pairing_id}`, "aria-label": `Name for code ${pairing.pairing_code}` });
    const error = el("p", { class: "error", role: "alert", hidden: "" });
    const form = el("form", { class: "pure-form pairing", onsubmit: async (event) => {
      event.preventDefault();
      try {
        await api("POST", `/v1/device-pairings/${pairing.pairing_id}/approval`, { device_name: name.value.trim() });
        await refresh();
      } catch (problem) {
        error.textContent = problem.message;
        error.hidden = false;
      }
    } },
      el("p", {}, "Code ", el("strong", { class: "code" }, pairing.pairing_code),
        el("span", { class: "muted" }, ` · expires ${timeText(pairing.expires_at)}`)),
      name, " ", el("button", { type: "submit", class: "pure-button pure-button-primary" }, "Approve"), error);
    pendingSection.append(form);
  }

  if (!devices.length) devicesSection.append(el("p", { class: "muted" }, "No paired TVs yet."));
  else {
    const rows = devices.map((device) => el("tr", {},
      el("td", {}, device.device_name,
        device.invite_email ? el("span", { class: "muted", style: "display:block" }, `Invite: ${device.invite_email}`) : ""),
      el("td", {}, timeText(device.last_seen_at), el("br"), el("span", { class: "muted" }, device.last_seen_address || "")),
      el("td", {}, el("button", { class: "pure-button", "aria-label": `Revoke ${device.device_name}`, onclick: async () => {
        if (!confirm(`Revoke ${device.device_name}? It will need to pair again.`)) return;
        await api("DELETE", `/v1/devices/${device.device_id}`);
        await refresh();
      } }, "Revoke"))));
    devicesSection.append(el("table", { class: "pure-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Name"), el("th", {}, "Last seen"), el("th", {}, ""))),
      el("tbody", {}, ...rows)));
  }
};

function setUpLogin(form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = document.getElementById("login-error");
    const response = await fetch("/admin/session", {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
      body: JSON.stringify({ admin_key: form.admin_key.value }),
    });
    if (response.ok) {
      const next = new URLSearchParams(location.search).get("next") || "/admin";
      location.href = next.startsWith("/admin") ? next : "/admin";
      return;
    }
    const problem = await response.json().catch(() => ({}));
    error.textContent = problem.detail || "Sign in failed";
    error.hidden = false;
  });
}

async function showConsole() {
  const name = location.pathname.split("/")[2] || "channels";
  document.querySelectorAll(".pure-menu-link").forEach((link) => {
    if (link.pathname === "/admin/" + name) link.setAttribute("aria-current", "page");
  });
  document.getElementById("sign-out").addEventListener("click", async () => {
    await fetch("/admin/session", { method: "DELETE", credentials: "same-origin" });
    location.href = "/admin/login";
  });
  const root = document.getElementById("page");
  const render = pages[name];
  if (!render) {
    root.append(el("h1", {}, "Not found"));
    return;
  }
  try {
    await render(root);
  } catch (error) {
    root.append(el("p", { class: "error", role: "alert" }, error.message));
  }
}

// Page scripts (channels.js, …) load after this file and add to `pages`; start once all have run.
document.addEventListener("DOMContentLoaded", () => {
  const loginForm = document.getElementById("login");
  if (loginForm) setUpLogin(loginForm);
  else showConsole();
});
