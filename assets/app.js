(function () {
  "use strict";

  var DATA = window.PEL_DATA && typeof window.PEL_DATA === "object" ? window.PEL_DATA : {};
  var player = DATA.player || {};
  var meta = DATA.meta || {};
  var raw = Array.isArray(DATA.records) ? DATA.records : [];

  var TYPE_ORDER = ["赛事", "直播", "社媒发布", "采访", "活动", "其他"];
  var PLATFORM_ORDER = ["抖音", "小红书", "微博", "Instagram", "B站", "快手", "和平营地", "虎牙", "斗鱼", "PEL 官方"];
  var PLATFORM_ALIASES = {
    "抖音直播": "抖音",
    "抖音短视频": "抖音",
    douyin: "抖音",
    新浪微博: "微博",
    weibo: "微博",
    red: "小红书",
    xiaohongshu: "小红书",
    ins: "Instagram",
    instagram: "Instagram",
    ig: "Instagram",
    kuaishou: "快手",
    ks: "快手",
    营地: "和平营地",
    peacecamp: "和平营地",
    bilibili: "B站",
    哔哩哔哩: "B站",
    红薯: "小红书",
    pel官方: "PEL 官方",
    "pel 官方": "PEL 官方"
  };

  var ALL = "全部";

  var state = { view: "timeline", type: ALL, platform: ALL, month: ALL, query: "" };
  var savedFilters = { type: ALL, platform: ALL, month: ALL };

  var records = raw.map(normalize).filter(Boolean);
  records.sort(function (a, b) {
    return b.sortKey - a.sortKey || a.title.localeCompare(b.title, "zh-Hans-CN");
  });

  var hasEvents = records.some(function (r) {
    return r.type === "赛事" && r.event;
  });

  var el = {
    favicon: document.getElementById("favicon"),
    avatar: document.getElementById("avatar"),
    profileFacts: document.getElementById("profile-facts"),
    honors: document.getElementById("honors-list"),
    name: document.getElementById("player-name"),
    meta: document.getElementById("player-meta"),
    bio: document.getElementById("player-bio"),
    stats: document.getElementById("stats"),
    viewSwitch: document.getElementById("view-switch"),
    search: document.getElementById("search"),
    count: document.getElementById("result-count"),
    types: document.getElementById("type-filters"),
    platforms: document.getElementById("platform-filters"),
    months: document.getElementById("month-filters"),
    years: document.getElementById("year-jump"),
    timeline: document.getElementById("timeline"),
    results: document.getElementById("results"),
    empty: document.getElementById("empty"),
    updated: document.getElementById("updated"),
    toTop: document.getElementById("to-top")
  };

  init();

  function init() {
    applyHash();
    renderHeader();
    renderProfileFacts();
    renderHonors();
    renderFilters();
    wireTabs();
    wireSearch();
    wireToTop();
    syncView();
  }

  /* ---------------- 头部 ---------------- */

  function renderHeader() {
    var name = str(player.name) || "选手名称";
    var team = str(player.team);
    var role = str(player.role);
    var bio = str(player.bio);

    el.name.textContent = name;
    document.title = name + " · PEL 选手档案";
    document.querySelector(".brand-text").textContent = name + " · 档案";
    document.querySelector('meta[property="og:title"]').content = name + " · PEL 选手档案";

    var metaText = [team, role].filter(Boolean).join(" · ");
    el.meta.textContent = metaText;
    el.meta.hidden = !metaText;

    el.bio.textContent = bio;
    el.bio.hidden = !bio;

    var avatarUrl = safeImageUrl(player.avatar);
    if (avatarUrl) {
      el.avatar.textContent = "";
      el.avatar.style.backgroundImage = "url(\"" + avatarUrl.replace(/"/g, "%22") + "\")";
    } else {
      el.avatar.textContent = name.slice(0, 1);
    }

    setFavicon(avatarUrl, name.slice(0, 1));

    var years = uniqueYears();
    var yearText = years.length
      ? (years.length > 1 ? years[0] + "–" + years[years.length - 1] : String(years[0]))
      : "—";
    var matchCount = records.filter(function (r) { return r.type === "赛事"; }).length;
    var updated = str(meta.updated) || (records[0] ? records[0].date.iso : "—");

    addFact("记录总数", records.length ? records.length + " 条" : "0 条");
    if (matchCount) addFact("赛事记录", matchCount + " 场");
    addFact("覆盖年份", yearText);
    addFact("最近更新", updated);

    el.updated.textContent = updated;
  }

  function renderProfileFacts() {
    var host = el.profileFacts;
    if (!host) return;
    var rows = [
      ["本名", player.realName],
      ["ID", player.id],
      ["位置", player.role],
      ["英文 ID", player.englishId],
      ["生日", player.birthday],
      ["出生地", player.birthplace],
      ["宠物", player.pet],
      ["粉丝名", player.fanName]
    ];
    host.innerHTML = "";
    rows.forEach(function (row) {
      var value = str(row[1]);
      if (!value) return;
      var item = document.createElement("div");
      var dt = document.createElement("dt");
      dt.textContent = row[0];
      var dd = document.createElement("dd");
      dd.textContent = value;
      item.appendChild(dt);
      item.appendChild(dd);
      host.appendChild(item);
    });
    host.hidden = !host.children.length;
  }

  function renderHonors() {
    var host = el.honors;
    if (!host) return;
    var items = Array.isArray(player.honors) ? player.honors : [];
    host.innerHTML = "";
    items.forEach(function (item) {
      var year = str(item && item.year);
      var event = str(item && item.event);
      var result = str(item && item.result);
      if (!year || !event || !result) return;
      var li = document.createElement("li");
      li.className = "honor";
      var y = document.createElement("span");
      y.className = "honor-year";
      y.textContent = year;
      var e = document.createElement("span");
      e.className = "honor-event";
      e.textContent = event;
      var r = document.createElement("span");
      r.className = "honor-result";
      r.textContent = result;
      li.appendChild(y);
      li.appendChild(e);
      li.appendChild(r);
      host.appendChild(li);
    });
    host.hidden = !host.children.length;
  }

  function addFact(label, value) {
    var wrap = document.createElement("div");
    var dt = document.createElement("dt");
    var dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value;
    wrap.appendChild(dt);
    wrap.appendChild(dd);
    el.stats.appendChild(wrap);
  }

  function setFavicon(avatarUrl, letter) {
    if (avatarUrl) {
      el.favicon.href = "assets/favicon.png?v=2";
      el.favicon.type = "image/png";
      return;
    }
    var svg =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
      '<rect width="64" height="64" rx="10" fill="#141312"/>' +
      '<text x="32" y="46" font-family="sans-serif" font-size="34" font-weight="300" ' +
      'fill="#c9a96a" text-anchor="middle">' + escapeXml(letter) + "</text></svg>";
    el.favicon.href = "data:image/svg+xml," + encodeURIComponent(svg);
  }

  function escapeXml(text) {
    return String(text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" }[ch];
    });
  }

  function uniqueYears() {
    var seen = {};
    var list = [];
    records.forEach(function (rec) {
      if (!seen[rec.date.y]) {
        seen[rec.date.y] = true;
        list.push(rec.date.y);
      }
    });
    return list.sort(function (a, b) { return a - b; });
  }

  /* ---------------- 筛选 ---------------- */

  function renderFilters() {
    var present = TYPE_ORDER.filter(function (t) {
      return records.some(function (r) { return r.type === t; });
    });
    records.forEach(function (r) {
      if (present.indexOf(r.type) === -1) present.push(r.type);
    });

    el.types.appendChild(chip(ALL, function () {
      state.type = ALL;
      sync();
      render();
    }));
    present.forEach(function (type) {
      el.types.appendChild(chip(type, function () {
        state.type = type;
        sync();
        render();
      }));
    });

    var counts = {};
    records.forEach(function (rec) {
      if (rec.platform) counts[rec.platform] = (counts[rec.platform] || 0) + 1;
    });
    var platforms = Object.keys(counts).sort(function (a, b) {
      var ia = PLATFORM_ORDER.indexOf(a);
      var ib = PLATFORM_ORDER.indexOf(b);
      if (ia === -1) ia = PLATFORM_ORDER.length;
      if (ib === -1) ib = PLATFORM_ORDER.length;
      if (ia !== ib) return ia - ib;
      return counts[b] - counts[a];
    });

    if (platforms.length > 1) {
      el.platforms.appendChild(chip(ALL, function () {
        state.platform = ALL;
        sync();
        render();
      }));
      platforms.forEach(function (p) {
        el.platforms.appendChild(chip(p, function () {
          state.platform = p;
          sync();
          render();
        }));
      });
    }

    var months = [];
    records.forEach(function (rec) {
      if (rec.date.m && months.indexOf(rec.date.m) === -1) months.push(rec.date.m);
    });
    months.sort(function (a, b) { return a - b; });

    if (months.length > 1) {
      el.months.appendChild(chip(ALL, function () {
        state.month = ALL;
        sync();
        render();
      }, ALL));
      months.forEach(function (m) {
        el.months.appendChild(chip(m + "月", function () {
          state.month = String(m);
          sync();
          render();
        }, String(m)));
      });
    }

    // 只有一个平台时不渲染筛选，整行隐藏，避免留下孤零零的「平台」标签
    var platformLine = el.platforms.closest(".filter-line");
    if (platformLine) platformLine.hidden = el.platforms.children.length === 0;
    var monthLine = el.months.closest(".filter-line");
    if (monthLine) monthLine.hidden = el.months.children.length === 0;

    sync();
  }

  function renderYearNav(list) {
    var perYear = {};
    list.forEach(function (rec) {
      perYear[rec.date.y] = (perYear[rec.date.y] || 0) + 1;
    });
    var years = Object.keys(perYear).map(Number).sort(function (a, b) { return b - a; });
    el.years.innerHTML = "";
    years.forEach(function (year) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.dataset.year = String(year);
      btn.appendChild(document.createTextNode(year));
      var n = document.createElement("span");
      n.className = "year-n";
      n.textContent = String(perYear[year]);
      btn.appendChild(n);
      btn.addEventListener("click", function () {
        var target = document.getElementById("year-" + year);
        if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      el.years.appendChild(btn);
    });
    // 只有一个年份时导航没有跳转价值，只是重复标题
    var singleYear = years.length < 2;
    var grid = el.years.closest ? el.years.closest(".content-grid") : null;
    if (grid) grid.classList.toggle("single-year", singleYear);
    el.years.hidden = singleYear;
  }

  function chip(label, onClick, value) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.textContent = label;
    btn.dataset.label = label;
    btn.dataset.value = value == null ? label : String(value);
    btn.addEventListener("click", onClick);
    return btn;
  }

  function sync() {
    each(el.types, function (node) {
      node.setAttribute("aria-pressed", node.dataset.value === state.type ? "true" : "false");
    });
    each(el.platforms, function (node) {
      node.setAttribute("aria-pressed", node.dataset.value === state.platform ? "true" : "false");
    });
    each(el.months, function (node) {
      node.setAttribute("aria-pressed", node.dataset.value === state.month ? "true" : "false");
    });
  }

  function each(parent, fn) {
    Array.prototype.forEach.call(parent.children, fn);
  }

  /* ---------------- 视图切换（tab 语义 + 方向键） ---------------- */

  function visibleTabs() {
    return Array.prototype.filter.call(
      el.viewSwitch.querySelectorAll("[data-view]"),
      function (btn) { return !btn.hidden; }
    );
  }

  function wireTabs() {
    var resultsTab = el.viewSwitch.querySelector('[data-view="results"]');
    if (!hasEvents) {
      if (resultsTab) resultsTab.hidden = true;
      el.viewSwitch.hidden = true;
    }

    el.viewSwitch.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("[data-view]") : null;
      if (btn) setView(btn.dataset.view);
    });

    el.viewSwitch.addEventListener("keydown", function (e) {
      var tabs = visibleTabs();
      var i = tabs.indexOf(document.activeElement);
      if (i === -1) return;

      var next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = tabs[(i + 1) % tabs.length];
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (e.key === "Home") next = tabs[0];
      else if (e.key === "End") next = tabs[tabs.length - 1];
      if (!next) return;

      e.preventDefault();
      next.focus();
      setView(next.dataset.view);
    });
  }

  function setView(view) {
    view = view === "results" ? "results" : "timeline";
    if (view === "results" && !hasEvents) return;

    if (state.view !== view) {
      if (view === "results") {
        savedFilters = { type: state.type, platform: state.platform, month: state.month };
        state.type = ALL;
        state.platform = ALL;
        state.month = ALL;
      } else {
        state.type = savedFilters.type;
        state.platform = savedFilters.platform;
        state.month = savedFilters.month;
      }
      state.view = view;
    }

    sync();
    syncView();
  }

  function syncView() {
    document.body.dataset.view = state.view;

    each(el.viewSwitch, function (btn) {
      var active = btn.dataset.view === state.view;
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.tabIndex = active ? 0 : -1;
    });

    if (state.view === "results") {
      el.timeline.hidden = true;
      el.results.hidden = false;
    } else {
      el.results.hidden = true;
      el.timeline.hidden = false;
    }

    render();
  }

  /* ---------------- URL 状态 ---------------- */

  function applyHash() {
    var hash = location.hash;
    if (hash.indexOf("#?") !== 0) return;
    var params = new URLSearchParams(hash.slice(2));

    if (params.get("view") === "results" && hasEvents) state.view = "results";

    var type = params.get("type");
    if (type && TYPE_ORDER.indexOf(type) !== -1) state.type = type;

    var platform = params.get("platform");
    if (platform) state.platform = platform;

    var month = parseInt(params.get("month"), 10);
    if (month >= 1 && month <= 12) state.month = String(month);

    var q = params.get("q");
    if (q) {
      state.query = q;
      el.search.value = q;
    }
  }

  function writeHash() {
    var params = new URLSearchParams();
    if (state.view !== "timeline") params.set("view", state.view);
    if (state.type !== ALL) params.set("type", state.type);
    if (state.platform !== ALL) params.set("platform", state.platform);
    if (state.month !== ALL) params.set("month", state.month);
    var q = state.query.trim();
    if (q) params.set("q", q);

    var qs = params.toString();
    var next = qs ? "#?" + qs : location.pathname + location.search;
    history.replaceState(null, "", next);
  }

  window.addEventListener("hashchange", function () {
    if (location.hash.indexOf("#?") !== 0) return;
    state.type = ALL;
    state.platform = ALL;
    state.month = ALL;
    state.query = "";
    el.search.value = "";
    state.view = "timeline";
    applyHash();
    sync();
    syncView();
  });

  /* ---------------- 渲染入口 ---------------- */

  function render() {
    var visible = records.filter(match);
    if (state.view === "results") {
      el.years.hidden = true;
      renderResults(visible);
    } else {
      renderYearNav(visible);
      renderTimeline(visible);
    }
    writeHash();
  }

  function setCount(text) {
    el.count.textContent = text || "";
  }

  function showEmpty(text) {
    el.empty.hidden = !text;
    if (text) el.empty.textContent = text;
  }

  /* ---------------- 时间线 ---------------- */

  function renderTimeline(visible) {
    el.timeline.textContent = "";

    if (!records.length) {
      setCount("");
      showEmpty("还没有任何记录。在 data/records.csv 中新增一行，运行 python tools/csv_to_records.py 后刷新页面即可。");
      return;
    }

    setCount(
      visible.length === records.length
        ? "共 " + records.length + " 条记录"
        : "共 " + records.length + " 条记录，当前显示 " + visible.length + " 条"
    );

    if (!visible.length) {
      showEmpty("没有符合条件的记录。清空搜索框，或把类型与平台切回「全部」。");
      return;
    }
    showEmpty("");

    var words = queryWords();
    visible.forEach(function (rec) {
      var block = document.getElementById("year-" + rec.date.y);
      if (!block) {
        block = buildYearBlock(rec.date.y);
        el.timeline.appendChild(block);
      }
      block.querySelector(".entries").appendChild(buildEntry(rec, words));
      var counter = block.querySelector(".year-count");
      counter.dataset.n = String(Number(counter.dataset.n) + 1);
      counter.textContent = counter.dataset.n + " 条";
    });

    watchYears();
  }

  function buildYearBlock(year) {
    var section = document.createElement("section");
    section.className = "year-block";
    section.id = "year-" + year;

    var head = document.createElement("header");
    head.className = "year-head";

    var title = document.createElement("h2");
    title.className = "year-title";
    title.textContent = year;

    var counter = document.createElement("span");
    counter.className = "year-count";
    counter.dataset.n = "0";

    head.appendChild(title);
    head.appendChild(counter);

    var list = document.createElement("ol");
    list.className = "entries";

    section.appendChild(head);
    section.appendChild(list);
    return section;
  }

  var yearObserver = null;

  function watchYears() {
    if (!("IntersectionObserver" in window)) return;
    if (yearObserver) yearObserver.disconnect();

    yearObserver = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          var year = entry.target.id.replace("year-", "");
          each(el.years, function (btn) {
            if (btn.dataset.year === year) btn.setAttribute("aria-current", "true");
            else btn.removeAttribute("aria-current");
          });
        });
      },
      { rootMargin: "-88px 0px -70% 0px", threshold: 0 }
    );

    el.timeline.querySelectorAll(".year-block").forEach(function (block) {
      yearObserver.observe(block);
    });
  }

  function buildEntry(rec, words) {
    var li = document.createElement("li");
    li.className = "entry";
    li.id = rec.id;

    var time = document.createElement("time");
    time.className = "entry-date";
    time.dateTime = rec.date.iso;
    time.textContent = rec.date.iso.slice(5);

    var body = document.createElement("div");
    body.className = "entry-body";

    var title = document.createElement("h3");
    title.className = "entry-title";
    appendHighlighted(title, rec.title, words);
    body.appendChild(title);

    var metaText = [rec.type, rec.platform, rec.event].filter(Boolean).join(" · ");
    if (metaText) {
      var metaEl = document.createElement("p");
      metaEl.className = "entry-meta";
      appendHighlighted(metaEl, metaText, words);
      body.appendChild(metaEl);
    }

    var actions = document.createElement("div");
    actions.className = "entry-actions";
    appendLinks(actions, rec, "查看源内容");

    li.appendChild(time);
    li.appendChild(body);
    li.appendChild(actions);
    return li;
  }

  function appendLinks(parent, rec, mainLabel) {
    if (rec.url) parent.appendChild(outLink(rec.url, mainLabel));
    rec.links.forEach(function (extra) {
      parent.appendChild(outLink(extra.url, extra.name));
    });
    if (!parent.children.length) {
      var none = document.createElement("span");
      none.className = "no-link";
      none.textContent = "暂无链接";
      parent.appendChild(none);
    }
  }

  function outLink(url, text) {
    var a = document.createElement("a");
    a.className = "link-out";
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = text;
    a.insertAdjacentHTML(
      "beforeend",
      '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M8 16L16 8"></path><path d="M9 8h7v7"></path></svg>'
    );
    return a;
  }

  /* ---------------- 赛事（按赛事分组） ---------------- */

  function renderResults(visible) {
    el.results.textContent = "";

    var stages = visible.filter(function (rec) { return rec.type === "赛事"; });
    var groups = groupEvents(stages);

    if (!groups.length) {
      setCount("");
      showEmpty(
        records.some(function (r) { return r.type === "赛事"; })
          ? "没有符合条件的赛事记录。清空搜索框再试。"
          : "还没有赛事记录。把类型填成「赛事」并在 event 列写上赛事名称，重新生成数据即可。"
      );
      return;
    }
    showEmpty("");
    setCount(groups.length + " 项赛事 · " + stages.length + " 场记录");

    var words = queryWords();
    el.results.appendChild(buildEventIndex(groups));

    groups.forEach(function (group) {
      el.results.appendChild(buildEvent(group, words));
    });
  }

  function groupEvents(stages) {
    var map = {};
    var groups = [];
    stages.forEach(function (rec) {
      var key = rec.event || "未归类赛事";
      var group = map[key];
      if (!group) {
        group = { name: key, stages: [], first: rec.date, last: rec.date };
        map[key] = group;
        groups.push(group);
      }
      group.stages.push(rec);
      if (rec.date.sortKey < group.first.sortKey) group.first = rec.date;
      if (rec.date.sortKey > group.last.sortKey) group.last = rec.date;
    });
    groups.forEach(function (group) {
      group.stages.sort(function (a, b) {
        return a.date.sortKey - b.date.sortKey;
      });
    });
    groups.sort(function (a, b) { return b.last.sortKey - a.last.sortKey; });
    return groups;
  }

  function buildEventIndex(groups) {
    var nav = document.createElement("nav");
    nav.className = "event-index";
    nav.setAttribute("aria-label", "赛事索引");

    groups.forEach(function (group) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.appendChild(document.createTextNode(group.name));
      var n = document.createElement("span");
      n.className = "year-n";
      n.textContent = String(group.stages.length);
      btn.appendChild(n);
      btn.addEventListener("click", function () {
        var target = document.getElementById("event-" + slug(group.name));
        if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      nav.appendChild(btn);
    });

    return nav;
  }

  function buildEvent(group, words) {
    var card = document.createElement("article");
    card.className = "event";
    card.id = "event-" + slug(group.name);

    var head = document.createElement("header");
    head.className = "event-head";

    var name = document.createElement("h2");
    name.className = "event-name";
    appendHighlighted(name, group.name, words);

    var metaEl = document.createElement("p");
    metaEl.className = "event-meta";
    metaEl.textContent =
      (group.first.iso === group.last.iso ? group.first.iso : group.first.iso + " — " + group.last.iso) +
      " · " + group.stages.length + " 场";

    head.appendChild(name);
    head.appendChild(metaEl);
    card.appendChild(head);

    var list = document.createElement("ol");
    group.stages.forEach(function (rec) {
      list.appendChild(buildStage(rec, words));
    });
    card.appendChild(list);

    return card;
  }

  function buildStage(rec, words) {
    var li = document.createElement("li");
    li.className = "stage";
    li.id = rec.id;

    var time = document.createElement("time");
    time.className = "stage-date";
    time.dateTime = rec.date.iso;
    time.textContent = rec.date.iso.slice(5);

    var title = document.createElement("h3");
    title.className = "stage-title";
    appendHighlighted(title, rec.title, words);

    var links = document.createElement("div");
    links.className = "stage-links";
    appendLinks(links, rec, "源内容");

    li.appendChild(time);
    li.appendChild(title);
    li.appendChild(links);
    return li;
  }

  function slug(text) {
    var h = 0;
    for (var i = 0; i < text.length; i += 1) h = (h * 31 + text.charCodeAt(i)) | 0;
    return Math.abs(h).toString(36);
  }

  /* ---------------- 搜索 ---------------- */

  function wireSearch() {
    el.search.addEventListener("input", function () {
      state.query = el.search.value;
      render();
    });

    document.addEventListener("keydown", function (e) {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
      var tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || (e.target && e.target.isContentEditable)) return;
      e.preventDefault();
      el.search.focus();
    });
  }

  function queryWords() {
    var q = state.query.trim().toLowerCase();
    return q ? q.split(/\s+/).filter(Boolean) : [];
  }

  function appendHighlighted(parent, text, words) {
    if (!words.length) {
      parent.appendChild(document.createTextNode(text));
      return;
    }

    var lower = text.toLowerCase();
    if (lower.length !== text.length) {
      parent.appendChild(document.createTextNode(text));
      return;
    }

    var ranges = [];
    words.forEach(function (word) {
      var from = 0;
      while (from <= lower.length) {
        var at = lower.indexOf(word, from);
        if (at === -1) break;
        ranges.push([at, at + word.length]);
        from = at + word.length;
      }
    });

    if (!ranges.length) {
      parent.appendChild(document.createTextNode(text));
      return;
    }

    ranges.sort(function (a, b) { return a[0] - b[0]; });
    var merged = [];
    ranges.forEach(function (r) {
      var last = merged[merged.length - 1];
      if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
      else merged.push([r[0], r[1]]);
    });

    var pos = 0;
    merged.forEach(function (r) {
      if (r[0] > pos) parent.appendChild(document.createTextNode(text.slice(pos, r[0])));
      var mark = document.createElement("mark");
      mark.textContent = text.slice(r[0], r[1]);
      parent.appendChild(mark);
      pos = r[1];
    });
    if (pos < text.length) parent.appendChild(document.createTextNode(text.slice(pos)));
  }

  function match(rec) {
    if (state.type !== ALL && rec.type !== state.type) return false;
    if (state.platform !== ALL && rec.platform !== state.platform) return false;
    if (state.month !== ALL && rec.date.m !== Number(state.month)) return false;

    var words = queryWords();
    if (!words.length) return true;

    var haystack = [rec.title, rec.platform, rec.type, rec.event].join(" ").toLowerCase();
    return words.every(function (word) {
      return haystack.indexOf(word) !== -1;
    });
  }

  /* ---------------- 回到顶部 ---------------- */

  function wireToTop() {
    if (!el.toTop) return;
    window.addEventListener(
      "scroll",
      function () {
        el.toTop.hidden = window.scrollY < 480;
      },
      { passive: true }
    );
    el.toTop.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  /* ---------------- 数据规整 ---------------- */

  function normalize(item) {
    if (!item || typeof item !== "object") return null;
    var date = parseDate(item.date);
    if (!date) return null;

    var title = str(item.title) || "未命名记录";
    var id = str(item.id).replace(/[^\w-]/g, "");

    return {
      id: id || "rec-" + date.sortKey + "-" + slug(title + date.iso),
      date: date,
      type: normalizeType(item.type),
      platform: normalizePlatform(item.platform),
      event: str(item.event),
      title: title,
      links: toLinks(item.links),
      url: safeUrl(item.url),
      sortKey: date.sortKey
    };
  }

  function parseDate(value) {
    var raw = str(value);
    if (!raw) return null;
    var y, m, d;
    var m1 = raw.match(/^(\d{4})[-/.](\d{1,2})(?:[-/.](\d{1,2}))?$/);
    if (m1) {
      y = +m1[1];
      m = +m1[2];
      d = m1[3] ? +m1[3] : 0;
    } else {
      var dt = new Date(raw);
      if (isNaN(dt.getTime())) return null;
      y = dt.getFullYear();
      m = dt.getMonth() + 1;
      d = dt.getDate();
    }
    if (m < 1 || m > 12 || d < 0 || d > 31) return null;
    return {
      y: y,
      m: m,
      d: d,
      iso: y + "-" + pad(m) + (d ? "-" + pad(d) : ""),
      sortKey: y * 10000 + m * 100 + d
    };
  }

  function normalizeType(value) {
    var raw = str(value).replace(/\s+/g, "");
    if (!raw) return "其他";
    if (TYPE_ORDER.indexOf(raw) !== -1) return raw;
    if (/赛事|比赛|联赛|决赛|季后赛/.test(raw)) return "赛事";
    if (/直播/.test(raw)) return "直播";
    if (/采访|专访|节目/.test(raw)) return "采访";
    if (/活动|代言|商业|综艺|见面会|商演|发布会/.test(raw)) return "活动";
    if (/微博|抖音|小红书|B站|快手|社媒|发布|视频/.test(raw)) return "社媒发布";
    return "其他";
  }

  function normalizePlatform(value) {
    var raw = str(value);
    if (!raw) return "";
    return PLATFORM_ALIASES[raw.toLowerCase()] || raw;
  }

  function toLinks(value) {
    var out = [];
    if (Array.isArray(value)) {
      value.forEach(function (item) {
        if (typeof item === "string") {
          var u = safeUrl(item);
          if (u) out.push({ name: "链接", url: u });
        } else if (item && typeof item === "object") {
          var url = safeUrl(item.url);
          if (url) out.push({ name: str(item.name) || "链接", url: url });
        }
      });
      return out;
    }
    str(value).split(/[;；]/).forEach(function (part) {
      part = part.trim();
      if (!part) return;
      var name = "链接";
      var url = part;
      if (part.indexOf("::") !== -1) {
        var pair = part.split("::");
        name = pair.shift().trim() || name;
        url = pair.join("::").trim();
      } else if (part.indexOf("|") !== -1) {
        var pair2 = part.split("|");
        name = pair2.shift().trim() || name;
        url = pair2.join("|").trim();
      }
      var safe = safeUrl(url);
      if (safe) out.push({ name: name, url: safe });
    });
    return out;
  }

  function safeUrl(value) {
    var url = str(value);
    return /^https?:\/\//i.test(url) ? url : "";
  }

  function safeImageUrl(value) {
    var url = str(value);
    return /^(https?:\/\/|assets\/)/i.test(url) ? url : "";
  }

  function str(value) {
    return value == null ? "" : String(value).trim();
  }

  function pad(n) {
    return n < 10 ? "0" + n : String(n);
  }
})();
