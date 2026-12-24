(function () {
  "use strict";

  var localeTags = { en: "en-US", id: "id-ID" };
  var lang = (document.documentElement.lang || "en").toLowerCase();
  var localeTag = localeTags[lang] || "en-US";

  function wireScheduleFields() {
    var modeSelect = document.getElementById("schedule_mode");
    if (!modeSelect) return;
    function update() {
      var mode = modeSelect.value;
      document.querySelectorAll("[data-schedule-field]").forEach(function (el) {
        var field = el.getAttribute("data-schedule-field");
        var show =
          (field === "timezone" && mode !== "manual") ||
          (field === "interval" && mode === "interval") ||
          (field === "time" && (mode === "daily" || mode === "weekly")) ||
          (field === "weekday" && mode === "weekly") ||
          (field === "enabled" && mode !== "manual");
        el.hidden = !show;
        if (field === "enabled" && mode === "manual") {
          var checkbox = el.querySelector("input[type='checkbox']");
          if (checkbox) checkbox.checked = false;
        }
      });
    }
    modeSelect.addEventListener("change", update);
    update();
  }

  function formatDateTimes() {
    if (typeof Intl === "undefined" || !Intl.DateTimeFormat) return;
    document.querySelectorAll("[data-intl-datetime]").forEach(function (el) {
      var raw = el.getAttribute("datetime") || el.textContent;
      if (!raw) return;
      var date = new Date(raw);
      if (isNaN(date.getTime())) return;
      var style = el.getAttribute("data-intl-datetime") || "medium";
      var options = style === "short"
        ? { dateStyle: "short", timeStyle: "short" }
        : { dateStyle: "medium", timeStyle: "short" };
      try {
        el.textContent = new Intl.DateTimeFormat(localeTag, options).format(date);
      } catch (err) {
        /* keep ISO fallback */
      }
    });
  }

  function formatNumbers() {
    if (typeof Intl === "undefined" || !Intl.NumberFormat) return;
    document.querySelectorAll("[data-intl-number]").forEach(function (el) {
      var raw = el.getAttribute("data-intl-number");
      if (raw === null || raw === "") return;
      var value = Number(raw);
      if (isNaN(value)) return;
      try {
        el.textContent = new Intl.NumberFormat(localeTag).format(value);
      } catch (err) {
        /* keep fallback */
      }
    });
  }

  function wireConfirmForms() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        var message = form.getAttribute("data-confirm");
        if (message && !window.confirm(message)) {
          event.preventDefault();
        }
      });
    });
  }

  function focusFirstError() {
    var target = document.querySelector("[data-focus-error]");
    if (target && typeof target.focus === "function") {
      target.focus();
    }
  }

  function openDetailsForHash() {
    var hash = window.location.hash;
    if (!hash || hash.length < 2) return;
    var id;
    try {
      id = decodeURIComponent(hash.slice(1));
    } catch (err) {
      id = hash.slice(1);
    }
    var target = document.getElementById(id);
    if (!target) return;
    var details = target.closest ? target.closest("details") : null;
    if (details && !details.open) {
      details.open = true;
    }
    if (typeof target.focus === "function") {
      target.focus({ preventScroll: true });
    }
    if (typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ block: "start" });
    }
  }

  function restorePageFocus() {
    if (
      !/[?&](page|status|freshness|link_kind|q|sort|order|per_page)=/.test(
        window.location.search
      )
    ) {
      return;
    }
    var target = document.querySelector("[data-page-focus]");
    if (target && typeof target.focus === "function") {
      target.focus();
    }
  }

  function focusSelectedEvidence() {
    var isJobDetail = /\/jobs\/[^/]+$/.test(window.location.pathname);
    if (!isJobDetail && !/[?&]job=/.test(window.location.search)) return;
    var target = document.querySelector("[data-evidence-focus]");
    if (target && typeof target.focus === "function") {
      target.focus();
    }
  }

  function formatDates() {
    if (typeof Intl === "undefined" || !Intl.DateTimeFormat) return;
    document.querySelectorAll("[data-intl-date]").forEach(function (el) {
      var raw = el.getAttribute("datetime") || el.textContent;
      if (!raw) return;
      var date = new Date(raw);
      if (isNaN(date.getTime())) return;
      try {
        el.textContent = new Intl.DateTimeFormat(localeTag, { dateStyle: "medium" }).format(date);
      } catch (err) {
        /* keep fallback */
      }
    });
  }

  function enhanceScanForms() {
    document.querySelectorAll("form[data-scan-form]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var button = form.querySelector("button[type='submit']");
        if (!button) return;
        var label = form.getAttribute("data-scanning-label") || "Scanning…";
        button.disabled = true;
        button.setAttribute("aria-busy", "true");
        button.textContent = label;
        form.setAttribute("aria-busy", "true");
        var status = document.getElementById("scan-status");
        if (status) status.textContent = label;
        var strip = document.querySelector(".scan-strip");
        if (strip) strip.classList.add("is-scanning");
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    formatDateTimes();
    formatDates();
    formatNumbers();
    wireConfirmForms();
    focusFirstError();
    restorePageFocus();
    focusSelectedEvidence();
    enhanceScanForms();
    wireScheduleFields();
    openDetailsForHash();
    window.addEventListener("hashchange", openDetailsForHash);
  });
})();
