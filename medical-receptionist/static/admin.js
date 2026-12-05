let token,
  role,
  moving,
  slotGeneration = 0,
  activeStatusFilter = "all";

const item = (tag, text) => {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
};

// Light-dismiss fallback for browsers without <dialog closedby="any">
if (!("closedBy" in HTMLDialogElement.prototype)) {
  const outside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    );
  };
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (e) => {
      pressedOutside = outside(e, dialog);
    });
    dialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && outside(e, dialog)) dialog.close();
    });
  }
}

// Accessible tabs
const tablist = document.querySelector('[role="tablist"]');
if (tablist) {
  const tabs = [...tablist.querySelectorAll('[role="tab"]')];
  const activateTab = (nextTab, focusTab = true) => {
    for (const tab of tabs) {
      const selected = tab === nextTab;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.tabIndex = selected ? 0 : -1;
      const panel = document.getElementById(tab.dataset.panel);
      if (panel) panel.hidden = !selected;
    }
    if (focusTab) nextTab.focus();
  };
  for (const tab of tabs) {
    tab.addEventListener("click", () => activateTab(tab, false));
    tab.addEventListener("keydown", (e) => {
      const idx = tabs.indexOf(tab);
      let next = null;
      if (e.key === "ArrowRight") next = tabs[(idx + 1) % tabs.length];
      else if (e.key === "ArrowLeft")
        next = tabs[(idx - 1 + tabs.length) % tabs.length];
      else if (e.key === "Home") next = tabs[0];
      else if (e.key === "End") next = tabs[tabs.length - 1];
      if (next) {
        e.preventDefault();
        activateTab(next, true);
      }
    });
  }
}

async function staff(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { ...options.headers, Authorization: "Bearer " + token },
  });
  if (res.status === 401) {
    signout();
    throw Error("Please sign in again.");
  }
  if (!res.ok) {
    const err = await res.json();
    throw Error(
      typeof err.detail === "string" ? err.detail : "Request failed.",
    );
  }
  return res.json();
}

function filterVisits() {
  const query = visitSearch.value.trim().toLowerCase();
  for (const row of visits.rows) {
    const matchesText = row.textContent.toLowerCase().includes(query);
    const rowStatus = (row.dataset.status || "").toLowerCase();
    const matchesStatus =
      activeStatusFilter === "all" || rowStatus === activeStatusFilter;
    row.hidden = !(matchesText && matchesStatus);
  }
}

visitSearch.oninput = filterVisits;

const statusFilters = document.getElementById("statusFilters");
if (statusFilters) {
  statusFilters.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-status]");
    if (!btn) return;
    activeStatusFilter = btn.dataset.status;
    for (const chip of statusFilters.querySelectorAll("button[data-status]")) {
      chip.classList.toggle("active", chip === btn);
    }
    filterVisits();
  });
}

const patientSearch = document.getElementById("patientSearch");
if (patientSearch) {
  patientSearch.oninput = () => {
    const query = patientSearch.value.trim().toLowerCase();
    for (const row of directory.rows) {
      row.hidden = !row.textContent.toLowerCase().includes(query);
    }
  };
}

async function moveSlots() {
  const generation = ++slotGeneration;
  moveTime.replaceChildren(new Option("Choose a date", ""));
  if (!moveDate.value) return;
  try {
    const res = await fetch(
      "/availability?" +
        new URLSearchParams({ doctor: moveDoctor.value, date: moveDate.value }),
    );
    if (!res.ok) throw Error("Unable to load slots");
    const slots = await res.json();
    if (generation !== slotGeneration) return;
    moveTime.replaceChildren(
      new Option(slots.length ? "Choose a time" : "No available slots", ""),
      ...slots.map((t) => new Option(t, t)),
    );
  } catch (err) {
    moveNotice.textContent = err.message;
  }
}

moveDoctor.onchange = moveSlots;
moveDate.onchange = moveSlots;
dismissMove.onclick = () => moveDialog.close();

moveForm.onsubmit = async (e) => {
  e.preventDefault();
  try {
    await staff("/appointments/" + moving + "/reschedule", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: moveDate.value,
        time: moveTime.value,
        doctor: moveDoctor.value,
      }),
    });
    moveDialog.close();
    await load();
  } catch (err) {
    moveNotice.textContent = err.message;
    await moveSlots();
  }
};

uploadGuide.onsubmit = async (e) => {
  e.preventDefault();
  try {
    await staff("/knowledge", {
      method: "POST",
      body: new FormData(uploadGuide),
    });
    uploadGuide.reset();
    await load();
  } catch (err) {
    notice.textContent = err.message;
  }
};

function makeStatusBadge(label) {
  const normalized = String(label || "Confirmed").toLowerCase();
  const badge = item("span", label);
  badge.className = "status-pill status-" + normalized;
  return badge;
}

function rows(body, data) {
  body.replaceChildren();
  for (const values of data) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value && typeof value === "object" && value.badge) {
        cell.append(makeStatusBadge(value.badge));
      } else {
        cell.textContent = value ?? "—";
      }
    }
  }
}

