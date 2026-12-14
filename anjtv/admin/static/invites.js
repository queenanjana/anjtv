// Invites page (REQ-033, REQ-036): email someone a one-time code for their TV, and resend or cancel
// invites; codes people asked for themselves are listed too.
"use strict";

const INVITE_STATUS = {
  pending: "Waiting", send_failed: "Email failed", redeemed: "Used", expired: "Expired", cancelled: "Cancelled",
  replaced: "Replaced by a newer code",
};

pages.invites = async (root) => {
  root.replaceChildren();
  const { invites } = await api("GET", "/v1/invites");
  const message = el("p", { role: "status" });
  const show = (text, isError) => { message.textContent = text; message.className = isError ? "error" : ""; };
  const act = async (call, done) => {
    try {
      await call();
      await pages.invites(root);
      root.prepend(el("p", { role: "status" }, done));
    } catch (problem) {
      await pages.invites(root);
      root.prepend(el("p", { class: "error", role: "alert" }, problem.message));
    }
  };

  const email = el("input", { type: "email", id: "invite-email", required: "", maxlength: "254",
    placeholder: "name@example.com" });
  const send = el("form", { class: "pure-form", onsubmit: async (event) => {
    event.preventDefault();
    show("Sending…", false);
    await act(() => api("POST", "/v1/invites", { email: email.value.trim() }), `Invite sent to ${email.value.trim()}.`);
  } }, el("label", { for: "invite-email" }, "Email address"), " ", email, " ",
    el("button", { type: "submit", class: "pure-button pure-button-primary" }, "Send invite"),
    el("small", { class: "muted", style: "display:block" },
      "They get a 6-character code that signs in one TV. It works once and expires after 24 hours."));

  const rows = invites.map((invite) => {
    const open = ["pending", "send_failed", "expired"].includes(invite.status);
    const detail = invite.status === "redeemed"
      ? `${timeText(invite.redeemed_at)} from ${invite.redeemed_address || "?"}`
      : invite.status === "send_failed" ? (invite.send_error || "") : `expires ${timeText(invite.expires_at)}`;
    const actions = open ? [
      el("button", { type: "button", class: "pure-button", "aria-label": `Resend invite to ${invite.email}`,
        onclick: () => act(() => api("POST", `/v1/invites/${invite.invite_id}/resends`),
          `New code sent to ${invite.email}; the old one no longer works.`) }, "Resend"), " ",
      el("button", { type: "button", class: "pure-button", "aria-label": `Cancel invite to ${invite.email}`,
        onclick: () => act(() => api("DELETE", `/v1/invites/${invite.invite_id}`),
          `Invite to ${invite.email} cancelled.`) }, "Cancel"),
    ] : [];
    return el("tr", {},
      el("td", {}, invite.email, el("span", { class: "muted", style: "display:block" },
        invite.source === "request" ? "Asked for on a TV" : "Invite")),
      el("td", {}, INVITE_STATUS[invite.status] || invite.status, el("br"), el("span", { class: "muted" }, detail)),
      el("td", {}, timeText(invite.created_at)),
      el("td", {}, ...actions));
  });
  root.append(el("h1", {}, "Invites"), send, message,
    rows.length ? el("table", { class: "pure-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Email"), el("th", {}, "Status"), el("th", {}, "Sent"), el("th", {}, ""))),
      el("tbody", {}, ...rows))
      : el("p", { class: "muted" }, "No invites yet."));
};
