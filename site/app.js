/* INSERT COIN: Asuran's 2026 on DEV. A dependency-free, hash-routed arcade archive. */
(() => {
  "use strict";

  const ART = {
    w1: "w_bugswamp", w2: "w_weekend", w3: "w_sanity", w4: "w_kaggle",
    w5: "w_dogfood", w6: "w_gemma", w7: "w_chess", w8: "w_presage",
    side: "sidequests",
  };
  // Map node positions (percent of the map box), drawn as a winding path.
  const POS = [[8, 80], [20, 54], [32, 78], [44, 50], [56, 74], [68, 46], [80, 72], [90, 38], [74, 16]];
  const CRITERIA = [
    ["creativity", "CREATIVITY"],
    ["technical_execution", "TECH EXEC"],
    ["writing_quality", "WRITING"],
    ["partner_tech_use", "PARTNER TECH"],
  ];
  const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  const main = document.getElementById("main");
  const hud = document.getElementById("hud");
  let DATA = null;
  let mapIndex = 0;
  let rollObserver = null;

  /* ---------- tiny DOM helpers (no innerHTML with data) ---------- */
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "class") n.className = v;
        else if (k === "style") n.setAttribute("style", v);
        else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
        else n.setAttribute(k, v === true ? "" : String(v));
      }
    }
    for (const kid of kids.flat()) {
      if (kid == null || kid === false) continue;
      n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return n;
  }
  const SVGNS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, ...kids) {
    const n = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, String(v));
    kids.forEach((k) => n.append(k));
    return n;
  }
  const fmt = (n) => Number(n).toLocaleString("en-US");
  const pad6 = (n) => String(Math.max(0, Math.round(n))).padStart(6, "0");
  const safeUrl = (u) => (/^https:\/\/dev\.to\//.test(u || "") ? u : null);
  const shortJudge = (id) => id.replace(/^google\//, "").replace(/-preview$/, "").replace(/-a4b-it$/, "").toUpperCase();
  const img = (name) => `img/${name}.jpg`;
  function niceDate(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    return `${MONTHS[m - 1]} ${String(d).padStart(2, "0")} ${y}`;
  }
  function worldShort(w) { return w.name.replace(/^WORLD \d+:\s*(THE\s+)?/i, ""); }
  function worldNum(w) { return Number(w.id.replace(/\D/g, "")); }

  function arrow(dir) { return el("span", { class: `arr arr-${dir}`, "aria-hidden": "true" }); }
  function starIcon() {
    return svg("svg", { viewBox: "0 0 7 7", "aria-hidden": "true", "shape-rendering": "crispEdges" },
      svg("path", { d: "M3 0h1v1h1v1h2v1h-1v1h-1v1h1v1h1v1h-2v-1h-1v-1h-1v1h-1v1h-2v-1h1v-1h1v-1h-1v-1h-1v-1h2v-1h1z", fill: "#0a0f1f" }));
  }

  /* ---------- rolling score ---------- */
  function rollScore(node) {
    const target = Number(node.dataset.score);
    if (reduceMotion.matches) { node.textContent = pad6(target); return; }
    const dur = 1100, t0 = performance.now();
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur);
      const e = 1 - Math.pow(1 - p, 3);
      node.textContent = pad6(target * e);
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function watchRolls(root) {
    if (rollObserver) rollObserver.disconnect();
    const nodes = root.querySelectorAll(".roll[data-score]");
    if (!("IntersectionObserver" in window)) { nodes.forEach(rollScore); return; }
    rollObserver = new IntersectionObserver((entries) => {
      for (const en of entries) {
        if (en.isIntersecting) { rollObserver.unobserve(en.target); rollScore(en.target); }
      }
    }, { threshold: 0.3 });
    nodes.forEach((n) => rollObserver.observe(n));
  }

  /* ---------- screens ---------- */
  function titleScreen() {
    const d = DATA;
    return el("section", { class: "title-screen", "aria-labelledby": "title-h" },
      el("div", { class: "title-bg" },
        el("img", { src: img("title"), alt: "Pixel-art arcade cabinet glowing indigo and magenta, its screen showing a swirling vortex", width: 1600, height: 893 })),
      el("div", {},
        el("h1", { id: "title-h", class: "title-logo", tabindex: "-1" }, "INSERT COIN"),
        el("p", { class: "title-sub" }, `${d.player.name}'s 2026 on DEV`)),
      el("div", { "aria-hidden": "true" }),
      el("div", { class: "title-bottom" },
        el("p", { class: "title-intro" }, d.captions.intro),
        el("button", { class: "btn press-start", type: "button", id: "press-start", onclick: () => go("#/map") },
          el("span", { class: "blink" }, arrow("r")), "PRESS START"),
        el("p", { class: "title-foot" },
          `@${d.player.username} · ${d.stats.levels} levels · ${d.stats.side_quests} side quests · judged by ${d.judges.length} Google AI models`)));
  }

  function mapNodes() {
    const nodes = DATA.worlds.map((w, i) => ({
      key: w.id, href: `#/world/${w.id}`, label: worldShort(w), glyph: String(worldNum(w)),
      boss: w.levels.some((l) => l.post_id === DATA.boss_level.post_id), world: w, pos: POS[i],
    }));
    nodes.push({ key: "side", href: "#/side-quests", label: "SIDE QUESTS", side: true, pos: POS[8] });
    return nodes;
  }

  function mapScreen() {
    const nodes = mapNodes();
    mapIndex = Math.min(mapIndex, nodes.length - 1);
    const pts = nodes.map((n) => n.pos.join(",")).join(" ");
    const info = el("div", { class: "panel map-info", "aria-live": "polite" });
    const player = el("div", { class: "player", "aria-hidden": "true" },
      svg("svg", { viewBox: "0 0 7 7", "shape-rendering": "crispEdges" },
        svg("path", { d: "M2 0h3v1h1v2h-1v1h1v1h-1v2h-1v-2h-1v2h-1v-2h-1v-1h1v-1h-1v-2h1z", fill: "#ffd23f" }),
        svg("path", { d: "M2 1h1v1h-1zM4 1h1v1h-1z", fill: "#0a0f1f" })));

    const buttons = nodes.map((n, i) => {
      const meta = n.world
        ? `${n.world.name}, ${n.world.partner}, ${n.world.levels.length} level${n.world.levels.length === 1 ? "" : "s"}, score ${n.world.total}`
        : `Side quests, ${DATA.side_quests.length} unscored posts`;
      const b = el("button", {
        type: "button", class: `node${n.boss ? " boss" : ""}${n.side ? " side" : ""}${n.pos[1] >= 50 ? " flip" : ""}`,
        style: `--x:${n.pos[0]}%;--y:${n.pos[1]}%`, "aria-label": meta, tabindex: i === mapIndex ? "0" : "-1",
        onclick: () => { mapIndex = i; go(n.href); },
        onfocus: () => select(i), onmouseenter: () => select(i),
      }, el("span", { "aria-hidden": "true" }, n.side ? starIcon() : n.glyph), el("span", { class: "node-label", "aria-hidden": "true" }, n.label));
      return b;
    });

    function select(i) {
      mapIndex = i;
      const n = nodes[i];
      buttons.forEach((b, j) => { b.setAttribute("aria-current", j === i ? "true" : "false"); b.tabIndex = j === i ? 0 : -1; });
      player.style.setProperty("--x", n.pos[0] + "%");
      player.style.setProperty("--y", n.pos[1] + "%");
      const w = n.world;
      info.replaceChildren(
        el("img", { src: img(ART[n.key]), alt: w ? `Pixel-art scene for ${w.name}` : "Pixel-art scene of the side quests", width: 1600, height: 893, loading: "lazy" }),
        el("h2", {}, w ? w.name : "SIDE QUESTS"),
        w ? el("p", { class: "cyan" }, `PARTNER: ${w.partner}`) : el("p", { class: "cyan" }, "BONUS STAGES · NOT SCORED"),
        el("p", {}, w ? DATA.captions.worlds[w.id] : DATA.captions.side_quests),
        el("div", { class: "map-meta" },
          w ? [el("span", {}, `LEVELS ${w.levels.length}`), el("span", { class: "gold" }, `SCORE ${pad6(w.total)}`)]
            : [el("span", {}, `QUESTS ${DATA.side_quests.length}`)],
          n.boss ? el("span", { class: "magenta" }, "BOSS INSIDE") : null),
        el("a", { class: "btn", href: n.href }, "ENTER", arrow("r")));
    }

    const map = el("div", {
      class: "map", role: "group", "aria-label": "World map. Use arrow keys to move, Enter to play.",
      onkeydown: (e) => {
        const k = e.key;
        let next = null;
        if (k === "ArrowRight" || k === "ArrowDown") next = (mapIndex + 1) % nodes.length;
        else if (k === "ArrowLeft" || k === "ArrowUp") next = (mapIndex - 1 + nodes.length) % nodes.length;
        else if (k === "Home") next = 0;
        else if (k === "End") next = nodes.length - 1;
        if (next != null) { e.preventDefault(); buttons[next].focus(); }
      },
    },
      svg("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true" },
        svg("g", {}, svg("polyline", { class: "map-path", points: pts }), svg("polyline", { class: "map-path-dots", points: pts }))),
      buttons, player);

    const screen = el("section", { class: "wrap", "aria-labelledby": "map-h" },
      el("p", { class: "kicker" }, "Stage select"),
      el("h1", { id: "map-h", class: "screen-title", tabindex: "-1" }, "WORLD MAP"),
      el("div", { class: "map-layout" }, map,
        el("div", {}, info,
          el("p", { class: "map-hint" }, el("kbd", {}, "ARROWS"), " move · ", el("kbd", {}, "ENTER"), " play · click or tap a node"))));
    select(mapIndex);
    return screen;
  }

  function judgeTable(level) {
    const judges = DATA.judges.filter((j) => level.scores[j]);
    return el("table", { class: "judges" },
      el("caption", {}, "JUDGE SCORES (1 TO 10)"),
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, el("span", { class: "sr-only" }, "Criterion")),
        judges.map((j) => el("th", { scope: "col", title: j }, shortJudge(j))))),
      el("tbody", {}, CRITERIA.map(([key, label]) =>
        el("tr", {}, el("th", { scope: "row" }, label),
          judges.map((j) => {
            const v = Number(level.scores[j][key]) || 0;
            const tone = v >= 10 ? " hi" : v <= 6 ? " lo" : "";
            return el("td", {}, el("div", { class: "cell" },
              el("span", { class: `bar${tone}`, role: "img", "aria-label": `${shortJudge(j)} ${label.toLowerCase()} ${v} of 10` },
                Array.from({ length: 10 }, (_, i) => el("i", { class: i < v ? "on" : null }))),
              el("span", { class: "num", "aria-hidden": "true" }, v)));
          })))));
  }

  function levelCard(w, level, idx) {
    const isBoss = level.post_id === DATA.boss_level.post_id;
    const url = safeUrl(level.url);
    const quoteBy = DATA.judges.find((j) => level.scores[j] && level.scores[j].comment === level.comment);
    const bonus = level.score - level.judge_points;
    return el("li", { class: `card${isBoss ? " is-boss" : ""}` },
      el("div", { class: "card-top" },
        el("span", {}, el("span", { class: "lvl-tag" }, `LEVEL ${worldNum(w)}-${idx + 1}`), isBoss ? el("span", { class: "boss-tag" }, "BOSS") : null),
        el("time", { datetime: level.date }, niceDate(level.date))),
      el("h3", {}, url ? el("a", { href: url, target: "_blank", rel: "noopener" }, level.title, el("span", { class: "sr-only" }, " (opens DEV post in new tab)")) : level.title),
      el("div", { class: "score-row" },
        el("div", {},
          el("span", { class: "roll-label" }, "SCORE"),
          el("span", { class: "sr-only" }, String(level.score)),
          el("span", { class: "roll", "data-score": level.score, "aria-hidden": "true" }, reduceMotion.matches ? pad6(level.score) : "000000")),
        el("div", { class: "breakdown" },
          el("div", {}, "JUDGES ", el("b", {}, fmt(level.judge_points))),
          el("div", {}, `+ ${level.reactions} REACT × 50 + ${level.comments} CMT × 100 = `, el("b", {}, fmt(bonus))))),
      el("span", { class: "powerup" }, starIcon(), el("span", {}, "POWER-UP: ", level.power_up)),
      el("blockquote", { class: "quote" },
        el("p", {}, `“${level.comment}”`),
        quoteBy ? el("footer", {}, `JUDGE: ${quoteBy}`) : null),
      judgeTable(level),
      el("details", { class: "all-comments" },
        el("summary", {}, "ALL JUDGE COMMENTS"),
        el("ul", {}, DATA.judges.filter((j) => level.scores[j]).map((j) =>
          el("li", {}, el("b", {}, `${j} · power-up: ${level.scores[j].power_up}`), level.scores[j].comment)))));
  }

  function worldScreen(id) {
    const i = DATA.worlds.findIndex((w) => w.id === id);
    if (i < 0) return notFound();
    const w = DATA.worlds[i];
    mapIndex = i;
    const prev = DATA.worlds[i - 1], next = DATA.worlds[i + 1];
    return el("article", { "aria-labelledby": "world-h" },
      el("header", { class: "world-hero" },
        el("img", { src: img(ART[w.id]), alt: `Pixel-art scene for ${w.name}`, width: 1600, height: 893 }),
        el("div", { class: "wrap" },
          el("p", { class: "kicker" }, `${w.levels.length} level${w.levels.length === 1 ? "" : "s"} · ${w.months.map((m) => MONTHS[Number(m.slice(5)) - 1]).join(" / ")} 2026`),
          el("h1", { id: "world-h", tabindex: "-1" }, w.name),
          el("p", { class: "partner" }, `PARTNER: ${w.partner}`),
          el("p", { class: "caption" }, DATA.captions.worlds[w.id] || ""))),
      el("div", { class: "wrap" },
        el("div", { class: "world-bar" },
          el("p", { class: "world-total" }, "WORLD TOTAL ", el("b", {}, pad6(w.total))),
          el("nav", { class: "world-nav", "aria-label": "World navigation" },
            el("a", { class: "btn ghost", href: "#/map" }, arrow("l"), "MAP"),
            prev ? el("a", { class: "btn alt", href: `#/world/${prev.id}` }, arrow("l"), `WORLD ${worldNum(prev)}`) : null,
            next ? el("a", { class: "btn alt", href: `#/world/${next.id}` }, `WORLD ${worldNum(next)}`, arrow("r"))
              : el("a", { class: "btn alt", href: "#/side-quests" }, "SIDE QUESTS", arrow("r")))),
        el("ol", { class: `levels${w.levels.length === 1 ? " single" : ""}` }, w.levels.map((l, idx) => levelCard(w, l, idx)))));
  }

  function sideQuestScreen() {
    mapIndex = DATA.worlds.length;
    const last = DATA.worlds[DATA.worlds.length - 1];
    return el("article", { "aria-labelledby": "sq-h" },
      el("header", { class: "world-hero" },
        el("img", { src: img("sidequests"), alt: "Pixel-art scene of the side quests", width: 1600, height: 893 }),
        el("div", { class: "wrap" },
          el("p", { class: "kicker" }, "Bonus stages · not scored"),
          el("h1", { id: "sq-h", tabindex: "-1" }, "SIDE QUESTS"),
          el("p", { class: "caption" }, DATA.captions.side_quests))),
      el("div", { class: "wrap" },
        el("div", { class: "world-bar" },
          el("p", { class: "world-total" }, "QUESTS CLEARED ", el("b", {}, DATA.side_quests.length)),
          el("nav", { class: "world-nav", "aria-label": "World navigation" },
            el("a", { class: "btn ghost", href: "#/map" }, arrow("l"), "MAP"),
            el("a", { class: "btn alt", href: `#/world/${last.id}` }, arrow("l"), `WORLD ${worldNum(last)}`),
            el("a", { class: "btn", href: "#/scores" }, "HIGH SCORES", arrow("r")))),
        el("ol", { class: "quests" }, DATA.side_quests.map((q, i) => {
          const url = safeUrl(q.url);
          return el("li", { class: "quest" },
            el("span", { class: "q-num", "aria-hidden": "true" }, starIcon(), String(i + 1)),
            url ? el("a", { href: url, target: "_blank", rel: "noopener" }, q.title, el("span", { class: "sr-only" }, " (opens in new tab)")) : el("span", {}, q.title),
            el("span", { class: "q-meta" }, el("time", { datetime: q.date }, niceDate(q.date)), ` · ${q.reactions} REACT · ${q.comments} CMT`));
        }))));
  }

  function scoresScreen() {
    const d = DATA;
    const ranked = [...d.worlds].sort((a, b) => b.total - a.total);
    const ord = (n) => n + ({ 1: "ST", 2: "ND", 3: "RD" }[n % 100 > 10 && n % 100 < 14 ? 0 : n % 10] || "TH");
    let bossLevel = null, bossWorld = null;
    for (const w of d.worlds) for (const l of w.levels) if (l.post_id === d.boss_level.post_id) { bossLevel = l; bossWorld = w; }
    const total = d.worlds.reduce((s, w) => s + w.total, 0);

    const table = el("table", { class: "hs" },
      el("caption", { class: "sr-only" }, "World totals ranked by score"),
      el("thead", {}, el("tr", {},
        el("th", { scope: "col" }, "RANK"), el("th", { scope: "col" }, "WORLD"),
        el("th", { scope: "col", class: "r" }, "LVLS"), el("th", { scope: "col", class: "r" }, "SCORE"))),
      el("tbody", {}, ranked.map((w, i) => el("tr", {},
        el("td", { class: "rank" }, ord(i + 1)),
        el("th", { scope: "row" }, el("a", { href: `#/world/${w.id}` }, w.name.replace(/^WORLD (\d+):/, "W$1")), el("div", { class: "small" }, w.partner)),
        el("td", { class: "r" }, w.levels.length),
        el("td", { class: "r" }, pad6(w.total))))),
      el("tfoot", {},
        el("tr", { class: "boss-row" },
          el("td", { class: "rank" }, "BOSS"),
          el("th", { scope: "row" }, bossLevel && safeUrl(bossLevel.url)
            ? el("a", { href: bossLevel.url, target: "_blank", rel: "noopener" }, d.boss_level.title)
            : d.boss_level.title, bossWorld ? el("div", { class: "small" }, `BOSS LEVEL · ${bossWorld.name}`) : null),
          el("td", { class: "r" }, "1"),
          el("td", { class: "r" }, pad6(d.boss_level.score))),
        el("tr", {},
          el("td", {}, ""), el("th", { scope: "row", class: "gold" }, "GRAND TOTAL"),
          el("td", { class: "r" }, d.stats.levels),
          el("td", { class: "r grand" }, pad6(d.high_score)))));

    const ex = bossLevel;
    const exMean = ex ? CRITERIA.reduce((s, [k]) => s + d.judges.reduce((t, j) => t + (ex.scores[j] ? ex.scores[j][k] : 0), 0), 0) / (CRITERIA.length * d.judges.filter((j) => ex.scores[j]).length) : 0;

    const how = el("section", { class: "panel", "aria-labelledby": "how-h" },
      el("h2", { id: "how-h" }, "How it was scored"),
      el("p", { class: "formula" }, d.formula),
      ex ? el("p", { class: "small" },
        `Example, the boss level: mean ${exMean.toFixed(4)} × 1000 = ${fmt(ex.judge_points)} judge points, + ${ex.reactions} reactions × 50 + ${ex.comments} comments × 100 = ${fmt(ex.score)}.`) : null,
      el("h2", {}, "Judges"),
      el("ul", { class: "judge-list" }, d.judges.map((j) => el("li", {},
        el("code", {}, j),
        el("span", { class: "small" }, `${(d.gemini_usage.by_model || {})[j] || 0} calls`)))),
      el("p", { class: "small" },
        `Each judge rated creativity, technical execution, writing quality and partner tech use from 1 to 10. ${d.gemini_usage.model_calls} model calls in total. Captions narrated by `,
        el("code", { class: "gold" }, d.gemini_usage.narrator), ". ",
        d.missing_judgements.length ? `${d.missing_judgements.length} judgements missing.` : "No missing judgements."),
      total !== d.high_score ? el("p", { class: "magenta" }, `Note: world totals sum to ${total}.`) : null);

    return el("section", { class: "wrap", "aria-labelledby": "hs-h" },
      el("p", { class: "kicker" }, "Hall of fame"),
      el("h1", { id: "hs-h", class: "screen-title", tabindex: "-1" }, "HIGH SCORES"),
      el("div", { class: "scores-layout" }, el("div", { class: "panel" }, table), how),
      el("div", { class: "finale" },
        el("img", { src: img("finale_2027"), alt: "Pixel-art finale scene teasing 2027", width: 1600, height: 893, loading: "lazy" }),
        el("div", { class: "finale-text" },
          el("div", {}, el("h2", {}, "GAME OVER"), el("p", {}, d.captions.outro)),
          el("a", { class: "btn", href: "#/" }, "INSERT COIN", arrow("r")))));
  }

  function statsScreen() {
    const s = DATA.stats;
    const tiles = [
      [s.posts, "POSTS"], [s.levels, "LEVELS"], [s.side_quests, "SIDE QUESTS"], [s.reactions, "REACTIONS"],
      [s.comments, "COMMENTS"], [s.words, "WORDS"], [s.reading_minutes, "READ MINUTES"], [DATA.gemini_usage.model_calls, "AI JUDGE CALLS"],
    ];
    const months = Object.entries(s.posts_by_month).sort();
    const maxTag = Math.max(...s.top_tags.map((t) => t[1]));
    return el("section", { class: "wrap", "aria-labelledby": "st-h" },
      el("p", { class: "kicker" }, "Player stats"),
      el("h1", { id: "st-h", class: "screen-title", tabindex: "-1" }, "STATS"),
      el("ul", { class: "tiles" }, tiles.map(([v, l]) => el("li", { class: "tile" }, el("b", {}, fmt(v)), el("span", {}, l)))),
      el("div", { class: "stats-layout" },
        el("section", { class: "panel", "aria-labelledby": "pbm-h" },
          el("h2", { id: "pbm-h" }, "Posts by month"),
          el("ul", { class: "chart" }, months.map(([m, n]) => el("li", { "aria-label": `${MONTHS[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}: ${n} posts` },
            el("span", { class: "count", "aria-hidden": "true" }, n),
            el("span", { class: "blocks", "aria-hidden": "true" }, Array.from({ length: n }, () => el("i")))))),
          el("ul", { class: "chart-labels", "aria-hidden": "true" }, months.map(([m]) => el("li", {}, MONTHS[Number(m.slice(5)) - 1])))),
        el("section", { class: "panel", "aria-labelledby": "tags-h" },
          el("h2", { id: "tags-h" }, "Top tags"),
          el("ol", { class: "tags" }, s.top_tags.map(([t, n]) => el("li", {},
            el("span", { class: "t-name" }, `#${t}`),
            el("span", { class: "t-bar", style: `width:${(n / maxTag) * 100}%`, "aria-hidden": "true" }),
            el("span", { class: "t-n" }, n)))))));
  }

  function notFound() {
    return el("section", { class: "wrap" },
      el("h1", { class: "screen-title", tabindex: "-1" }, "404: LEVEL NOT FOUND"),
      el("p", {}, el("a", { class: "btn", href: "#/map" }, arrow("l"), "BACK TO MAP")));
  }

  /* ---------- router ---------- */
  function go(hash) { if (location.hash === hash) render(); else location.hash = hash; }

  function render() {
    const hash = location.hash.replace(/^#\/?/, "");
    const [view, arg] = hash.split("/");
    let screen, navKey = null, title = "INSERT COIN: Asuran's 2026 on DEV";
    switch (view) {
      case "": case "title": screen = titleScreen(); break;
      case "map": screen = mapScreen(); navKey = "map"; title = "World map · " + title; break;
      case "world": {
        screen = worldScreen(arg); navKey = "map";
        const w = DATA.worlds.find((x) => x.id === arg);
        if (w) title = `${w.name} · ${title}`;
        break;
      }
      case "side-quests": screen = sideQuestScreen(); navKey = "map"; title = "Side quests · " + title; break;
      case "scores": screen = scoresScreen(); navKey = "scores"; title = "High scores · " + title; break;
      case "stats": screen = statsScreen(); navKey = "stats"; title = "Stats · " + title; break;
      default: screen = notFound();
    }
    const isTitle = view === "" || view === "title";
    hud.hidden = isTitle;
    hud.querySelectorAll("[data-nav]").forEach((a) => {
      if (a.dataset.nav === navKey) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    document.title = title;
    main.replaceChildren(screen);
    window.scrollTo(0, 0);
    watchRolls(main);
    // Move focus for keyboard and screen-reader users.
    if (isTitle) document.getElementById("press-start")?.focus({ preventScroll: true });
    else if (view === "map") main.querySelector('.node[tabindex="0"]')?.focus({ preventScroll: true });
    else main.querySelector("h1")?.focus({ preventScroll: true });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && /^#\/(world|side-quests|scores|stats)/.test(location.hash)) go("#/map");
  });

  fetch("data/scores.json")
    .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
    .then((d) => {
      DATA = d;
      document.getElementById("hud-name").textContent = d.player.name.toUpperCase();
      document.getElementById("hud-hi").textContent = pad6(d.high_score);
      window.addEventListener("hashchange", render);
      render();
    })
    .catch((err) => {
      main.replaceChildren(el("section", { class: "wrap" },
        el("h1", { class: "screen-title" }, "TILT!"),
        el("p", {}, "Could not load data/scores.json. Serve this folder over HTTP (for example ", el("code", {}, "python3 -m http.server"), ")."),
        el("p", { class: "small" }, String(err))));
    });
})();