async function load() {
  try {
    const [appointments, patients, requests] = await Promise.all(
      ["/appointments", "/patients", "/callbacks"].map(async (url) => {
        const res = await fetch(url, {
          headers: { Authorization: "Bearer " + token },
        });
        if (res.status === 401) {
          signout();
          throw Error("Please sign in again.");
        }
        if (!res.ok) throw Error("Register unavailable. Please refresh.");
        return res.json();
      }),
    );

    const roleBadge = document.getElementById("roleBadge");
    if (roleBadge) roleBadge.textContent = "Signed in · " + (role || "staff");
    const lastUpdated = document.getElementById("lastUpdated");
    if (lastUpdated)
      lastUpdated.textContent =
        "Updated " +
        new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

    callbackSummary.textContent =
      requests.filter((r) => !r.completed_at).length + " awaiting a call";

    rows(
      callbacks,
      requests.map((r) => [
        "#" + r.id,
        r.phone,
        { badge: r.completed_at ? "Completed" : "Waiting" },
      ]),
    );

    for (const [index, request] of requests.entries()) {
      const cell = callbacks.rows[index].insertCell();
      if (request.completed_at || role === "doctor") continue;
      const button = document.createElement("button");
      button.textContent = "Mark called";
      button.onclick = async () => {
        try {
          const res = await fetch("/callbacks/" + request.id + "/complete", {
            method: "POST",
            headers: { Authorization: "Bearer " + token },
          });
          if (!res.ok)
            throw Error(
              "Could not complete callback. Sign in again or refresh.",
            );
          await load();
        } catch (err) {
          notice.textContent = err.message;
        }
      };
      const review = item("button", "Open conversation");
      review.className = "ghost";
      review.onclick = async () => {
        try {
          const messages = await staff(
            "/callbacks/" + request.id + "/transcript",
          );
          transcript.textContent =
            messages.map((m) => m.actor + " · " + m.message).join("\n") ||
            "No earlier chat messages.";
          deskReply.onsubmit = async (e) => {
            e.preventDefault();
            try {
              await staff("/callbacks/" + request.id + "/reply", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: replyText.value }),
              });
              replyText.value = "";
              replyDialog.close();
              await load();
            } catch (err) {
              replyNotice.textContent = err.message;
            }
          };
          replyNotice.textContent = "";
          replyDialog.showModal();
        } catch (err) {
          notice.textContent = err.message;
        }
      };
      cell.append(review, button);
    }

    const [insights, guides, clinic] = await Promise.all([
      staff("/insights"),
      staff("/knowledge"),
      fetch("/clinic").then((r) => r.json()),
    ]);

    const t = insights.telemetry;
    const convRate = t.booking_sessions
      ? Math.round((t.booked_sessions * 100) / t.booking_sessions) + "%"
      : "—";
    const langSummary =
      Object.entries(t.language || {})
        .map(([k, v]) => k.toUpperCase() + " (" + v + ")")
        .join(" · ") || "No sessions yet";
    telemetry.replaceChildren(
      ...[
        ["Chat sessions", t.sessions],
        ["Booking conversion", convRate],
        ["Mean turn latency", (t.mean_ms ?? 0) + " ms"],
        ["Languages", langSummary],
      ].map(([label, val]) => {
        const box = item("div", "");
        box.className = "telemetry-stat";
        box.append(item("span", label), item("strong", String(val)));
        return box;
      }),
    );

    const outcomes = insights.outcomes,
      recorded = (outcomes.attended || 0) + (outcomes.missed || 0);
    const missRateText = recorded
      ? Math.round(((outcomes.missed || 0) * 100) / recorded) + "%"
      : "—";

    metrics.replaceChildren(
      ...[
        ["Confirmed visits", insights.confirmed],
        ["Patients", insights.patients],
        ["Callbacks waiting", insights.callbacks_open],
        ["Recorded miss rate", missRateText],
      ].map(([label, num]) => {
        const card = item("div", label);
        card.className = "metric";
        card.append(item("strong", String(num)));
        return card;
      }),
    );

    const maxDay = Math.max(1, ...insights.week.map((d) => d.count));
    scheduleChart.replaceChildren(
      ...insights.week.map((day) => {
        const row = item("div", "");
        row.className = "bar-row";
        const bar = document.createElement("progress");
        bar.max = maxDay;
        bar.value = day.count;
        row.append(
          item("span", day.date.slice(5)),
          bar,
          item("strong", String(day.count)),
        );
        return row;
      }),
    );

    attendanceSummary.textContent = recorded
      ? Math.round(((outcomes.missed || 0) * 100) / recorded) +
        "% missed across " +
        recorded +
        " visits with recorded attendance."
      : "No attendance outcomes recorded yet.";

    riskList.replaceChildren();
    if (!insights.reminder_review.length) {
      riskList.append(item("p", "New bookings will appear here."));
    } else {
      for (const v of insights.reminder_review) {
        const pct = Math.round(v.probability * 100);
        const tier = pct >= 28 ? "elevated" : pct >= 20 ? "moderate" : "low";
        const card = item("div", "");
        card.className = "risk-card risk-" + tier;
        const head = item("div", "");
        head.className = "risk-head";
        head.append(item("span", "Visit #" + v.id), item("strong", pct + "%"));
        const bar = document.createElement("progress");
        bar.max = 100;
        bar.value = pct;
        const tag = item(
          "small",
          pct >= 28
            ? "Extra 2-day reminder"
            : pct >= 20
              ? "Standard reminder"
              : "Low no-show risk",
        );
        card.append(head, bar, tag);
        riskList.append(card);
      }
    }

    auditList.replaceChildren(
      ...insights.audit.map((entry) => {
        const li = item("li", "");
        li.append(
          item("span", entry.created_at.slice(0, 16).replace("T", " ")),
          item("strong", entry.actor),
          item("span", entry.action),
        );
        return li;
      }),
    );

    moveDoctor.replaceChildren(
      ...clinic.doctors.map(
        (d) => new Option(d.name + " · " + d.clinic, d.name),
      ),
    );
    uploadGuide.hidden = role !== "admin";
    guideList.replaceChildren(
      ...guides.map((g) => {
        const li = item("li", g.title + " ");
        if (role === "admin") {
          const remove = item("button", "Remove");
          remove.className = "ghost";
          remove.onclick = async () => {
            if (!confirm("Remove this clinic guide?")) return;
            try {
              await staff("/knowledge/" + g.id, { method: "DELETE" });
              await load();
            } catch (err) {
              notice.textContent = err.message;
            }
          };
          li.append(remove);
        }
        return li;
      }),
    );

    const names = new Map(patients.map((p) => [p.id, p.name]));
    appointments.sort((a, b) =>
      (a.date + " " + a.time).localeCompare(b.date + " " + b.time),
    );
    summary.textContent =
      appointments.length +
      " visits · " +
      appointments.filter((a) => a.is_confirmed).length +
      " confirmed · " +
      patients.length +
      " patients";

    const visitStatuses = appointments.map((a) =>
      a.is_confirmed
        ? a.attendance === "scheduled" || !a.attendance
          ? "Confirmed"
          : a.attendance.charAt(0).toUpperCase() + a.attendance.slice(1)
        : "Cancelled",
    );

    rows(
      visits,
      appointments.map((a, i) => [
        "#" + a.id,
        names.get(a.patient_id),
        a.date,
        a.time,
        a.doctor,
        a.reason,
        { badge: visitStatuses[i] },
      ]),
    );

    for (const [index, visit] of appointments.entries()) {
      visits.rows[index].dataset.status = visitStatuses[index].toLowerCase();
      const cell = visits.rows[index].insertCell();
      if (!visit.is_confirmed || role === "doctor") continue;
      if (
        visit.start_time &&
        Date.parse(visit.start_time + "+05:30") <= Date.now()
      ) {
        for (const outcome of ["attended", "missed"]) {
          const mark = item("button", outcome);
          mark.className = "ghost";
          mark.onclick = async () => {
            try {
              await staff(
                "/appointments/" + visit.id + "/attendance/" + outcome,
                { method: "POST" },
              );
              await load();
            } catch (err) {
              notice.textContent = err.message;
            }
          };
          cell.append(mark);
        }
      }
      if (["attended", "missed"].includes(visit.attendance)) continue;
      const button = document.createElement("button");
      button.textContent = "Cancel";
      button.className = "ghost danger";
      button.onclick = async () => {
        if (!confirm("Cancel visit #" + visit.id + " in the clinic register?"))
          return;
        try {
          const result = await fetch("/appointments/" + visit.id + "/cancel", {
            method: "POST",
            headers: { Authorization: "Bearer " + token },
          });
          if (!result.ok)
            throw Error("Cancellation failed. Refresh and try again.");
          await load();
        } catch (err) {
          notice.textContent = err.message;
        }
      };
      const move = item("button", "Move");
      move.onclick = () => {
        moving = visit.id;
        moveDoctor.value = visit.doctor;
        moveDate.value = visit.date;
        moveNotice.textContent = "";
        moveSlots();
        moveDialog.showModal();
      };
      cell.append(move, button);
    }

    filterVisits();
    rows(
      directory,
      patients.map((p) => [p.name, p.phone_number, p.email]),
    );
    if (patientSearch) patientSearch.oninput();
    desk.hidden = false;
    signin.hidden = true;
    notice.textContent = "";
  } catch (err) {
    notice.textContent = err.message;
  }
}

login.onsubmit = async (e) => {
  e.preventDefault();
  try {
    const res = await fetch("/auth/token", {
      method: "POST",
      body: new URLSearchParams(new FormData(login)),
    });
    if (!res.ok) throw Error("Sign-in failed. Check your credentials.");
    const session = await res.json();
    token = session.access_token;
    role = session.role;
    login.reset();
    await load();
  } catch (err) {
    notice.textContent = err.message;
  }
};

function signout() {
  token = null;
  desk.hidden = true;
  signin.hidden = false;
  visits.replaceChildren();
  directory.replaceChildren();
  callbacks.replaceChildren();
}

logout.onclick = signout;
refresh.onclick = load;
