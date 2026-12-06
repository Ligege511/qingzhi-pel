(function () {
  "use strict";

  var DATA = window.PEL_DATA && typeof window.PEL_DATA === "object" ? window.PEL_DATA : {};
  var records = Array.isArray(DATA.records) ? DATA.records : [];
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------- 英雄区数据条 ---------------- */

  function fmt(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function yearsOf(list) {
    var seen = {};
    var out = [];
    list.forEach(function (r) {
      var y = String(r.date || "").slice(0, 4);
      if (/^\d{4}$/.test(y) && !seen[y]) {
        seen[y] = true;
        out.push(Number(y));
      }
    });
    return out.sort(function (a, b) { return a - b; });
  }

  function countType(list, type) {
    return list.filter(function (r) { return r.type === type; }).length;
  }

  function buildHeroStats() {
    var host = document.getElementById("hero-stats");
    if (!host) return;

    var years = yearsOf(records);
    var range = years.length
      ? (years.length > 1 ? years[0] + "–" + years[years.length - 1] : String(years[0]))
      : "—";
    var social = countType(records, "社媒发布");
    var live = countType(records, "直播");

    var stats = [
      { value: records.length, label: "条记录", count: true },
      { value: range, label: "覆盖年份", count: false },
      { value: social, label: "条社媒动态", count: true },
      { value: live, label: "场直播", count: true }
    ];

    stats.forEach(function (s) {
      var item = document.createElement("div");
      item.className = "hstat";

      var num = document.createElement("span");
      num.className = "hstat-num" + (s.count ? "" : " hstat-range");
      if (s.count) {
        num.dataset.count = String(s.value);
        num.textContent = reduceMotion ? fmt(s.value) : "0";
      } else {
        num.textContent = s.value;
      }

      var label = document.createElement("span");
      label.className = "hstat-label";
      label.textContent = s.label;

      item.appendChild(num);
      item.appendChild(label);
      host.appendChild(item);
    });
  }

  function countUp() {
    if (reduceMotion) return;
    var nodes = Array.prototype.slice.call(document.querySelectorAll("[data-count]"));
    if (!nodes.length || !("IntersectionObserver" in window)) return;

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        io.unobserve(el);

        var target = Number(el.dataset.count || 0);
        var start = performance.now();
        var dur = 1100;

        function tick(now) {
          var p = Math.min(1, (now - start) / dur);
          var eased = 1 - Math.pow(1 - p, 3);
          el.textContent = fmt(Math.round(target * eased));
          if (p < 1) requestAnimationFrame(tick);
          else el.textContent = fmt(target);
        }
        requestAnimationFrame(tick);
      });
    }, { threshold: 0.4 });

    nodes.forEach(function (n) { io.observe(n); });
  }

  /* ---------------- 关注卡数量 ---------------- */

  function updateFollowCount() {
    if (!records.length) return;
    var counts = {};
    records.forEach(function (rec) {
      counts[rec.platform] = (counts[rec.platform] || 0) + 1;
    });
    function setText(id, text) {
      var el = document.getElementById(id);
      if (el) el.textContent = text;
    }
    setText("follow-count", fmt(counts["微博"] || 0) + " 条动态的原始出处");
    setText("follow-count-douyin", fmt(counts["抖音"] || 0) + " 件作品");
    setText("follow-count-xhs", fmt(counts["小红书"] || 0) + " 篇笔记");
  }

  /* ---------------- 顶部导航状态 ---------------- */

  function wireHeader() {
    var header = document.getElementById("site-header");
    if (!header) return;

    function onScroll() {
      header.classList.toggle("scrolled", window.scrollY > 24);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  function wireNavActive() {
    var links = Array.prototype.slice.call(document.querySelectorAll(".nav-links a[href^='#']"));
    if (!links.length || !("IntersectionObserver" in window)) return;

    var map = {};
    links.forEach(function (a) { map[a.getAttribute("href").slice(1)] = a; });

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        links.forEach(function (a) { a.classList.remove("active"); });
        var link = map[entry.target.id];
        if (link) link.classList.add("active");
      });
    }, { rootMargin: "-45% 0px -45% 0px", threshold: 0 });

    Object.keys(map).forEach(function (id) {
      var section = document.getElementById(id);
      if (section) io.observe(section);
    });
  }

  /* ---------------- 入场动画 ---------------- */

  function wireReveal() {
    var nodes = Array.prototype.slice.call(document.querySelectorAll(".reveal"));
    if (!nodes.length) return;

    if (reduceMotion || !("IntersectionObserver" in window)) {
      nodes.forEach(function (n) { n.classList.add("in"); });
      return;
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("in");
        io.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });

    nodes.forEach(function (n) { io.observe(n); });

    // 保底：无论观察器是否触发，1.5 秒后内容都必须可见
    window.setTimeout(function () {
      nodes.forEach(function (n) { n.classList.add("in"); });
    }, 1500);
  }

  /* ---------------- 首屏轻微视差 ---------------- */

  function wireParallax() {
    if (reduceMotion) return;
    var hero = document.querySelector(".hero");
    var art = document.querySelector(".hero-art");
    if (!hero || !art) return;

    hero.addEventListener("mousemove", function (e) {
      var r = hero.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5;
      var y = (e.clientY - r.top) / r.height - 0.5;
      art.style.setProperty("--mx", (x * 18).toFixed(2) + "px");
      art.style.setProperty("--my", (y * 14).toFixed(2) + "px");
    });

    hero.addEventListener("mouseleave", function () {
      art.style.setProperty("--mx", "0px");
      art.style.setProperty("--my", "0px");
    });
  }

  /* ---------------- 初始化 ---------------- */

  buildHeroStats();
  countUp();
  updateFollowCount();
  wireHeader();
  wireNavActive();
  wireReveal();
  wireParallax();
})();
