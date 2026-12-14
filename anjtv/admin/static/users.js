// Users page (REQ-035): everyone invited or added, with their number of TVs; add a user.
"use strict";

pages.users = async (root) => {
  root.replaceChildren();
  const { users } = await api("GET", "/v1/users");
  const email = el("input", { type: "email", id: "user-email", required: "", maxlength: "254",
    placeholder: "name@example.com" });
  const message = el("p", { role: "status" });
  const add = el("form", { class: "pure-form", onsubmit: async (event) => {
    event.preventDefault();
    const address = email.value.trim();
    try {
      await api("POST", "/v1/users", { email: address });
      await pages.users(root);
      root.prepend(el("p", { role: "status" }, `${address} added. They can ask for a code on their TV.`));
    } catch (problem) {
      message.textContent = problem.message;
      message.className = "error";
    }
  } }, el("label", { for: "user-email" }, "Email address"), " ", email, " ",
    el("button", { type: "submit", class: "pure-button pure-button-primary" }, "Add user"),
    el("small", { class: "muted", style: "display:block" },
      "Adding sends nothing. To email a code, use Invites; a user can also ask for one on their TV."));

  const rows = users.map((user) => el("tr", {},
    el("td", {}, String(user.user_id)),
    el("td", {}, user.email),
    el("td", {}, String(user.device_count)),
    el("td", {}, timeText(user.created_at))));
  root.append(el("h1", {}, "Users"), add, message,
    rows.length ? el("table", { class: "pure-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "#"), el("th", {}, "Email"), el("th", {}, "TVs"), el("th", {}, "Since"))),
      el("tbody", {}, ...rows))
      : el("p", { class: "muted" }, "No users yet. Invite someone, or set ANJTV_ADMIN_EMAIL for yourself."));
};
