// HospiFlow UI helpers. No inline scripts anywhere, so the strict
// Content-Security-Policy can block injected code.
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Progress bars: width comes from data-width (CSP blocks inline style attributes).
  // They start at 0 and grow, so the bar animates in.
  var bars = document.querySelectorAll("[data-width]");
  bars.forEach(function (el) { el.style.width = reduceMotion ? (el.dataset.width + "%") : "0%"; });
  requestAnimationFrame(function () {
    requestAnimationFrame(function () {
      bars.forEach(function (el) {
        var w = Math.max(0, Math.min(100, parseFloat(el.dataset.width) || 0));
        el.style.width = w + "%";
      });
    });
  });

  // Light / dark theme toggle (the choice is remembered on this device).
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-bs-theme", next);
      try { localStorage.setItem("hf-theme", next); } catch (e) { /* ignore */ }
      document.dispatchEvent(new CustomEvent("hf:theme", { detail: next }));
    });
  });

  // Thin loading bar while the next page loads, so every click feels answered.
  var loadbar = document.querySelector(".hf-loadbar");
  function isDownload(url) { return /\.csv(\?|$)/.test(url || ""); }
  function startLoading() {
    if (!loadbar) return;
    loadbar.classList.add("is-loading");
    setTimeout(stopLoading, 12000);  // never leave it stuck
  }
  function stopLoading() {
    if (!loadbar) return;
    loadbar.classList.remove("is-loading");
    document.querySelectorAll(".btn.is-busy").forEach(function (b) { b.classList.remove("is-busy"); });
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var href = a.getAttribute("href");
    if (!href || href.charAt(0) === "#" || a.target === "_blank" || a.hasAttribute("download") || isDownload(href)) return;
    if (a.origin !== window.location.origin || a.hasAttribute("data-bs-toggle")) return;
    startLoading();
  });
  window.addEventListener("pageshow", stopLoading);

  // Ask before irreversible actions (discharge, cancel).
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });

  // Prevent double submits (e.g. booking two tokens with a double tap).
  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      if (form.dataset.submitting) { e.preventDefault(); return; }
      form.dataset.submitting = "1";
      if (!isDownload(form.action) && !form.target) {
        startLoading();
        if (e.submitter && e.submitter.classList.contains("btn")) e.submitter.classList.add("is-busy");
      } else {
        // File downloads don't leave the page, so allow another export.
        setTimeout(function () { delete form.dataset.submitting; form.querySelectorAll("button[type=submit]").forEach(function (b) { b.classList.remove("disabled"); b.removeAttribute("aria-disabled"); }); }, 1500);
      }
      form.querySelectorAll("button[type=submit]").forEach(function (b) {
        // Not b.disabled: that would drop the clicked button's name/value.
        b.classList.add("disabled");
        b.setAttribute("aria-disabled", "true");
      });
    });
  });
  // Re-enable buttons if the page is restored from the back/forward cache.
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-submitting]").forEach(function (f) {
      delete f.dataset.submitting;
      f.querySelectorAll("button[type=submit]").forEach(function (b) { b.classList.remove("disabled"); b.removeAttribute("aria-disabled"); });
    });
  });

  // Type-to-filter for long dropdowns (patients, beds).
  document.querySelectorAll("input[data-filter-for]").forEach(function (input) {
    var select = document.getElementById(input.dataset.filterFor);
    if (!select) return;
    var all = Array.prototype.slice.call(select.options).map(function (o) {
      return { value: o.value, text: o.text };
    });
    input.addEventListener("input", function () {
      var q = input.value.trim().toLowerCase();
      var current = select.value;
      select.innerHTML = "";
      all.forEach(function (o) {
        if (!o.value || !q || o.text.toLowerCase().indexOf(q) !== -1) {
          var opt = new Option(o.text, o.value, false, o.value === current);
          select.add(opt);
        }
      });
      if (q && select.options.length === 2) select.selectedIndex = 1;
    });
  });

  // Clickable table rows.
  document.querySelectorAll("tr[data-href]").forEach(function (row) {
    row.classList.add("row-link");
    row.addEventListener("click", function (e) {
      if (e.target.closest("a, button, form, input")) return;
      window.location = row.dataset.href;
    });
  });

  // Fill a demo login on the login page.
  document.querySelectorAll("[data-demo-user]").forEach(function (el) {
    el.addEventListener("click", function () {
      var u = document.getElementById("id_username");
      var p = document.getElementById("id_password");
      if (u && p) { u.value = el.dataset.demoUser; p.value = el.dataset.demoPass; p.form.requestSubmit(); }
    });
    el.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); el.click(); } });
  });

  // Print buttons.
  document.querySelectorAll("[data-print]").forEach(function (b) {
    b.addEventListener("click", function () { window.print(); });
  });

  // Auto-refresh live pages (queues) unless the user is typing.
  // Refreshing stops once nobody has touched the page for 25 minutes, so a
  // left-open queue screen still lets the 30-minute privacy sign-out happen.
  var refresh = document.body.dataset.autorefresh;
  var lastActivity = Date.now();
  var IDLE_MS = 25 * 60 * 1000;
  try {
    var saved = parseInt(sessionStorage.getItem("hf-last-activity") || "0", 10);
    if (saved) lastActivity = saved;
  } catch (e) { /* storage blocked: fall back to page-load time */ }
  ["pointerdown", "keydown", "touchstart", "scroll"].forEach(function (evt) {
    window.addEventListener(evt, function () {
      lastActivity = Date.now();
      try { sessionStorage.setItem("hf-last-activity", String(lastActivity)); } catch (e) { /* ignore */ }
    }, { passive: true });
  });
  if (refresh) {
    setInterval(function () {
      if (Date.now() - lastActivity > IDLE_MS) return;
      var a = document.activeElement;
      var typing = a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT");
      var modalOpen = document.querySelector(".modal.show");
      if (!typing && !modalOpen && document.visibilityState === "visible") window.location.reload();
    }, parseInt(refresh, 10) * 1000);
  }

  // Press "/" to jump to the search box (like GitHub and Gmail): the page's own
  // search if it has one, otherwise the patient search in the top bar.
  var search = document.querySelector("main input[type=search][name=q]") || document.querySelector("[data-global-search]");
  if (search) {
    document.addEventListener("keydown", function (e) {
      var t = e.target.tagName;
      if (e.key === "/" && t !== "INPUT" && t !== "TEXTAREA" && t !== "SELECT") { e.preventDefault(); search.focus(); }
    });
  }

  // Count-up animation for dashboard numbers (keeps ₹ and Indian digit grouping).
  if (!reduceMotion && "IntersectionObserver" in window) {
    var fmt = new Intl.NumberFormat("en-IN");
    document.querySelectorAll(".stat-value").forEach(function (el) {
      var node = Array.prototype.find.call(el.childNodes, function (n) { return n.nodeType === 3 && /\d/.test(n.nodeValue); });
      if (!node) return;
      var m = node.nodeValue.match(/^(\D*)([\d,]+)(\D*)$/);
      if (!m) return;
      var target = parseInt(m[2].replace(/,/g, ""), 10);
      if (!target || target < 5) return;
      var start = null, DURATION = 700;
      node.nodeValue = m[1] + "0" + m[3];
      function step(ts) {
        if (start === null) start = ts;
        var p = Math.min(1, (ts - start) / DURATION);
        var eased = 1 - Math.pow(1 - p, 3);
        node.nodeValue = m[1] + fmt.format(Math.round(target * eased)) + m[3];
        if (p < 1) requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    });
  }

  // Fade out success messages after a few seconds.
  document.querySelectorAll(".alert-success[data-autoclose]").forEach(function (el) {
    setTimeout(function () {
      if (window.bootstrap) window.bootstrap.Alert.getOrCreateInstance(el).close();
    }, 5000);
  });
})();
