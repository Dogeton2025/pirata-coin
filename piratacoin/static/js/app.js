(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var usd = function (micro) { return "$" + (micro / 1e6).toFixed(micro % 10000 ? 3 : 2); };
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  // menú móvil
  var hamb = $("#hamb"), nav = $("#main-nav");
  if (hamb) hamb.addEventListener("click", function () {
    var o = nav.classList.toggle("open"); hamb.setAttribute("aria-expanded", o);
  });

  // aparición al hacer scroll
  var rv = $$(".reveal");
  if ("IntersectionObserver" in window && !reduce) {
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }); }, { threshold: 0.08 });
    rv.forEach(function (n) { io.observe(n); });
  } else rv.forEach(function (n) { n.classList.add("in"); });

  // partículas
  var cv = $("#particles");
  if (cv && !reduce) {
    var cx = cv.getContext("2d"), W, H, P = [];
    var size = function () { W = cv.width = innerWidth; H = cv.height = innerHeight; };
    size(); addEventListener("resize", size);
    for (var i = 0; i < 46; i++) P.push({ x: Math.random() * 2000, y: Math.random() * 1200, r: Math.random() * 1.8 + .4, v: Math.random() * .3 + .08, c: ["#00E5FF", "#895CFF", "#F5B82E", "#FF3CAC"][i % 4] });
    (function tick() {
      cx.clearRect(0, 0, W, H);
      P.forEach(function (p) { p.y -= p.v; if (p.y < -5) { p.y = H + 5; p.x = Math.random() * W; } cx.globalAlpha = .7; cx.fillStyle = p.c; cx.beginPath(); cx.arc(p.x % W, p.y, p.r, 0, 6.3); cx.fill(); });
      requestAnimationFrame(tick);
    })();
  }

  // contraseña visible
  $$("[data-pw]").forEach(function (b) { b.addEventListener("click", function () {
    var i = document.getElementById(b.getAttribute("data-pw")); i.type = i.type === "password" ? "text" : "password"; b.textContent = i.type === "password" ? "Ver" : "Ocultar"; }); });

  // confirmaciones
  $$("form[data-confirm]").forEach(function (f) { f.addEventListener("submit", function (e) { if (!confirm(f.getAttribute("data-confirm"))) e.preventDefault(); }); });

  // CAPTCHA: pedir otro código
  $$("[data-captcha]").forEach(function (box) {
    var btn = $("[data-captcha-refresh]", box);
    btn.addEventListener("click", function () {
      fetch("/captcha/new", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
        $("img", box).src = d.src; $("input[name=captcha_id]", box).value = d.id; $("input[name=captcha_answer]", box).value = "";
      });
    });
  });

  // modal de soporte
  var dlg = $("#modal-support");
  function openSupport(topic) {
    if (!dlg) return;
    if (topic) { var s = $("#sp-topic"); $$("option", s).forEach(function (o) { if (o.textContent === topic) s.value = o.value || o.textContent; }); }
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }
  ["#support-open", "#foot-support"].forEach(function (s) { var b = $(s); if (b) b.addEventListener("click", function (e) { e.preventDefault(); openSupport(); }); });
  $$("[data-open-support]").forEach(function (b) { b.addEventListener("click", function () { openSupport(b.getAttribute("data-open-support")); }); });
  $$("[data-close-modal]").forEach(function (b) { b.addEventListener("click", function () { dlg.close(); }); });

  // recompensa
  var rw = $("#reward-overlay[data-autohide]");
  if (rw) { rw.addEventListener("click", function () { rw.classList.remove("show"); }); setTimeout(function () { rw.classList.remove("show"); }, 4200); }

  // copiar
  function copy(btn, input) { btn.addEventListener("click", function () {
    input.select(); (navigator.clipboard ? navigator.clipboard.writeText(input.value) : Promise.resolve(document.execCommand("copy"))).then(function () { var t = btn.textContent; btn.textContent = "¡Copiado!"; setTimeout(function () { btn.textContent = t; }, 1500); }); }); }
  if ($("#ref-copy")) copy($("#ref-copy"), $("#ref-link"));
  if ($("#dp-copy")) copy($("#dp-copy"), $("#dp-wallet"));

  // vista previa de captura
  var shot = $("#shot");
  if (shot) shot.addEventListener("change", function () {
    var f = shot.files[0], pv = $("#shot-preview"); if (!f) return; pv.src = URL.createObjectURL(f); pv.hidden = false; });

  // rueda de distribución
  var di = document.getElementById("dist-items"), svg = $("#donut");
  if (di && svg) {
    var items = JSON.parse(di.textContent), NS = "http://www.w3.org/2000/svg", R = 80, C = 2 * Math.PI * R, off = 0, segs = [];
    var legend = $("#donut-legend"), sel = 0;
    function money(v) { return "$" + v.toFixed(2); }
    function paint(i) {
      sel = i; segs.forEach(function (s, k) { s.classList.toggle("active", k === i); });
      $$("button", legend).forEach(function (b, k) { b.classList.toggle("active", k === i); });
      $("#donut-pct").textContent = (items[i].bp / 100) + "%"; $("#donut-lbl").textContent = items[i].label; calc();
    }
    function calc() {
      var a = parseFloat($("#calc-amount").value) || 0, out = $("#calc-out"); out.innerHTML = "";
      items.forEach(function (it) { var d = document.createElement("div"); d.className = "calc-cell";
        d.innerHTML = "<small></small><b></b>"; d.firstChild.textContent = it.label; d.lastChild.textContent = money(a * it.bp / 10000); out.appendChild(d); });
    }
    items.forEach(function (it, i) {
      var c = document.createElementNS(NS, "circle"), len = C * it.bp / 10000;
      c.setAttribute("cx", 100); c.setAttribute("cy", 100); c.setAttribute("r", R); c.setAttribute("fill", "none"); c.setAttribute("stroke", it.color);
      c.setAttribute("stroke-width", 28); c.setAttribute("stroke-dasharray", len + " " + (C - len)); c.setAttribute("stroke-dashoffset", -off);
      c.setAttribute("transform", "rotate(-90 100 100)"); c.setAttribute("class", "seg"); c.addEventListener("click", function () { paint(i); }); svg.appendChild(c); segs.push(c); off += len;
      var b = document.createElement("button"); b.type = "button";
      b.innerHTML = '<span class="dot" style="background:' + it.color + '"></span><span><b></b><span class="pct"></span><p></p></span>';
      b.querySelector("b").textContent = it.label + " "; b.querySelector(".pct").textContent = (it.bp / 100) + "%"; b.querySelector("p").textContent = it.desc || "";
      b.addEventListener("click", function () { paint(i); }); legend.appendChild(b);
    });
    $("#calc-amount").addEventListener("input", calc); paint(0);
  }

  // formulario de campaña
  var cf = $("#campaign-form");
  if (cf) {
    var prices = JSON.parse(cf.dataset.prices), dist = JSON.parse(cf.dataset.dist), doms = JSON.parse(cf.dataset.domains);
    var net = $("#cp-net"), act = $("#cp-action"), qty = $("#cp-qty");
    function fill() {
      act.innerHTML = ""; (prices[net.value] || []).forEach(function (r) { var o = document.createElement("option"); o.value = r.action; o.textContent = r.label + " — " + usd(r.price); act.appendChild(o); });
      var d = doms[net.value]; $("#cp-url-hint").textContent = d && d.length ? "La URL debe ser de: " + d.join(", ") : "Pega la URL completa de tu página web.";
      sum();
    }
    function sum() {
      var row = (prices[net.value] || []).filter(function (r) { return r.action === act.value; })[0], q = parseInt(qty.value, 10) || 0;
      if (!row) return; $("#cp-unit").textContent = usd(row.price); $("#cp-qty-out").textContent = q; $("#cp-total").textContent = usd(row.price * q);
      $("#cp-split").textContent = "Reparto de cada pago: " + dist.map(function (i) { return i.label + " " + (i.bp / 100) + "%"; }).join(" · ");
    }
    net.addEventListener("change", fill); act.addEventListener("change", sum); qty.addEventListener("input", sum); fill();
  }

  // depósito: dirección según red
  var dp = $("#deposit-form");
  if (dp) { var W = JSON.parse(dp.dataset.wallets); $("#dp-net").addEventListener("change", function (e) { $("#dp-wallet").value = W[e.target.value] || ""; }); }

  // retiro: comisión y neto + equivalente en SOL
  var wf = $("#withdraw-form");
  if (wf) {
    var bp = parseInt(wf.dataset.feeBp, 10), amt = $("#wd-amount"), solp = null;
    if ($("#wd-sol")) fetch("/api/sol-price").then(function (r) { return r.json(); }).then(function (d) { solp = d.usd; upd(); }).catch(function () {});
    function upd() {
      var g = Math.round((parseFloat((amt.value || "0").replace(",", ".")) || 0) * 1e6), fee = Math.floor(g * bp / 10000), net = g - fee;
      $("#wd-gross").textContent = usd(g); $("#wd-fee").textContent = usd(fee); $("#wd-net").textContent = usd(net);
      var s = $("#wd-sol"); if (s) s.textContent = solp ? "Equivalente aproximado: " + (net / 1e6 / solp).toFixed(5) + " SOL (1 SOL ≈ $" + solp.toFixed(2) + "). Referencia informativa; el neto se paga en USDT/USD." : "El precio de SOL no está disponible ahora.";
    }
    amt.addEventListener("input", upd); upd();
  }
})();
