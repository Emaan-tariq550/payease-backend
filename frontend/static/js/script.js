/* PayEase - client-side helpers. Server-side validation in Flask stays authoritative. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    initSidebar();
    initFlash();
    initPasswordToggles();
    initConfirmForms();
    initTypeToggle();
    initPayrollForms();
    initValidation();
    initPrint();
    initResetDialog();
  });

  /* ---- Responsive sidebar ---- */
  function initSidebar() {
    var btn = document.getElementById("menuToggle");
    var backdrop = document.getElementById("sidebarBackdrop");
    if (btn) btn.addEventListener("click", function () { document.body.classList.toggle("sidebar-open"); });
    if (backdrop) backdrop.addEventListener("click", function () { document.body.classList.remove("sidebar-open"); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") document.body.classList.remove("sidebar-open");
    });
  }

  /* ---- Flash message dismissal ---- */
  function initFlash() {
    document.querySelectorAll(".flash-close").forEach(function (b) {
      b.addEventListener("click", function () { b.closest(".flash").remove(); });
    });
  }

  /* ---- Show / hide password ---- */
  function initPasswordToggles() {
    document.querySelectorAll(".toggle-pw").forEach(function (b) {
      b.addEventListener("click", function () {
        var input = document.getElementById(b.getAttribute("data-target"));
        if (!input) return;
        var show = input.type === "password";
        input.type = show ? "text" : "password";
        b.textContent = show ? "Hide" : "Show";
        b.setAttribute("aria-pressed", show ? "true" : "false");
      });
    });
  }

  /* ---- Confirmation dialogs (delete employee/account, correct payroll) ---- */
  function initConfirmForms() {
    document.addEventListener("submit", function (e) {
      var form = e.target;
      var msg = form.getAttribute && form.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) e.preventDefault();
    });
  }

  /* ---- Add employee: show salary or hourly rate by type ---- */
  function initTypeToggle() {
    var select = document.getElementById("employee_type");
    var fullBox = document.getElementById("fullTimeField");
    var partBox = document.getElementById("partTimeField");
    if (!select || !fullBox || !partBox) return;
    function apply() {
      var full = select.value === "Full-Time";
      var part = select.value === "Part-Time";
      toggleBox(fullBox, full);
      toggleBox(partBox, part);
    }
    select.addEventListener("change", apply);
    apply();
  }

  function toggleBox(box, show) {
    box.classList.toggle("hidden", !show);
    box.querySelectorAll("input").forEach(function (i) {
      i.disabled = !show;
      i.required = show && i.hasAttribute("data-required-when-visible");
    });
  }

  /* ---- Payroll: working hours only for Part-Time ---- */
  function initPayrollForms() {
    var select = document.getElementById("payroll_employee");
    var hoursBox = document.getElementById("hoursField");
    if (select && hoursBox) {
      var apply = function () {
        var opt = select.options[select.selectedIndex];
        var part = opt && opt.getAttribute("data-type") === "Part-Time";
        toggleBox(hoursBox, part);
      };
      select.addEventListener("change", apply);
      apply();
    }
  }

  /* ---- Basic client-side validation ---- */
  function initValidation() {
    document.querySelectorAll("form.validate").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        var ok = true;
        // Password match is checked first so an old error never blocks a corrected form
        var pw = form.querySelector("[data-match-source]");
        var confirm = form.querySelector("[data-match-target]");
        if (confirm) {
          confirm.setCustomValidity(pw && pw.value !== confirm.value ? "Passwords do not match." : "");
        }
        form.querySelectorAll(".input").forEach(function (input) {
          if (input.disabled) return;
          var valid = input.checkValidity();
          input.classList.toggle("is-invalid", !valid);
          if (!valid) ok = false;
        });
        if (!ok) {
          e.preventDefault();
          e.stopImmediatePropagation();
          var first = form.querySelector(".is-invalid");
          if (first) first.focus();
        }
      }, true);
      form.addEventListener("input", function (e) {
        if (e.target.classList && e.target.classList.contains("is-invalid") && e.target.checkValidity()) {
          e.target.classList.remove("is-invalid");
        }
      });
    });
  }

  /* ---- Payslip printing ---- */
  function initPrint() {
    document.querySelectorAll("[data-print]").forEach(function (b) {
      b.addEventListener("click", function () { window.print(); });
    });
  }

  /* ---- Reset password dialog (User Management) ---- */
  function initResetDialog() {
    var dlg = document.getElementById("resetDialog");
    if (!dlg) return;
    var form = dlg.querySelector("form");
    var name = dlg.querySelector("[data-username]");
    document.querySelectorAll("[data-reset-url]").forEach(function (b) {
      b.addEventListener("click", function () {
        form.action = b.getAttribute("data-reset-url");
        name.textContent = b.getAttribute("data-reset-user");
        form.reset();
        if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
      });
    });
    dlg.querySelectorAll("[data-close]").forEach(function (b) {
      b.addEventListener("click", function () { dlg.close ? dlg.close() : dlg.removeAttribute("open"); });
    });
  }
})();