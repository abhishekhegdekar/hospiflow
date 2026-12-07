// Loads free time slots when the doctor or date changes.
(function () {
  "use strict";
  var form = document.getElementById("booking-form");
  if (!form) return;
  var doctor = form.querySelector("[name=doctor]");
  var date = form.querySelector("[name=date]");
  var slot = form.querySelector("[name=slot]");
  var status = document.getElementById("slot-status");
  var url = form.dataset.slotsUrl;
  var keep = slot.value;
  var requestId = 0;

  function setOptions(items, placeholder) {
    slot.replaceChildren(new Option(placeholder, ""));
    items.forEach(function (s) { slot.add(new Option(s.label, s.value, false, s.value === keep)); });
    slot.disabled = items.length === 0;
  }

  function load() {
    if (!doctor.value || !date.value) { setOptions([], "Pick a doctor and date first"); status.textContent = ""; return; }
    var id = ++requestId;
    status.textContent = "Loading free slots…";
    fetch(url + "?doctor=" + encodeURIComponent(doctor.value) + "&date=" + encodeURIComponent(date.value), {
      headers: { Accept: "application/json" }, credentials: "same-origin"
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        if (id !== requestId) return; // a newer request already answered
        setOptions(data.slots, data.slots.length ? "Choose a time" : "No free slots");
        status.textContent = data.slots.length ? data.slots.length + " free slot" + (data.slots.length === 1 ? "" : "s") : "This day is fully booked or outside OPD hours. Try another day.";
      })
      .catch(function () { if (id === requestId) status.textContent = "Couldn't load slots. Check your connection and try again."; });
  }

  doctor.addEventListener("change", function () { keep = ""; load(); });
  date.addEventListener("change", function () { keep = ""; load(); });
  load();
})();
