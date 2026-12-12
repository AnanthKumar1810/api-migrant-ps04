// The graph is advisory. No action in this module changes an approval or starts a test.
export async function openCity(files, run, api, esc, tests = [], findingId) {
  let { nodes, edges, local_model } = await api("/api/explorer", {
    files,
    tests,
  });
  files = files.concat(tests);
  if (document.querySelector("#city")) return;
  if (!document.querySelector('link[href="/city.css"]')) {
    const sheet = document.createElement("link");
    sheet.rel = "stylesheet";
    sheet.href = "/city.css";
    document.head.append(sheet);
  }
  const d = document.createElement("dialog"),
    $ = (s) => d.querySelector(s);
  d.id = "city";
  d.setAttribute("aria-label", "Codebase Explorer");
  const by = new Map(nodes.map((n) => [n.path, n])),
    findings = run?.analysis.findings || [],
    events = run?.events || [];
  const opts = (items) =>
    items
      .map((x, i) => '<option value="' + i + '">' + esc(x) + "</option>")
      .join("");
  const districts = [...new Set(nodes.map((n) => n.district))];
  const colors = {
    Direct: "#f36168",
    Caller: "#f79341",
    Shared: "#f6c453",
    Test: "#60a5fa",
    Unknown: "#c9b4ec",
    Unmatched: "#93aaba",
    Candidate: "#a78bfa",
    Observed: "#4dd7c1",
  };
  const links = {
    import: "#a9bdcb",
    call: "#66c7ff",
    value: "#cd9fff",
    inherit: "#ffbd60",
    test: "#5edba1",
  };
  d.innerHTML = `<header><div><strong>Codebase Explorer</strong><span class="counts">${nodes.length} file${nodes.length === 1 ? "" : "s"} / ${districts.length} district${districts.length === 1 ? "" : "s"} / ${edges.length} references</span></div>
 <button id="compare" ${run?.candidate ? "" : "hidden"}>Preview patch</button><button id="replay" ${events.length ? "" : "hidden"}>Replay events</button><button id="close" aria-label="Return to migration">Close ×</button></header>
 <nav class="toolbar" aria-label="Map settings">
 <label>Colour by<select id="mode">${opts(["Repository", "Migration", "Dependencies", "Complexity", "Shared use", "Test observation"])}</select></label>
 <label ${findings.length ? "" : "hidden"}>API change<select id="op">${opts(["All findings", ...findings.map((f) => f.operation + " · " + (f.old_field || f.kind))])}</select></label>
 <label>Folder<select id="district">${opts(["All folders", ...districts])}</select></label>
 <label>File<select id="pick">${opts(["Select file", ...nodes.map((n) => n.path)])}</select></label>
 <button id="groups">Districts</button><button id="flat">2D graph</button>
 </nav>
 <div class="body"><div class="viewport">
 <canvas aria-label="Drag to orbit. Wheel to zoom. Use file menu for keyboard navigation."></canvas>
 <div class="camera"><button id="plus" aria-label="Zoom in">+</button><button id="minus" aria-label="Zoom out">−</button><button id="rotate">Rotate</button><button id="reset">Reset</button></div>
 <footer></footer></div>
 <div class="inspector"><div class="lookup"><input id="query" type="search" placeholder="Search files, symbols or impact" aria-label="Search snapshot"><button id="ask">Find</button></div><aside></aside></div></div>
 <div class="tip" hidden></div>
 <nav class="links" aria-label="Connection filters"><strong>Connections</strong>
 <select id="depth" aria-label="Depth">${opts(["Selected only", "1 hop", "2 hops", "3 hops", "All reachable"])}</select>
 <select id="direction" aria-label="Direction">${opts(["Both directions", "Uses", "Used by"])}</select>
 <select id="kind" aria-label="Relationship">${opts(["All relationships", ...Object.keys(links)])}</select>
 <button id="focus">Focus</button><button id="all">All links</button></nav>`;
  if (!run) for (const i of [1, 5]) $("#mode").options[i].disabled = true;
  document.body.append(d);
  d.showModal();
  const cv = $("canvas"),
    ctx = cv.getContext("2d"),
    side = $("aside"),
    tip = $(".tip");
  let selected = null,
    hover = null,
    flat = false,
    focus = false,
    all = false,
    zoom = 1,
    angle = 0.54,
    tab = 0,
    line = 0,
    timer,
    hit = [],
    fun = null;
  const val = (id) => +$("#" + id).value;
  $("#depth").value = 1;
  $("#mode").value = run ? 1 : 0;
  const changed = new Map(
    (run?.candidate?.files || []).map((f) => [f.path, f.content]),
  );
  const observed = run?.verification?.source_observation?.executed_files || [];
  const sources = new Map(files.map((f) => [f.path, f.content]));
  const cols = Math.ceil(Math.sqrt(districts.length));
  const unit =
    Math.ceil(
      Math.sqrt(
        Math.max(
          ...districts.map((a) => nodes.filter((n) => n.district === a).length),
        ),
      ),
    ) + 0.7;
  nodes.forEach((n, i) => {
    n.index = i;
    n.source = sources.get(n.path);
    n.lines = n.source.split("\n");
    n.out = edges.filter((e) => e.src === n.path);
    n.inc = edges.filter((e) => e.dst === n.path);
    n.changed = changed.has(n.path) && changed.get(n.path) !== n.source;
    n.summary =
      n.doc ||
      (n.test ? "Test module. " : "") +
        (n.symbols.length
          ? "Defines " +
            n.symbols
              .slice(0, 5)
              .map((s) => s.name)
              .join(", ") +
            ". "
          : "Module-level Python code. ") +
        (n.urls.length
          ? "Possible HTTP operations: " +
            n.urls
              .map((x) => x.label)
              .slice(0, 3)
              .join(", ")
          : "");
    const j = districts.indexOf(n.district),
      group = nodes.filter((x) => x.district === n.district),
      k = group.indexOf(n),
      width = Math.ceil(Math.sqrt(group.length));
    n.x = ((j % cols) - (cols - 1) / 2) * unit + (k % width) - (width - 1) / 2;
    n.z =
      (Math.floor(j / cols) - (Math.ceil(districts.length / cols) - 1) / 2) *
        unit +
      Math.floor(k / width) -
      (Math.ceil(group.length / width) - 1) / 2;
  });
  let grouped = false,
    preview = false,
    comparison = null,
    hot = null;
  const baseline = edges;
  $("#compare").disabled = !run?.candidate;
  $("#compare").onclick = async () => {
    try {
      if (!comparison)
        comparison = await api("/api/explorer", {
          files: run.candidate.files,
          tests,
        });
      preview = !preview;
      edges = preview ? comparison.edges : baseline;
      for (const n of nodes) {
        n.inc = edges.filter((e) => e.dst === n.path);
        n.out = edges.filter((e) => e.src === n.path);
      }
      $(".counts").textContent =
        nodes.length +
        " files / " +
        districts.length +
        " folder groups / " +
        edges.length +
        " references";
      $("#compare").textContent = preview
        ? "Restore original"
        : "Preview patch";
      $("#mode").value = preview ? 5 : 1;
      classify();
      panel();
      draw();
      if (preview)
        side.insertAdjacentHTML(
          "afterbegin",
          "<h3>Proposed links</h3>" +
            baseline.length +
            " → " +
            edges.length +
            " references. File details and findings retain their original source locations. No patch applied.",
        );
    } catch (e) {
      side.textContent = e.message;
    }
  };
  function classify() {
    for (const n of nodes) {
      n.uses = [];
      n.shared = false;
      n.gaps = (run?.analysis.coverage.unresolved || []).filter(
        (u) => u.path === n.path,
      );
      for (const f of val("op") ? [findings[val("op") - 1]] : findings)
        for (const u of f.usages || []) {
          if (u.path === n.path) n.uses.push({ ...u, f });
          if (u.provenance?.helper_path === n.path) n.shared = true;
        }
      n.state = n.uses.length
        ? "Direct"
        : n.test
          ? "Test"
          : n.shared
            ? "Shared"
            : n.warning_count || n.gaps.length
              ? "Unknown"
              : "Unmatched";
    }
    for (let i = 0; i < nodes.length; i++)
      for (const e of edges) {
        const a = by.get(e.src),
          b = by.get(e.dst);
        if (
          ["call", "value"].includes(e.kind) &&
          ["Direct", "Caller"].includes(b.state) &&
          ["Unmatched", "Unknown"].includes(a.state)
        )
          a.state = "Caller";
      }
  }
  function shade(n) {
    if (hot === n.path) return "#fef08a";
    if (preview && n.changed) return colors.Candidate;
    if (n.test && val("mode") === 0) return colors.Test;
    return [
      "hsl(" + ((districts.indexOf(n.district) * 67 + 183) % 360) + " 62% 64%)",
      colors[n.state],
      "hsl(200 80% " + Math.min(85, 42 + n.inc.length * 4) + "%)",
      "hsl(" + Math.max(0, 145 - n.complexity * 8) + " 75% 60%)",
      new Set(n.inc.map((e) => e.src)).size > 1
        ? colors.Shared
        : colors.Unmatched,
      observed.includes(n.path)
        ? colors.Observed
        : n.changed
          ? colors.Candidate
          : colors.Unmatched,
    ][val("mode")];
  }
  function walk(root) {
    const seen = new Set(root ? [root.path] : []),
      chosen = new Set();
    let queue = [...seen];
    for (
      let i = 0;
      i < (val("depth") === 4 ? nodes.length : val("depth")) && queue.length;
      i++
    ) {
      const next = [];
      for (const path of queue) {
        const n = by.get(path);
        for (const e of [
          ...(val("direction") === 1 ? [] : n.inc),
          ...(val("direction") === 2 ? [] : n.out),
        ]) {
          if (val("kind") && Object.keys(links)[val("kind") - 1] !== e.kind)
            continue;
          if (
            fun &&
            path === selected?.path &&
            (e.src === path
              ? e.line < fun.line || e.line > fun.end
              : e.label !== fun.name)
          )
            continue;
          const dst = e.src === path ? e.dst : e.src;
          chosen.add(e);
          if (!seen.has(dst)) {
            next.push(dst);
            seen.add(dst);
          }
        }
      }
      queue = next;
    }
    return { seen, chosen };
  }
  function draw() {
    const w = cv.clientWidth,
      h = cv.clientHeight,
      r = window.devicePixelRatio || 1;
    cv.width = w * r;
    cv.height = h * r;
    ctx.scale(r, r);
    hit = [];
    const root = selected || hover,
      { seen, chosen } = walk(root);
    const visible = nodes.filter(
      (n) =>
        (!val("district") || districts[val("district") - 1] === n.district) &&
        (!focus || !selected || seen.has(n.path)),
    );
    if (grouped) {
      const groups = districts
        .map((name) => ({
          name,
          items: visible.filter((n) => n.district === name),
        }))
        .filter((g) => g.items.length);
      const columns = Math.ceil(Math.sqrt((groups.length * w) / h)) || 1,
        rows = Math.ceil(groups.length / columns) || 1;
      ctx.textAlign = "center";
      groups.forEach(({ name, items }, i) => {
        const width = w / columns,
          height = h / rows,
          x = (i % columns) * width,
          y = Math.floor(i / columns) * height;
        const shape = new Path2D();
        shape.rect(x + 4, y + 4, width - 8, height - 8);
        ctx.fillStyle = "#183c51";
        ctx.fill(shape);
        ctx.fillStyle = "white";
        ctx.font = "bold 14px system-ui";
        ctx.fillText(name, x + width / 2, y + height * 0.32, width - 16);
        ctx.font = "12px system-ui";
        const outgoing = items
          .flatMap((n) => n.out)
          .filter((e) => by.get(e.dst).district !== name);
        ctx.fillText(
          items.length + " files · " + outgoing.length + " external links",
          x + width / 2,
          y + height * 0.54,
          width - 16,
        );
        items.forEach((n, k) => {
          ctx.fillStyle = shade(n);
          ctx.fillRect(
            x + 10 + (k * (width - 20)) / items.length,
            y + height * 0.7,
            (width - 20) / items.length - 1,
            8,
          );
        });
        hit.push({ district: name, shape });
      });
      $("footer").textContent =
        "Each strip represents files in the folder. Select a district to zoom in.";
      return;
    }
    const a = flat ? 0 : angle,
      c = Math.cos(a),
      s = Math.sin(a);
    const positions = visible.map((n) => ({
      n,
      x: c * n.x - s * n.z,
      z: s * n.x + c * n.z,
    }));
    const xs = positions.map((p) => p.x),
      zs = positions.map((p) => p.z);
    const mid = (v) => (Math.min(...v) + Math.max(...v)) / 2;
    const span = (v) => Math.max(...v) - Math.min(...v);
    const tilt = flat ? 1 : 0.57;
    const scale =
      zoom * Math.min(152, w / (span(xs) + 2), h / (span(zs) * tilt + 2.4));
    positions.sort((a, b) => a.z - b.z);
    ctx.textAlign = "center";
    ctx.font = "12px system-ui";
    const point = (n, x, z, y) => [
      n.cx + scale * (x * c - z * s),
      n.cy + scale * ((s * x + c * z) * tilt - y),
    ];
    function poly(points, col) {
      const p = new Path2D();
      p.moveTo(...points[0]);
      points.slice(1).forEach((t) => p.lineTo(...t));
      p.closePath();
      ctx.fillStyle = col;
      ctx.fill(p);
      return p;
    }
    for (const { n, x, z } of positions) {
      n.cx =
        panX +
        w / 2 +
        (x -
          (zoom > 1 && selected ? c * selected.x - s * selected.z : mid(xs))) *
          scale;
      n.cy =
        panY +
        h * (flat ? 0.5 : 0.62) +
        (z -
          (zoom > 1 && selected ? s * selected.x + c * selected.z : mid(zs))) *
          scale *
          tilt;
      n.height = flat
        ? 0.08
        : Math.min(1.15, 0.24 + Math.log2(1 + n.lines.length) * 0.078);
      const square = (b, y) =>
        [
          [-b, -b],
          [b, -b],
          [b, b],
          [-b, b],
        ].map(([x, z]) => point(n, x, z, y));
      n.square = square;
      poly(square(0.49, 0), "#24475c");
    }
    for (const { n } of positions) {
      ctx.globalAlpha = root && !seen.has(n.path) ? 0.28 : 1;
      const size = Math.min(0.38, 0.23 + n.symbols.length * 0.015),
        top = n.square(size, n.height),
        base = n.square(size, 0);
      const shape = new Path2D(),
        col = shade(n);
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4;
        if (top[i][1] + top[j][1] < 2 * (n.cy - scale * n.height) - 0.001)
          continue;
        const face = [base[i], base[j], top[j], top[i]];
        shape.addPath(poly(face, col));
        poly(face, i % 2 ? "#06132866" : "#06132830");
        if (!flat)
          for (let k = 1; k <= Math.min(8, n.symbols.length); k++) {
            const dy =
              (k * scale * n.height) / (1 + Math.min(8, n.symbols.length));
            ctx.strokeStyle = "#102a4144";
            ctx.beginPath();
            ctx.moveTo(top[i][0], top[i][1] + dy);
            ctx.lineTo(top[j][0], top[j][1] + dy);
            ctx.stroke();
          }
      }
      shape.addPath(poly(top, col));
      if (root === n || selected === n) {
        ctx.strokeStyle = "white";
        ctx.lineWidth = 2;
        ctx.stroke(shape);
      }
      hit.push({ n, shape });
      ctx.fillStyle = "#fff";
      if (scale > 78 || root === n)
        ctx.fillText(
          n.path.split("/").pop(),
          n.cx,
          n.cy + scale * 0.33 + 10,
          scale * 1.3,
        );
      ctx.globalAlpha = 1;
    }
    if (root && visible.includes(root) && root.uses.length) {
      const names = [...new Set(root.uses.map((u) => u.f.operation))];
      const x = Math.max(100, Math.min(w - 100, root.cx + 80)),
        offset = w < 560 ? 44 : 0;
      ctx.strokeStyle = "#fda4af";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(root.cx, root.cy - scale * root.height);
      ctx.lineTo(x, 32 + offset);
      ctx.stroke();
      ctx.fillStyle = "#51273d";
      ctx.fillRect(x - 100, 6 + offset, 200, 26);
      ctx.fillStyle = "#ffe4e6";
      ctx.fillText(names.join(" · "), x, 23 + offset, 192);
    }
    const bundles = new Map();
    for (const e of all ? edges : chosen) {
      if (val("kind") && Object.keys(links)[val("kind") - 1] !== e.kind)
        continue;
      const a = by.get(e.src),
        b = by.get(e.dst);
      if (!visible.includes(a) || !visible.includes(b)) continue;
      const key = a.index + "-" + b.index;
      if (!bundles.has(key)) bundles.set(key, []);
      bundles.get(key).push(e);
    }
    for (const list of bundles.values()) {
      const e = list.find((e) => e.kind !== "import") || list[0],
        a = by.get(e.src),
        b = by.get(e.dst);
      const x = a.cx,
        y = a.cy - a.height * scale,
        X = b.cx,
        Y = b.cy - b.height * scale;
      const mx = (x + X) / 2 + (Y - y) * 0.22,
        my = (y + Y) / 2 - (X - x) * 0.22 - 15;
      const path = new Path2D();
      path.moveTo(x, y);
      path.quadraticCurveTo(mx, my, X, Y);
      ctx.strokeStyle = links[e.kind];
      ctx.lineWidth = 2;
      ctx.stroke(path);
      const theta = Math.atan2(Y - my, X - mx);
      poly(
        [
          [X, Y],
          ...[theta - 0.4, theta + 0.4].map((t) => [
            X - 12 * Math.cos(t),
            Y - 12 * Math.sin(t),
          ]),
        ],
        links[e.kind],
      );
      if (bundles.size <= 4 || root === a || root === b) {
        const label = list.length > 1 ? list.length + " refs" : e.kind;
        const lx = (x + 2 * mx + X) / 4,
          ly = (y + 2 * my + Y) / 4 - 8;
        const width = ctx.measureText(label).width + 10;
        ctx.fillStyle = "#0a1f34";
        ctx.fillRect(lx - width / 2, ly - 12, width, 17);
        ctx.fillStyle = "#fff";
        ctx.fillText(label, lx, ly);
      }
      hit.push({ list, path });
    }
    for (const name of districts) {
      const group = visible.filter((n) => n.district === name);
      if (!group.length) continue;
      const n = group.reduce((a, b) => (a.cy < b.cy ? a : b));
      ctx.fillStyle = "#bedce9";
      ctx.fillText(
        name,
        n.cx,
        n.cy - (n.height + 0.3) * scale - 10,
        scale * 1.5,
      );
    }
    if (val("mode") === 1) {
      $("footer").innerHTML = Object.entries(colors)
        .slice(0, 6)
        .map(
          ([name, color]) =>
            '<span><i style="background:' +
            color +
            '"></i>' +
            (name === "Caller" ? "Possible caller" : name) +
            "</span>",
        )
        .join("");
    } else
      $("footer").textContent =
        [
          "Colour by folder · Height = lines · Width = symbols",
          "Red direct usage · Orange possible caller · Gold helper · Lilac unknown · Blue test · Grey unmatched",
          "Lighter blue = more incoming references",
          "Green to red = more branch expressions",
          "Gold = multiple importing files",
          "Mint = file observed only · Purple = proposed change · No proof of behavior",
        ][val("mode")] + " · Static analysis";
  }
  const jump = (n, l, label) =>
    `<button data-n="${n.index}" data-l="${l}">${esc(label)}</button>`;
  function panel() {
    const n = selected;
    side.classList.toggle("directory", !n);
    if (!n) {
      side.innerHTML =
        "<h3>Files in this snapshot</h3><small>Select a building or file. Arrows point to dependencies. Static links are estimates.</small>" +
        nodes
          .map((x) =>
            jump(
              x,
              0,
              x.path + " · " + (run ? x.state : x.lines.length + " lines"),
            ),
          )
          .join("") +
        (findings.length ? "<h3>Findings</h3>" : "") +
        findings
          .map(
            (f, i) =>
              '<button data-f="' +
              (i + 1) +
              '">' +
              esc(f.operation + " · " + f.kind) +
              "</button>",
          )
          .join("") +
        "<small>" +
        esc(
          (run?.analysis.coverage.unresolved || [])
            .map((u) => u.reason)
            .join(" · "),
        ) +
        "</small>";
      return;
    }
    const heading =
      "<h3>" +
      esc(n.path) +
      "</h3><small>" +
      esc(
        (run ? n.state + " · " : "") +
          n.lines.length +
          " lines · " +
          n.symbols.length +
          " symbols · " +
          n.urls.length +
          " possible HTTP calls",
      ) +
      "</small>" +
      ["Overview", "Connections", "Impact", "Source"]
        .map(
          (t, i) =>
            '<button class="' +
            (i === tab ? "on" : "") +
            '" data-tab="' +
            i +
            '">' +
            t +
            "</button>",
        )
        .join("");
    const refs = (es, incoming) =>
      es
        .map(
          (e) =>
            jump(
              by.get(e.src),
              e.line,
              (incoming ? e.src : e.dst) +
                " · " +
                e.kind +
                " " +
                e.label +
                " L" +
                e.line,
            ) +
            (incoming
              ? ""
              : jump(
                  by.get(e.dst),
                  by.get(e.dst).symbols.find((s) => s.name === e.label)?.line ||
                    0,
                  "Open target",
                )),
        )
        .join("") || "None resolved";
    let body = "";
    if (tab === 0)
      body =
        "<p>" +
        esc(n.summary) +
        "</p><small>From source declarations and docstrings. No model called.</small><h3>Symbols</h3>" +
        n.symbols
          .map(
            (s, i) =>
              jump(n, s.line, s.kind + " " + s.name + " · L" + s.line) +
              '<button data-fun="' +
              i +
              '">Trace</button><small>' +
              esc(s.doc) +
              "</small>",
          )
          .join("") +
        "<h3>Possible requests</h3>" +
        n.urls.map((u) => jump(n, u.line, u.label)).join("") +
        "<h3>External or uncertain (" +
        n.warning_count +
        ")</h3>" +
        esc(n.warnings.join(" · "));
    if (tab === 1)
      body =
        "<h3>Uses · " +
        n.out.length +
        "</h3>" +
        refs(
          n.out.filter(
            (e) => !fun || (e.line >= fun.line && e.line <= fun.end),
          ),
          false,
        ) +
        "<h3>Used by · " +
        n.inc.length +
        "</h3>" +
        refs(
          n.inc.filter((e) => !fun || e.label === fun.name),
          true,
        ) +
        "<small>Value = imported call used in a return or argument. Test links are static references only.</small>";
    if (tab === 2)
      body =
        (run
          ? n.uses
              .map(
                (u) =>
                  jump(
                    n,
                    u.call_line || u.line,
                    u.f.operation + " · L" + (u.call_line || u.line),
                  ) +
                  "<p>" +
                  esc(
                    [u.f.old_field, u.f.new_field].filter(Boolean).join(" → "),
                  ) +
                  "</p>" +
                  esc(u.f.reason),
              )
              .join("") ||
            "No matching direct usage. Check connections and unresolved calls."
          : "Analyze contracts for migration impact.") +
        "<p>" +
        esc(
          (run?.analysis.coverage.unresolved || [])
            .filter((u) => u.path === n.path)
            .map((u) => u.reason)
            .join(" · "),
        ) +
        "</p><p>Run checks: " +
        esc(run?.verification?.status || "pending") +
        "</p>" +
        (n.changed
          ? "<h3>Candidate diff · entire run</h3><pre>" +
            esc(run.candidate.diff) +
            "</pre>"
          : "") +
        '<button data-sim="1">Compare caller exposure</button><div id="sim"></div>';
    if (tab === 2) {
      const lines =
        run?.verification?.matrix?.[1]?.executed_lines?.[n.path] || [];
      const edits = (run?.candidate?.edits || []).filter(
        (e) => e.path === n.path,
      );
      body += edits
        .map((e) =>
          jump(
            n,
            e.call_line || e.line,
            "L" +
              (e.call_line || e.line) +
              (lines.includes(e.call_line || e.line)
                ? " · observed in candidate tests"
                : " · no call-line evidence"),
          ),
        )
        .join("");
      if (n.state === "Caller")
        body +=
          "<h3>Possible path toward change</h3>" +
          refs(
            n.out.filter((e) =>
              ["Direct", "Caller"].includes(by.get(e.dst).state),
            ),
            false,
          );
    }
    if (tab === 3)
      body =
        "<pre>" +
        n.lines
          .map((v, i) =>
            i + 1 === line
              ? "<mark>" + esc(i + 1 + " " + v) + "</mark>"
              : esc(i + 1 + " " + v),
          )
          .join("\n") +
        "</pre>" +
        (n.changed
          ? "<h3>Proposed source</h3><pre>" +
            esc(changed.get(n.path)) +
            "</pre>"
          : "");
    if (tab === 0) {
      const counts =
        new Set(n.inc.map((e) => e.src)).size +
        " dependent files · " +
        new Set(n.out.map((e) => e.dst)).size +
        " dependencies";
      body = "<small>" + counts + "</small>" + body;
      if (local_model)
        body +=
          '<button data-summary="1">Send this file to Ollama · ' +
          esc(local_model) +
          "</button><small>Optional. Shares the original file with the configured local service. Review its data policy first.</small>";
    }
    side.innerHTML = heading + body;
    side.scrollTop = 0;
    side.querySelector("mark")?.scrollIntoView({ block: "nearest" });
  }
  function choose(n, l = 0, t = 0) {
    stop();
    if (n && grouped) $("#groups").click();
    selected = n;
    hover = fun = null;
    line = l;
    tab = l ? 3 : t;
    $("#pick").value = n ? n.index + 1 : 0;
    if (!n) zoom = 1;
    panX = panY = 0;
    if (n && val("district") && districts[val("district") - 1] !== n.district)
      $("#district").value = 0;
    panel();
    draw();
  }
  side.onclick = async (e) => {
    const a = e.target.dataset;
    if (a.summary) {
      const button = e.target;
      button.disabled = true;
      button.textContent = "Summarizing…";
      try {
        const answer = await api("/api/explorer/summary", {
          file: { path: selected.path, content: selected.source },
          consent: true,
        });
        button.outerHTML =
          "<p>Model interpretation · check against source</p><p>" +
          esc(answer.text) +
          "</p>";
      } catch (err) {
        button.textContent = err.message;
        button.disabled = false;
      }
    }
    if (a.n != null) choose(nodes[+a.n], +a.l);
    if (a.tab != null) {
      stop();
      tab = +a.tab;
      fun = null;
      panel();
      draw();
    }
    if (a.f) {
      $("#op").value = a.f;
      $("#op").onchange();
    }
    if (a.fun != null) {
      stop();
      fun = selected.symbols[+a.fun];
      tab = 1;
      $("#direction").value = 1;
      $("#depth").value = 4;
      $("#kind").value = 0;
      const path = [...walk(selected).seen];
      panel();
      let i = 0;
      const tick = () => {
        hot = path[i++];
        draw();
        if (i === path.length) clearInterval(timer);
      };
      timer = setInterval(tick, 850);
      tick();
      side.insertAdjacentHTML(
        "afterbegin",
        "<h3>Static reachability · " +
          esc(fun.name) +
          "</h3><small>First hop uses function lines. Later hops follow file references in breadth-first order, not runtime order.</small>" +
          path.map((p) => jump(by.get(p), 0, p)).join(""),
      );
    }
    if (a.sim) {
      const target =
        by.get(
          selected.uses.find((u) => u.provenance?.helper_path)?.provenance
            .helper_path,
        ) || selected;
      const callers = new Set(
        target.inc.filter((e) => e.kind !== "import").map((e) => e.src),
      );
      const changes = nodes.filter((x) => x.changed);
      $("#sim").innerHTML =
        "<h3>Callers of " +
        esc(target.path) +
        "</h3>" +
        ([...callers].map((p) => jump(by.get(p), 0, p)).join("") ||
          "No direct callers resolved.") +
        "<h3>Proposed files</h3>" +
        (changes.map((x) => jump(x, 0, x.path)).join("") ||
          "Prepare a patch to compare the affected files.") +
        "<small>Editing a shared definition can affect all its callers. This estimate uses static references only.</small>";
    }
  };
  function stop() {
    clearInterval(timer);
    hot = null;
  }
  function close() {
    stop();
    observer.disconnect();
    d.remove();
  }
  d.onclose = close;
  $("#close").onclick = () => d.close();
  $("#pick").onchange = () => choose(nodes[val("pick") - 1]);
  $("#district").onchange = () => choose(null);
  $("#op").onchange = () => {
    classify();
    $("#mode").value = 1;
    choose(
      nodes.find((n) => n.uses.length),
      0,
      2,
    );
  };
  for (const id of ["depth", "direction", "kind", "mode"])
    $("#" + id).onchange = draw;
  $("#groups").onclick = () => {
    grouped = !grouped;
    $("#groups").classList.toggle("on", grouped);
    draw();
  };
  $("#flat").onclick = () => {
    flat = !flat;
    $("#flat").textContent = flat ? "3D city" : "2D graph";
    draw();
  };
  $("#focus").onclick = () => {
    focus = !focus;
    $("#focus").classList.toggle("on", focus);
    draw();
  };
  $("#all").onclick = () => {
    all = !all;
    $("#all").classList.toggle("on", all);
    draw();
  };
  $("#reset").onclick = () => {
    stop();
    if (preview) $("#compare").click();
    if (grouped) $("#groups").click();
    all = focus = flat = false;
    angle = 0.54;
    zoom = 1;
    d.querySelectorAll("select").forEach((s) => (s.selectedIndex = 0));
    $("#depth").value = 1;
    $("#mode").value = run ? 1 : 0;
    $("#query").value = "";
    $("#flat").textContent = "2D graph";
    $("#focus").classList.remove("on");
    $("#all").classList.remove("on");
    classify();
    choose(null);
  };
  const scale = (k) => {
    zoom = Math.min(4, Math.max(0.35, zoom * k));
    draw();
  };
  $("#plus").onclick = () => scale(1.2);
  $("#minus").onclick = () => scale(0.8);
  $("#rotate").onclick = () => {
    angle += 0.3;
    draw();
  };
  cv.onwheel = (e) => {
    e.preventDefault();
    scale(e.deltaY > 0 ? 0.9 : 1.1);
  };
  function target(e) {
    ctx.save();
    ctx.resetTransform();
    ctx.lineWidth = 10;
    const item = hit
      .slice()
      .reverse()
      .find((t) =>
        t.path
          ? ctx.isPointInStroke(t.path, e.offsetX, e.offsetY)
          : ctx.isPointInPath(t.shape, e.offsetX, e.offsetY),
      );
    ctx.restore();
    return item;
  }
  let drag,
    panX = 0,
    panY = 0;
  cv.onpointerdown = (e) => {
    drag = [e.clientX, angle, e.clientY, panX, panY, e.shiftKey || flat];
    cv.setPointerCapture(e.pointerId);
  };
  cv.onpointermove = (e) => {
    if (drag) {
      if (drag[5]) {
        panX = drag[3] + e.clientX - drag[0];
        panY = drag[4] + e.clientY - drag[2];
      } else angle = drag[1] + (e.clientX - drag[0]) * 0.01;
      draw();
      return;
    }
    const n = target(e)?.n;
    tip.hidden = !n;
    if (n) {
      tip.textContent = n.path + " · " + n.summary.slice(0, 140);
      tip.style.left =
        Math.max(
          4,
          Math.min(
            e.clientX - d.getBoundingClientRect().left + 10,
            d.clientWidth - 275,
          ),
        ) + "px";
      tip.style.top = Math.max(0, e.clientY - 110) + "px";
    }
    if (n !== hover) {
      hover = n;
      draw();
    }
  };
  cv.onpointerleave = () => {
    hover = null;
    tip.hidden = true;
    draw();
  };
  cv.onpointercancel = () => {
    drag = null;
  };
  cv.onpointerup = (e) => {
    tip.hidden = true;
    if (!drag) return;
    const click = Math.hypot(e.clientX - drag[0], e.clientY - drag[2]) < 5;
    drag = null;
    if (click) {
      const item = target(e);
      if (item?.district) {
        $("#groups").click();
        $("#district").value = districts.indexOf(item.district) + 1;
        choose(null);
        return;
      }
      if (item?.list) {
        choose(by.get(item.list[0].src), 0, 1);
        side.insertAdjacentHTML(
          "afterbegin",
          "<h3>Selected relationship</h3>" +
            item.list
              .map((a) =>
                jump(
                  by.get(a.src),
                  a.line,
                  a.src +
                    " → " +
                    a.dst +
                    " · " +
                    a.kind +
                    " " +
                    a.label +
                    " L" +
                    a.line,
                ),
              )
              .join(""),
        );
      } else choose(item?.n);
    }
  };
  cv.ondblclick = () => scale(1.6);
  $("#ask").onclick = () => {
    stop();
    if (!$("#query").value.trim()) {
      panel();
      return;
    }
    const q = $("#query").value.trim().toLowerCase(),
      terms = q
        .split(/[^a-z0-9_]+/)
        .filter(
          (t) =>
            t.length > 2 &&
            ![
              "the",
              "what",
              "where",
              "which",
              "does",
              "this",
              "from",
              "file",
              "call",
              "calls",
              "use",
              "uses",
              "who",
              "are",
              "depend",
              "on",
            ].includes(t),
        );
    const matches = nodes.filter((n) =>
      terms.some(
        (t) =>
          n.path.toLowerCase().includes(t) ||
          n.source.toLowerCase().includes(t),
      ),
    );
    matches.sort(
      (a, b) =>
        Number(b.path.toLowerCase().endsWith(q)) -
        Number(a.path.toLowerCase().endsWith(q)),
    );
    if (
      !nodes.some((n) => n.path.toLowerCase().endsWith(q)) &&
      (/unresolved|unknown|uncertain/.test(q) ||
        /affected|impact|test|shared|verified/.test(q))
    ) {
      const results = nodes.filter((n) =>
        /unresolved|unknown|uncertain/.test(q)
          ? n.warning_count || n.gaps.length
          : /unverified/.test(q)
            ? n.changed && !observed.includes(n.path)
            : /verified/.test(q)
              ? false
              : /test/.test(q)
                ? n.test
                : /shared/.test(q)
                  ? new Set(n.inc.map((e) => e.src)).size > 1
                  : n.uses.length || n.state === "Caller",
      );
      side.innerHTML =
        "<h3>Snapshot evidence</h3>" +
        results
          .map((n) =>
            jump(n, n.uses[0]?.call_line || 0, n.path + " · " + n.state),
          )
          .join("") +
        "<small>Keyword search. Execution does not establish verified behavior. See run checks for details.</small>";
      return;
    }
    const dep = /depend|call|uses|used by/.test(q);
    const n =
      nodes.find((n) => q.includes(n.path.toLowerCase())) ||
      matches[0] ||
      selected;
    if (dep && n) {
      choose(n, 0, 1);
      return;
    }
    side.innerHTML =
      "<h3>Source matches</h3>" +
      (matches
        .map((n) =>
          jump(
            n,
            n.lines.findIndex((v) =>
              terms.some((t) => v.toLowerCase().includes(t)),
            ) + 1,
            n.path,
          ),
        )
        .join("") || "No matching text.");
  };
  $("#query").onkeydown = (e) => {
    if (e.key === "Enter") $("#ask").click();
  };
  $("#replay").disabled = !events.length;
  $("#replay").onclick = () => {
    stop();
    let i = 0;
    const tick = () => {
      const e = events[i++];
      $("#mode").value = /verif/.test(e.action) ? 5 : 1;
      hot = nodes.find((n) =>
        e.candidate_hash && e.candidate_hash === run.candidate?.candidate_hash
          ? n.changed
          : n.uses.length,
      )?.path;
      draw();
      side.innerHTML =
        "<h3>Recorded activity · " +
        i +
        "/" +
        events.length +
        "</h3>" +
        esc(e.action) +
        "<p>" +
        esc(e.at) +
        "</p><pre>" +
        esc(JSON.stringify(e.details, null, 2)) +
        "</pre><small>Current snapshot stays visible. Historical source positions are not reconstructed.</small>";
      if (i === events.length) stop();
    };
    timer = setInterval(tick, 1800);
    tick();
  };
  const observer = new ResizeObserver(draw);
  observer.observe(cv);
  classify();
  const initial = findings.findIndex((f) => f.id === findingId);
  if (initial >= 0) {
    $("#op").value = initial + 1;
    $("#op").onchange();
  } else choose(null);
}
