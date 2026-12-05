const $ = (id) => document.getElementById(id);
let session = sessionStorage.vaidyaSession;
const identity = (async () => {
  if (session && sessionStorage.vaidyaPatientToken) return;
  const r = await request("/reception/session", { method: "POST" });
  session = sessionStorage.vaidyaSession = r.session_id;
  sessionStorage.vaidyaPatientToken = r.token;
  sessionStorage.removeItem("lastDeskReply");
})();
identity.catch((err) => {
  $("voiceStatus").textContent = err.message;
});

async function readStaff() {
  if (document.hidden || !sessionStorage.vaidyaPatientToken) return;
  try {
    const replies = await request("/reception/replies", {
      headers: { Authorization: "Bearer " + sessionStorage.vaidyaPatientToken },
    });
    for (const r of replies) {
      if (r.id > Number(sessionStorage.lastDeskReply || 0)) {
        turn("Staff", r.message);
        sessionStorage.lastDeskReply = r.id;
      }
    }
  } catch {}
}
setInterval(readStaff, 8000);

let spoken = false,
  slotVersion = 0;

async function request(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Please check the details and try again.",
    );
  return data;
}

function post(path, body) {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function turn(name, text, source) {
  const item = document.createElement("div");
  item.className = "turn " + (name === "You" ? "me" : name === "Staff" ? "bot staff-msg" : "bot");
  const label = document.createElement("span");
  label.className = "speaker";
  label.textContent = name === "Staff" ? "Clinic Staff" : name;
  const p = document.createElement("p");
  p.className = name === "You" ? "patient" : "reception";
  p.textContent = text;
  item.append(label, p);
  if (source) {
    const cite = document.createElement("small");
    cite.className = "source-cite";
    cite.textContent = "Source · " + source;
    item.append(cite);
  }
  $("chat").append(item);
  $("chat").scrollTop = $("chat").scrollHeight;
}

let typingNode = null;
function showTyping() {
  if (typingNode) return;
  typingNode = document.createElement("div");
  typingNode.className = "turn bot typing-turn";
  const label = document.createElement("span");
  label.className = "speaker";
  label.textContent = "Vaidya";
  const bubble = document.createElement("p");
  bubble.className = "reception typing-dots";
  bubble.setAttribute("aria-label", "Vaidya is typing");
  bubble.innerHTML = "<span></span><span></span><span></span>";
  typingNode.append(label, bubble);
  $("chat").append(typingNode);
  $("chat").scrollTop = $("chat").scrollHeight;
}

function hideTyping() {
  if (typingNode) {
    typingNode.remove();
    typingNode = null;
  }
}

$("quick").onclick = (e) => {
  if (e.target.tagName === "BUTTON" && !$("message").disabled) {
    $("message").value = e.target.textContent;
    $("composer").requestSubmit();
  }
};

$("composer").onsubmit = async (e) => {
  e.preventDefault();
  const input = $("message"),
    value = input.value.trim();
  if (!value || input.disabled) return;
  turn("You", value);
  input.value = "";
  input.disabled = true;
  showTyping();
  try {
    await identity;
    const body = await post("/webhook", {
      session_id: session,
      message: value,
    });
    hideTyping();
    turn("Vaidya", body.response, body.source);
    if (spoken) {
      const utterance = new SpeechSynthesisUtterance(body.response);
      utterance.lang = body.language === "hi" ? "hi-IN" : "en-IN";
      speechSynthesis.speak(utterance);
    }
  } catch (err) {
    hideTyping();
    turn("Vaidya", err.message);
  } finally {
    input.disabled = false;
    input.focus();
  }
};

if ("speechSynthesis" in window) {
  $("readMode").hidden = false;
  $("readMode").onclick = () => {
    spoken = !spoken;
    $("readMode").textContent = spoken ? "Mute voice" : "Read aloud";
    $("readMode").setAttribute("aria-pressed", spoken);
    if (!spoken) speechSynthesis.cancel();
  };
}

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Speech) {
  $("dictate").hidden = false;
  $("dictate").onclick = () => {
    const mic = new Speech();
    mic.lang = $("voiceLanguage").value;
    mic.onresult = (e) => {
      $("message").value = e.results[0][0].transcript;
      $("message").focus();
    };
    mic.onerror = (e) => {
      $("voiceStatus").textContent =
        "Dictation unavailable (" + e.error + "). You can type your message.";
    };
    mic.onstart = () => {
      $("voiceStatus").textContent = "Listening…";
    };
    mic.onend = () => {
      if ($("voiceStatus").textContent === "Listening…")
        $("voiceStatus").textContent = "";
    };
    mic.start();
  };
}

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

const form = $("bookingForm"),
  field = (name) => form.elements.namedItem(name);
const localDate = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Kolkata",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
}).format(new Date());
field("date").min = localDate;

function openBookingModal(prefill = {}) {
  if (prefill.doctor) field("doctor").value = prefill.doctor;
  if (prefill.reason) field("reason").value = prefill.reason;
  if (!field("date").value) field("date").value = localDate;
  $("bookingStatus").textContent = "";
  $("bookingDialog").showModal();
  slots();
}

