// Waiting-room TV board: polls the server every 10 seconds.
// Builds DOM nodes with textContent (never innerHTML) so nothing can be injected.
(function () {
  "use strict";
  var endpoint = document.body.dataset.endpoint;
  var board = document.getElementById("board");
  var updated = document.getElementById("updated");

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function render(data) {
    board.replaceChildren();
    data.rows.forEach(function (r) {
      var col = el("div", "col-sm-6 col-xl-4");
      var card = el("div", "display-card");
      card.appendChild(el("div", "room", "Room " + r.room + " · " + r.department));
      card.appendChild(el("div", "fs-5 mb-2", r.doctor));
      card.appendChild(el("div", "serving my-2", r.now_serving === null ? "–" : String(r.now_serving)));
      var next = el("div", "next small mt-2");
      if (r.next.length) {
        next.appendChild(el("span", "bg-transparent px-0 opacity-75", "Next:"));
        r.next.forEach(function (t) { next.appendChild(el("span", "", String(t))); });
      } else {
        next.textContent = "No one waiting";
      }
      card.appendChild(next);
      card.appendChild(el("div", "small opacity-75 mt-2", r.waiting + " waiting"));
      col.appendChild(card);
      board.appendChild(col);
    });
    updated.textContent = data.updated;
  }

  function load() {
    fetch(endpoint, { headers: { Accept: "application/json" }, cache: "no-store" })
      .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
      .then(render)
      .catch(function () { updated.textContent = "reconnecting…"; });
  }

  load();
  setInterval(load, 10000);
})();
