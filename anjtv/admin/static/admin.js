// anjtv admin console (REQ-029). Plain JS: one shell page, one render function per section.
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
    throw new Error(problem.detail || problem.title || response.statusText);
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

pages.channels = async (root) => {
  root.append(el("h1", {}, "Channels"),
    el("p", { class: "muted" }, "Editing channels from the console arrives in a later phase. " +
      "Until then the line-up comes from config/anjtv.toml and anjtv-build."));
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

const loginForm = document.getElementById("login");
if (loginForm) setUpLogin(loginForm);
else showConsole();