$("openBooking").onclick = () => openBookingModal();
$("closeBooking").onclick = () => $("bookingDialog").close();
if ($("cancelBookingBtn")) {
  $("cancelBookingBtn").onclick = () => $("bookingDialog").close();
}

function renderSlotPills(values) {
  const container = $("slotPills");
  if (!container) return;
  container.replaceChildren();
  const select = field("time");
  if (!values.length) {
    const empty = document.createElement("span");
    empty.className = "hint";
    empty.textContent = "No open slots on this date. Try another day or doctor.";
    container.append(empty);
    return;
  }
  for (const time of values) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "slot-pill" + (select.value === time ? " active" : "");
    btn.textContent = time;
    btn.setAttribute("aria-pressed", select.value === time ? "true" : "false");
    btn.onclick = () => {
      select.value = time;
      for (const sibling of container.querySelectorAll(".slot-pill")) {
        const isCurrent = sibling === btn;
        sibling.classList.toggle("active", isCurrent);
        sibling.setAttribute("aria-pressed", isCurrent ? "true" : "false");
      }
    };
    container.append(btn);
  }
}

async function slots() {
  const version = ++slotVersion,
    day = field("date").value,
    doctor = field("doctor").value,
    select = field("time");
  select.replaceChildren(new Option("Choose a date", ""));
  if ($("slotPills")) $("slotPills").replaceChildren();
  if (!day || !doctor) return;
  try {
    const values = await request(
      "/availability?" + new URLSearchParams({ date: day, doctor }),
    );
    if (version !== slotVersion) return;
    select.replaceChildren(
      new Option(values.length ? "Choose a time" : "No available slots", ""),
      ...values.map((t) => new Option(t, t)),
    );
    if (values.length) {
      select.value = values[0];
    }
    renderSlotPills(values);
  } catch (err) {
    if (version === slotVersion) $("bookingStatus").textContent = err.message;
  }
}

field("doctor").onchange = slots;
field("date").onchange = slots;
field("time").onchange = () => {
  const container = $("slotPills");
  if (!container) return;
  for (const btn of container.querySelectorAll(".slot-pill")) {
    const isCurrent = btn.textContent === field("time").value;
    btn.classList.toggle("active", isCurrent);
    btn.setAttribute("aria-pressed", isCurrent ? "true" : "false");
  }
};

form.onsubmit = async (e) => {
  e.preventDefault();
  const button = form.querySelector("button.primary");
  button.disabled = true;
  try {
    await identity;
    const data = Object.fromEntries(new FormData(form));
    data.notifications_consent = field("notify").checked;
    delete data.notify;
    const result = await post("/bookings", { ...data, session_id: session });
    turn(
      "Vaidya",
      "Visit #" +
        result.id +
        " confirmed with " +
        data.doctor +
        " on " +
        data.date +
        " at " +
        data.time +
        ".",
    );
    form.reset();
    $("bookingStatus").textContent = "";
    $("bookingDialog").close();
    $("reception").scrollIntoView({ behavior: "smooth" });
    await slots();
  } catch (err) {
    $("bookingStatus").textContent = err.message;
    await slots();
  } finally {
    button.disabled = false;
  }
};

request("/clinic")
  .then((info) => {
    $("hours").textContent =
      "Mon–Fri " +
      info.hours.weekdays +
      " · Sat " +
      info.hours.saturday +
      " · Sunday closed.";
    $("address").textContent = info.address;

    const doctorsEl = $("doctors");
    doctorsEl.replaceChildren();
    for (const d of info.doctors) {
      field("doctor").add(new Option(d.name + " · " + d.clinic, d.name));
      const card = document.createElement("div");
      card.className = "doctor-mini";
      const meta = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = d.name;
      const sub = document.createElement("span");
      sub.textContent = d.specialty + " · " + d.clinic;
      meta.append(title, sub);
      const bookBtn = document.createElement("button");
      bookBtn.type = "button";
      bookBtn.className = "ghost compact";
      bookBtn.textContent = "Book";
      bookBtn.onclick = () => openBookingModal({ doctor: d.name });
      card.append(meta, bookBtn);
      doctorsEl.append(card);
    }

    for (const s of info.services) {
      const article = document.createElement("article"),
        name = document.createElement("h3"),
        fee = document.createElement("strong"),
        cta = document.createElement("span");
      article.className = "service-card";
      article.tabIndex = 0;
      article.setAttribute("role", "button");
      name.textContent = s.name;
      fee.textContent = s.price_range;
      cta.className = "service-cta";
      cta.textContent = "Schedule →";
      article.append(name, fee, cta);
      const trigger = () => openBookingModal({ reason: s.name });
      article.onclick = trigger;
      article.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          trigger();
        }
      };
      $("serviceList").append(article);
      $("serviceOptions").append(new Option(s.name, s.name));
    }
  })
  .catch((err) => {
    $("hours").textContent = err.message;
  });
