/* Professeur IA — Tableau pédagogique SVG interactif
 * Moteur local sans dépendance : dessin, schémas, graphiques, narration et historique.
 */
(function initInteractiveBoard() {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const panel = document.getElementById("interactiveBoard");
  const svg = document.getElementById("boardSvg");
  if (!panel || !svg) return;

  const byId = id => document.getElementById(id);
  const ui = {
    layer: byId("boardSceneLayer"),
    title: byId("boardTitle"),
    status: byId("boardStatus"),
    caption: byId("boardNarrationCaption"),
    step: byId("boardStepIndicator"),
    audioMount: byId("boardAudioMount"),
    audioStatus: byId("boardAudioStatus"),
    command: byId("boardCommand"),
    commandForm: byId("boardCommandForm"),
    history: byId("boardHistory"),
    historyEmpty: byId("boardHistoryEmpty"),
    selection: byId("boardSelection"),
    explain: byId("boardExplainSelection"),
    deleteSelection: byId("boardDeleteSelection"),
    undo: byId("boardUndo"),
    redo: byId("boardRedo"),
    play: byId("boardPlayBtn"),
    pause: byId("boardPauseBtn"),
    stop: byId("boardStopBtn"),
    text: byId("boardTextValue"),
    color: byId("boardColor"),
    width: byId("boardStrokeWidth"),
    progress: byId("boardSpeechProgress"),
  };

  const clone = value => typeof structuredClone === "function"
    ? structuredClone(value)
    : JSON.parse(JSON.stringify(value));
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const cleanText = (value, max = 160) => String(value || "").replace(/\s+/g, " ").trim().slice(0, max);
  const uid = prefix => (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2)) .replaceAll("-", "").slice(0, 12) + "-" + prefix;
  const isEn = () => language() === "en";
  const language = () => adapter.context?.().language || byId("language")?.value || "fr";
  const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const fold = value => String(value || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();

  let adapter = {
    play: null,
    player: null,
    showPanel: null,
    notice: null,
    stopSpeaking: null,
    context: null,
  };
  let scene = emptyScene();
  let historyEntries = [];
  let storageKey = "";
  let undoStack = [];
  let redoStack = [];
  let selectedId = "";
  let activeTool = "pen";
  let drawing = null;
  let localizer = [];
  let coursePlayback = null;
  let chapterOutlineRequest = null;
  let narration = {
    active: false, state: "idle", step: -1, timing: null, raf: 0, token: 0,
    segmentOffset: 0, segmentLength: 0, segmentClipLength: 0,
  };
  // A lesson whose voice is driven outside the board (progressive player) registers here,
  // so the classroom shows it as narrating and its Pause/Resume button controls that voice.
  let externalNarration = null;

  function emptyScene(title = "") {
    return {
      version: 1,
      id: uid("scene"),
      title: cleanText(title || (isEn() ? "Learning board" : "Tableau pédagogique"), 180),
      kind: "blank",
      elements: [],
      steps: [],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
  }

  const boardPictograms = Object.freeze({
    cloud: "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z",
    building: "M3 22h18M5 22V4h10v18M15 9h4v13M8 8h1m2 0h1m-4 4h1m2 0h1m-4 4h1m2 0h1M9 22v-3h2v3",
    smartphone: "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM10 18h4",
    shield: "M12 2c3 2 5 3 8 3v7c0 5-4 8-8 10-4-2-8-5-8-10V5c3 0 5-1 8-3Zm-4 10 3 3 5-6",
    database: "M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0Zm0 0v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0",
    droplet: "M12 2c2 5 7 9 7 13a7 7 0 1 1-14 0c0-4 5-8 7-13Zm-4 13a4 4 0 0 0 4 4",
    leaf: "M4 19C1 9 9 4 21 3c0 12-5 20-15 17M3 22 15 10",
    person: "M12 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8ZM4 22v-3a8 6 0 0 1 16 0v3Z",
    network: "M9 2h6v6H9ZM2 16h6v6H2Zm14 0h6v6h-6ZM12 8v5m-7 3v-3h14v3",
    server: "M2 3h20v7H2Zm0 11h20v7H2Zm4-7h1m-1 11h1",
    terminal: "M3 4h18v16H3Zm4 4 4 4-4 4m7 0h4",
    globe: "M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20ZM2 12h20M12 2c-6 6-6 14 0 20 6-6 6-14 0-20Z",
    sun: "M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19",
    table: "M3 4h18v16H3ZM3 9h18M3 14.5h18M9 4v16M15 4v16",
    chip: "M7 7h10v10H7ZM10 2v5m4-5v5m-4 10v5m4-5v5M2 10h5m-5 4h5m10-4h5m-5 4h5",
    key: "M8 11a4.5 4.5 0 1 0 0 9 4.5 4.5 0 1 0 0-9ZM11.2 12.3 21 3m-4 4 3 3m-6 0 2 2",
    document: "M6 2h8l5 5v15H6ZM14 2v5h5M9 12h7m-7 4h7",
    settings: "M4 6h10m4 0h2M4 12h2m4 0h10M4 18h8m4 0h4M16 4v4M8 10v4M14 16v4",
    clock: "M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20ZM12 6v6l4 3",
    chart: "M4 3v18h17M8 17v-5m4 5V8m4 9v-3m4 3V6",
    idea: "M9 18h6m-5 3h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3Z",
  });

  function lessonPictogram(text, hint) {
    const mappings = {compute: "server", storage: "database", security: "shield", workflow: "network"};
    const subject = fold(text);
    if (/\b(intune|azure)\b/.test(subject)) return "cloud";
    if (/\b(autopilot|windows|ordinateurs?|laptops?)\b/.test(subject)) return "terminal";
    if (/\b(conformite|compliance|conditional|conditionnel)\b/.test(subject)) return "shield";
    if (/\b(entra id|identity|identite)\b/.test(subject)) return "person";
    const preferred = mappings[hint] || hint;
    if (Object.hasOwn(boardPictograms, preferred)) return preferred;
    const terms = fold(text);
    if (/\b(cloud|nuages?|infonuagique)\b/.test(terms)) return "cloud";
    if (/\b(entreprises?|organisations?|organizations?|companies|company|offices?|immeubles?|buildings?)\b/.test(terms)) return "building";
    if (/\b(gpm|mdm|telephones?|smartphones?|appareils mobiles|mobile devices)\b/.test(terms)) return "smartphone";
    if (/\b(gam|mam|protection|securite|security)\b/.test(terms)) return "shield";
    if (/\b(?:entra id|groupes?|groups?)\b/.test(terms)) return "network";
    if (/\b(?:centre d[’']administration|admin center|console|portail)\b/.test(terms)) return "terminal";
    if (/\b(?:points? de terminaison|terminaux|endpoints?|devices?)\b/.test(terms)) return "smartphone";
    if (/\b(database|base(?:s)? de donnees|stockage|storage)\b/.test(terms)) return "database";
    if (/\b(eau|gouttes?|condensation|precipitations|water|rain)\b/.test(terms)) return "droplet";
    if (/\b(plantes?|feuilles?|photosynthese|plants?|leaves|photosynthesis)\b/.test(terms)) return "leaf";
    return "";
  }

  function makeElement(type, values = {}, step = 0) {
    return {
      id: uid(type),
      type,
      step,
      x: Number(values.x) || 0,
      y: Number(values.y) || 0,
      x2: Number(values.x2) || 0,
      y2: Number(values.y2) || 0,
      w: Number(values.w) || 0,
      h: Number(values.h) || 0,
      d: String(values.d || ""),
      points: Array.isArray(values.points) ? values.points : [],
      label: cleanText(values.label, type === "slide-text" ? 900 : 360),
      design: cleanText(values.design, 30), index: Math.max(0,Number(values.index)||0),
      detail: cleanText(values.detail, 200),
      body: cleanText(values.body, 400), note: cleanText(values.note, 300),
      size: clamp(Number(values.size) || 0, 0, 60), ratio: clamp(Number(values.ratio)||0,0,1),
      pictogram: Object.hasOwn(boardPictograms, values.pictogram) ? values.pictogram : "",
      value: Number.isFinite(Number(values.value)) ? Number(values.value) : null,
      color: /^#[0-9a-f]{6}$/i.test(values.color || "") ? values.color : "#6698ff",
      width: clamp(Number(values.width) || 4, 1, 24),
    };
  }

  function normalizeScene(raw) {
    if (!raw || raw.version !== 1 || !Array.isArray(raw.elements) || !Array.isArray(raw.steps)) return null;
    const allowed = new Set(["node", "cycle-node", "arrow", "freehand", "rectangle", "ellipse", "text", "axis", "bar", "line-path", "line-point", "slide-card", "slide-text", "concept-drawing"]);
    const elements = raw.elements.slice(0, 400).filter(item => item && allowed.has(item.type)).map(item => ({
      ...makeElement(item.type, item, clamp(Number(item.step) || 0, 0, 400)),
      id: cleanText(item.id, 40) || uid(item.type),
      points: Array.isArray(item.points) ? item.points.slice(0, 24).map(point => [Number(point[0]) || 0, Number(point[1]) || 0]) : [],
    }));
    const ids = new Set(elements.map(item => item.id));
    const steps = raw.steps.slice(0, 400).map((item, index) => ({
      id: cleanText(item?.id, 40) || "step-" + index,
      text: cleanText(item?.text, raw.guided || raw.kind === "lesson" ? 4200 : 600),
      elementIds: Array.isArray(item?.elementIds) ? item.elementIds.filter(id => ids.has(id)) : [],
    })).filter(item => item.text);
    return {
      ...emptyScene(cleanText(raw.title, 180)),
      id: cleanText(raw.id, 40) || uid("scene"),
      kind: cleanText(raw.kind, 30) || "blank",
      guided: Boolean(raw.guided),
      elements,
      steps,
      createdAt: String(raw.createdAt || new Date().toISOString()),
      updatedAt: String(raw.updatedAt || new Date().toISOString()),
    };
  }

  function contextKey() {
    const context = adapter.context?.() || {};
    return "professeur:interactive-board:" + (context.profile || "principal") + ":" + (context.docId || "global");
  }

  function ensureContext(force = false) {
    const nextKey = contextKey();
    if (!force && nextKey === storageKey) return;
    chapterOutlineRequest?.abort();
    byId("boardChapterOutline").hidden = true;
    stopNarrationForEdit();
    storageKey = nextKey;
    undoStack = [];
    redoStack = [];
    selectedId = "";
    try {
      const parsed = JSON.parse(localStorage.getItem(storageKey + ":history") || "[]");
      historyEntries = Array.isArray(parsed) ? parsed.slice(0, 24).filter(item => normalizeScene(item.scene)) : [];
    } catch {
      historyEntries = [];
    }
    scene = historyEntries.length ? normalizeScene(historyEntries[0].scene) : emptyScene();
    renderComplete();
    renderHistory();
  }

  function persistHistory() {
    try {
      localStorage.setItem(storageKey + ":history", JSON.stringify(historyEntries.slice(0, 24)));
      return true;
    } catch {
      setStatus(isEn() ? "History storage is full. Delete an older diagram." : "Historique saturé. Supprimez un schéma plus ancien.");
      return false;
    }
  }

  function saveHistory() {
    ensureContext();
    scene.updatedAt = new Date().toISOString();
    historyEntries = historyEntries.filter(item => item.scene.id !== scene.id);
    historyEntries.unshift({id: uid("history"), savedAt: scene.updatedAt, scene: clone(scene)});
    historyEntries = historyEntries.slice(0, 24);
    persistHistory();
    renderHistory();
  }

  function pushUndo() {
    undoStack.push(clone(scene));
    undoStack = undoStack.slice(-40);
    redoStack = [];
    updateUndoButtons();
  }

  function undo() {
    if (!undoStack.length) return;
    stopNarrationForEdit();
    redoStack.push(clone(scene));
    scene = undoStack.pop();
    selectedId = "";
    renderComplete();
    saveHistory();
    setStatus(isEn() ? "Last board action undone." : "Dernière action du tableau annulée.");
  }

  function redo() {
    if (!redoStack.length) return;
    stopNarrationForEdit();
    undoStack.push(clone(scene));
    scene = redoStack.pop();
    selectedId = "";
    renderComplete();
    saveHistory();
    setStatus(isEn() ? "Board action restored." : "Action du tableau rétablie.");
  }

  function updateUndoButtons() {
    if (ui.undo) ui.undo.disabled = !undoStack.length;
    if (ui.redo) ui.redo.disabled = !redoStack.length;
  }

  function setStatus(text) {
    if (ui.status) ui.status.textContent = text;
  }

  function notice(text) {
    setStatus(text);
    adapter.notice?.(text);
  }

  function svgNode(tag, attributes = {}, text = "") {
    const element = document.createElementNS(NS, tag);
    Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, String(value)));
    if (text) element.textContent = text;
    return element;
  }

  function wrapLabel(label, max = 22) {
    const words = cleanText(label, 180).split(" ");
    const lines = [];
    let line = "";
    for (const word of words) {
      if (line && (line + " " + word).length > max) {
        lines.push(line);
        line = word;
      } else {
        line = line ? line + " " + word : word;
      }
    }
    if (line) lines.push(line);
    return lines;
  }

  function appendCenteredText(group, x, y, label, {size = 22, max = 22, weight = 650} = {}) {
    const lines = wrapLabel(label, max);
    const text = svgNode("text", {x, y: y - ((lines.length - 1) * size * 0.55), "text-anchor": "middle", "dominant-baseline": "middle", fill: "#000000", "font-size": size, "font-weight": weight, "font-family": "Segoe UI, system-ui, sans-serif", "pointer-events": "none"});
    lines.forEach((line, index) => text.append(svgNode("tspan", {x, dy: index === 0 ? 0 : size * 1.12}, line)));
    group.append(text);
    return text;
  }

  const CHAR_EM = 0.5;
  function slideLines(label, width, size) {
    const perLine = Math.max(12, Math.floor(width / (size * CHAR_EM)));
    let lines = 0, line = 0;
    for (const word of String(label || "").replace(/\s+/g, " ").trim().split(" ")) {
      if (line && line + 1 + word.length > perLine) { lines += 1; line = word.length; }
      else line = line ? line + 1 + word.length : word.length;
    }
    return lines + (line ? 1 : 0);
  }
  // Height that fits a slide card's header, body and exclusion note.
  function slideCardHeight({label = "", body = "", note = "", w = 400, size = 21, pictogram = ""} = {}) {
    const headerW = w - 36 - (pictogram ? 50 : 0);
    let h = slideLines(label, headerW, 24) > 1 ? 92 : 64;
    if (body) h += 18 + slideLines(body, w - 40, size) * size * 1.25 + 12;
    if (note) h += slideLines("✕ " + note, w - 40, 19) * 19 * 1.25 + 8;
    return Math.round(h + 18);
  }
  // Left-aligned text wrapped to a pixel width; whole words, every line kept up to maxLines.
  // Returns the y below the last line.
  function appendLeftText(group, x, y, label, width, size, weight = 500, fill = "#111827", maxLines = 8) {
    const perLine = Math.max(12, Math.floor(width / (size * CHAR_EM)));
    const words = String(label || "").replace(/\s+/g, " ").trim().split(" ");
    const lines = [];
    let line = "";
    for (const word of words) {
      if (line && (line + " " + word).length > perLine) { lines.push(line); line = word; }
      else line = line ? line + " " + word : word;
    }
    if (line) lines.push(line);
    if (lines.length > maxLines) {
      lines.length = maxLines;
      lines[maxLines - 1] = lines[maxLines - 1].replace(/\s*\S*$/, "") + " …";
    }
    const text = svgNode("text", {x, y, fill, "font-size": size, "font-weight": weight, "dominant-baseline": "hanging",
      "font-family": "Segoe UI, system-ui, sans-serif", "pointer-events": "none"});
    lines.forEach((value, index) => text.append(svgNode("tspan", {x, dy: index === 0 ? 0 : size * 1.25}, value)));
    group.append(text);
    return y + lines.length * size * 1.25;
  }

  function elementAriaLabel(element) {
    const names = isEn()
      ? {node: "Concept", "cycle-node": "Cycle step", arrow: "Arrow", freehand: "Freehand stroke", rectangle: "Rectangle", ellipse: "Ellipse", text: "Text", axis: "Chart axes", bar: "Value", "line-path": "Trend", "line-point": "Data point"}
      : {node: "Notion", "cycle-node": "Étape du cycle", arrow: "Flèche", freehand: "Trait libre", rectangle: "Rectangle", ellipse: "Ellipse", text: "Texte", axis: "Axes du graphique", bar: "Valeur", "line-path": "Tendance", "line-point": "Point de données"};
    return (names[element.type] || element.type) + (element.label ? " : " + element.label : "") + (element.value !== null ? " " + element.value : "");
  }

  const measureLabel = document.createElement("canvas").getContext("2d");
  function fitLabel(group, label, cx, cy, width, height, size, ink = "#122443", weight = 650) {
    if (!label) return;
    let lines;
    do {
      measureLabel.font = weight + " " + size + "px Segoe UI, sans-serif";
      lines = [""];
      for (const word of label.split(/\s+/)) {
        const trial = (lines.at(-1) + " " + word).trim();
        if (lines.at(-1) && measureLabel.measureText(trial).width > width) lines.push(word);
        else lines[lines.length - 1] = trial;
      }
      if (lines.length * size * 1.2 <= height || size <= 12) break;
      size -= 2;
    } while (true);
    size = Math.min(size, height / (1.2 * lines.length));
    lines.forEach((line,i) => {
      const attrs = {x:cx,y:cy+(i-(lines.length-1)/2)*size*1.18,
        "font-family":"Segoe UI, sans-serif","font-weight":weight,"font-size":size,
        fill:ink,"text-anchor":"middle","dominant-baseline":"central"};
      if (measureLabel.measureText(line).width > width) Object.assign(attrs,{textLength:width,lengthAdjust:"spacingAndGlyphs"});
      group.append(svgNode("text",attrs,line));
    });
  }

  const palette = ["#1554ab","#006a62","#6639ac","#a44317","#165f80","#8d3562"];
  function drawConcept(group, el) {
    const {x,y,w,h,label,design,index=0,detail=""} = el;
    const cx=x+w/2, cy=y+h/2, ink=palette[index%palette.length];
    if (design==="heading") {
      group.append(svgNode("path",{d:"M40 94H1160",stroke:"#cbd8e8","stroke-width":2}));
      fitLabel(group,label,600,48,1100,78,36);
      return;
    }
    if (design==="timeline") {
      const above=index%2===0;
      const dot=376;
      group.append(svgNode("path",{d:"M"+x+" "+dot+"h"+w+" M"+cx+" "+dot+"v"+(above?-38:38),stroke:ink,"stroke-width":4,fill:"none"}),
        svgNode("circle",{cx,cy:dot,r:12,fill:ink,stroke:"white","stroke-width":3}));
      fitLabel(group,label,cx,y+h*.32,w-12,h*.56,25,ink);
      fitLabel(group,detail,cx,y+h*.75,w-12,h*.43,18,"#243950",450);
      return;
    }
    if (design==="metric_bars") {
      const length=690*el.ratio;
      fitLabel(group,label,202,cy,336,h-8,21);
      group.append(svgNode("rect",{x:390,y:cy-13,width:690,height:26,rx:8,fill:"#e9eff7"}),
        svgNode("rect",{x:390,y:cy-13,width:length,height:26,rx:8,fill:ink}));
      fitLabel(group,String(el.value),1130,cy,86,h,20);
      return;
    }
    const row=design==="comparison" || design==="comparison_grid";
    const hub=design==="mindmap" || design==="concept_hub";
    const compact=h<140 || row;
    const radius=Math.min(48,h*.22,w*.2);
    const ix=compact?x+radius+17:cx, iy=compact?cy:y+radius+18;
    const highlight=row && index<2;
    if (row || compact || design==="summary") {
      group.append(svgNode("rect",{x,y,width:w,height:h,rx:row?6:20,
        fill:highlight?ink:index%2?"#edf4fc":"#eff8f6",class:"board-node-shape"}));
    }
    group.append(svgNode("circle",{cx:ix,cy:iy,r:radius,fill:highlight?"#ffffff":ink,class:"board-node-shape"}));
    if (hub || design==="architecture") group.append(svgNode("circle",{cx:ix,cy:iy,r:radius+7,fill:"none",stroke:ink,"stroke-width":3,opacity:.24}));
    const fg=highlight?ink:"#fff";
    if (el.pictogram) group.append(svgNode("path",{d:boardPictograms[el.pictogram],"data-pictogram":el.pictogram,
      transform:"translate("+(ix-radius*.63)+" "+(iy-radius*.63)+") scale("+radius*1.26/24+")",
      fill:"none",stroke:fg,"stroke-width":1.7,"stroke-linecap":"round","stroke-linejoin":"round"}));
    else fitLabel(group,String(index+1).padStart(2,"0"),ix,iy,radius*1.5,radius*1.5,26,fg);
    const left=compact?ix+radius+12:x+6, top=compact?y+6:iy+radius+14;
    const width=x+w-left-8, height=y+h-top-6, titleHeight=detail?height*.46:height;
    fitLabel(group,label,left+width/2,top+titleHeight/2,width,titleHeight,compact?23:27,highlight?"#fff":"#102442");
    if(detail) fitLabel(group,detail,left+width/2,top+(height+titleHeight)/2,width,height-titleHeight,19,highlight?"#fff":"#364963",450);
  }

  // What is managed, seen at a glance: the whole phone, or only some applications inside it.
  function drawConceptPicture(group, el) {
    const {x, y, w, h, color, design} = el;
    const shape = (tag, values) => group.append(svgNode(tag, values));
    if (design !== "device" && design !== "apps") {
      const r = Math.min(w, h) / 2;
      shape("circle", {cx: x + w / 2, cy: y + h / 2, r, fill: color, opacity: .13});
      if (el.pictogram) shape("path", {d: boardPictograms[el.pictogram], "data-pictogram": el.pictogram, fill: "none", stroke: color,
        "stroke-width": 1.5, "stroke-linecap": "round", "stroke-linejoin": "round",
        transform: `translate(${x + w / 2 - r * .6} ${y + h / 2 - r * .6}) scale(${r * 1.2 / 24})`});
      return;
    }
    const whole = design === "device", grey = "#94a3b8";
    const ph = h - 24, pw = ph * .56, px = x + (w - pw) / 2, py = y + 12;
    if (whole) shape("rect", {x: px - 11, y: y + 1, width: pw + 22, height: h - 2, rx: 24, fill: color, opacity: .14});
    if (whole) shape("rect", {x: px - 11, y: y + 1, width: pw + 22, height: h - 2, rx: 24, fill: "none", stroke: color,
      "stroke-width": 3, "stroke-dasharray": "9 7"});
    shape("rect", {x: px, y: py, width: pw, height: ph, rx: 14, fill: "#ffffff", stroke: whole ? color : grey, "stroke-width": 4});
    shape("path", {d: `M${px + pw * .38} ${py + ph - 10}h${pw * .24}`, stroke: whole ? color : grey, "stroke-width": 4, "stroke-linecap": "round"});
    const tile = pw * .27, gap = pw * .1, left = px + (pw - 2 * tile - gap) / 2, top = py + ph * .1;
    for (let i = 0; i < 6; i += 1) {
      const kept = !whole && i > 1 && i < 4;  // the two work applications
      shape("rect", {x: left + (i % 2) * (tile + gap), y: top + Math.floor(i / 2) * (tile + gap), width: tile, height: tile, rx: 5,
        fill: whole || kept ? color : "#e2e8f0", opacity: whole ? .28 : 1});
    }
    if (!whole) shape("rect", {x: left - 7, y: top + tile + gap - 7, width: 2 * tile + gap + 14, height: tile + 14, rx: 9,
      fill: "none", stroke: color, "stroke-width": 3, "stroke-dasharray": "7 5"});
    const s = whole ? ph * .021 : ph * .014;  // the shield: over all of the phone, or beside its applications
    const sx = whole ? px + pw / 2 - 12 * s : px + pw - 9 * s, sy = whole ? py + ph / 2 - 12 * s : top + tile + gap - 14 * s;
    shape("path", {d: boardPictograms.shield, "data-pictogram": "shield", fill: "#ffffff", stroke: color, "stroke-width": 2.2,
      "stroke-linecap": "round", "stroke-linejoin": "round", transform: `translate(${sx} ${sy}) scale(${s})`});
  }

  function buildElement(element) {
    const group = svgNode("g", {
      "data-element-id": element.id,
      "data-step": element.step,
      "data-element-type": element.type,
      class: "board-element board-type-" + element.type,
      role: "button",
      tabindex: "0",
      "aria-label": elementAriaLabel(element),
    });
    const stroke = {"fill": "none", stroke: element.color, "stroke-width": element.width, "stroke-linecap": "round", "stroke-linejoin": "round", class: "board-stroke"};

    if (element.type === "node" || element.type === "cycle-node") {
      group.classList.add(element.type === "cycle-node" ? "board-cycle-node" : "board-node");
      if (element.design) drawConcept(group,element);
      else {
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: element.type === "cycle-node" ? element.h / 2 : 18, fill: "#ffffff", stroke: element.color, "stroke-width": 3, class: "board-node-shape board-stroke", filter: "url(#boardSoftShadow)"}));
      let fontSize = 22;
      let lineLength = 20;
      const iconSize = element.pictogram ? Math.min(70, Math.round(element.h * .59)) : 0;
      const inset = iconSize ? iconSize + 21 : 0;
      const textWidth = element.w - inset - 34;
      if (scene.kind === "lesson-notes" || iconSize) {
        fontSize = clamp(Math.floor(textWidth / 12), 19, 34);
        lineLength = Math.floor(textWidth / (fontSize * .58));
        const lineCount = wrapLabel(element.label, lineLength).length || 1;
        fontSize = Math.min(fontSize, Math.floor((element.h - 18) / (lineCount * 1.12)));
        lineLength = Math.floor(textWidth / (fontSize * .58));
      }
      if (iconSize) {
        const scale = iconSize / 24;
        group.append(svgNode("path", {...stroke, d: boardPictograms[element.pictogram],
          "data-pictogram": element.pictogram, "stroke-width": 1.8,
          transform: `translate(${element.x + 13} ${element.y + (element.h - iconSize) / 2}) scale(${scale})`,
        }));
      }
      appendCenteredText(group, element.x + (element.w + inset) / 2, element.y + element.h / 2, element.label, {size: fontSize, max: lineLength});
      }
    } else if (element.type === "slide-card") {
      // Agent 3 slide card: icon + label header, then complete sentences from the course.
      group.classList.add("board-slide-card");
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: 16,
        fill: "#ffffff", stroke: element.color, "stroke-width": 3, class: "board-stroke", filter: "url(#boardSoftShadow)"}));
      if (!element.label) {
        group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: 14,
          fill: element.color, opacity: 0.10}));
        if (element.pictogram) {
          group.append(svgNode("path", {...stroke, d: boardPictograms[element.pictogram], "data-pictogram": element.pictogram,
            "stroke-width": 1.8, transform: `translate(${element.x + 16} ${element.y + element.h / 2 - 21}) scale(1.75)`}));
        }
      } else {
      const headerX = element.x + 20 + (element.pictogram ? 50 : 0);
      const headerLines = slideLines(element.label, element.w - (headerX - element.x) - 16, 24);
      const headerH = Math.min(2, headerLines) > 1 ? 92 : 64;
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: Math.min(headerH, element.h), rx: 16,
        fill: element.color, opacity: 0.12}));
      if (element.pictogram) {
        group.append(svgNode("path", {...stroke, d: boardPictograms[element.pictogram], "data-pictogram": element.pictogram,
          "stroke-width": 1.8, transform: `translate(${element.x + 16} ${element.y + headerH / 2 - 20}) scale(1.67)`}));
      }
      appendLeftText(group, headerX, element.y + (headerH > 64 ? 16 : 20), element.label, element.w - (headerX - element.x) - 16, 24, 700, "#0f172a", 2);
      let bodyY = element.y + headerH + 18;
      if (element.body) bodyY = appendLeftText(group, element.x + 20, bodyY, element.body, element.w - 40, element.size || 21, 500, "#111827", 24) + 12;
      if (element.note) appendLeftText(group, element.x + 20, bodyY, "✕ " + element.note, element.w - 40, 19, 600, "#b91c1c", 4);
      }
    } else if (element.type === "concept-drawing") {
      group.classList.add("board-concept-drawing");
      drawConceptPicture(group, element);
    } else if (element.type === "slide-text") {
      group.classList.add("board-slide-text");
      appendLeftText(group, element.x, element.y, element.label, element.w || 1080, element.size || 24,
        element.width > 4 ? 700 : 500, element.color === "#6698ff" ? "#111827" : element.color, 24);
    } else if (element.type === "arrow") {
      group.classList.add("board-arrow");
      group.append(svgNode("path", {...stroke, d: element.d, "marker-end": "url(#boardArrowhead)"}));
      if (element.label) fitLabel(group, element.label,(element.x+element.x2)/2,(element.y+element.y2)/2-30,
        Math.max(88,Math.min(235,Math.abs(element.x2-element.x)-6)),48,18,"#244576");
    } else if (element.type === "freehand" || element.type === "line-path") {
      group.classList.add(element.type === "freehand" ? "board-freehand" : "board-line-path");
      group.append(svgNode("path", {...stroke, d: element.d}));
    } else if (element.type === "axis") {
      group.classList.add("board-axis");
      group.append(svgNode("path", {...stroke, d: element.d, stroke: "#888888", "stroke-width": 2}));
    } else if (element.type === "rectangle") {
      group.classList.add("board-rectangle");
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: 8, ...stroke}));
    } else if (element.type === "ellipse") {
      group.classList.add("board-ellipse");
      group.append(svgNode("ellipse", {cx: element.x, cy: element.y, rx: Math.abs(element.w), ry: Math.abs(element.h), ...stroke}));
    } else if (element.type === "text") {
      group.classList.add("board-text-element");
      appendCenteredText(group, element.x, element.y, element.label, {size: clamp(element.width * 5 + 12, 22, 52), max: 34, weight: 600});
    } else if (element.type === "bar") {
      group.classList.add("board-bar");
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: 8, fill: element.color, opacity: 0.88, class: "board-bar-shape"}));
      appendCenteredText(group, element.x + element.w / 2, element.y - 20, String(element.value), {size: 21, max: 12});
      appendCenteredText(group, element.x + element.w / 2, element.y + element.h + 30, element.label, {size: 17, max: 15, weight: 550});
    } else if (element.type === "line-point") {
      group.classList.add("board-line-point");
      group.append(svgNode("circle", {cx: element.x, cy: element.y, r: 10, fill: "#ffffff", stroke: element.color, "stroke-width": 5, class: "board-stroke"}));
      appendCenteredText(group, element.x, element.y - 26, String(element.value), {size: 17, max: 12});
      if (element.label) appendCenteredText(group, element.x, 570, element.label, {size: 16, max: 15, weight: 550});
    }

    group.addEventListener("click", event => {
      event.stopPropagation();
      if (panel.classList.contains("is-guided-board")) return;
      if (activeTool === "eraser") deleteElement(element.id);
      else selectElement(element.id);
    });
    group.addEventListener("keydown", event => {
      if (panel.classList.contains("is-guided-board")) return;
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      if (activeTool === "eraser") deleteElement(element.id);
      else selectElement(element.id);
    });
    return group;
  }

  // Owner video 10: the board area is wider than 16:9, so a 1200-wide slide left a third of
  // it empty. A deck slide takes the width it is given; every other scene keeps 1200 x 675.
  let frameWidth = 1200;
  function setFrameWidth(width) {
    frameWidth = Math.round(width);
    svg.setAttribute("viewBox", `0 0 ${frameWidth} 675`);
  }
  function renderScene() {
    // Owner video 13 (23 Dec): a slide restored after an explanation kept the 1200 frame of
    // that explanation, so its wide text ran past the right edge. Each scene keeps its frame.
    const wanted = scene.deckFrame ? (scene.frameWidth || frameWidth) : 1200;
    if (frameWidth !== wanted) setFrameWidth(wanted);
    const order = {axis: 0, arrow: 1, "line-path": 2, freehand: 3, rectangle: 4, ellipse: 4, node: 5, "cycle-node": 5, "slide-card": 5, bar: 6, "line-point": 7, text: 8, "slide-text": 8, "concept-drawing": 8};
    const elements = [...scene.elements].sort((a, b) => (order[a.type] || 0) - (order[b.type] || 0));
    ui.layer.replaceChildren(...elements.map(buildElement));
    ui.title.value = scene.title;
    panel.dataset.sceneKind = scene.kind;
    panel.dataset.elementCount = String(scene.elements.length);
    updateSelection();
    updateUndoButtons();
  }

  function setGroupProgress(group, progress) {
    const p = clamp(progress, 0, 1);
    group.dataset.progress = p.toFixed(3);
    group.style.pointerEvents = p > 0.02 ? "auto" : "none";
    group.setAttribute("tabindex", p > 0.02 ? "0" : "-1");
    group.setAttribute("aria-hidden", String(p <= 0.02));
    const type = group.dataset.elementType;
    const geometryOnly = ["arrow", "freehand", "axis", "line-path"].includes(type);
    group.style.opacity = geometryOnly ? (p > 0 ? "1" : "0") : String(p);
    group.style.transform = "";
    if (!geometryOnly && p < 1) {
      group.style.transform = type === "bar" ? `scaleY(${Math.max(0.02, p)})` : `translateY(${(1 - p) * 12}px)`;
    }
    group.querySelectorAll(".board-stroke").forEach(shape => {
      let length = 0;
      try { length = shape.getTotalLength(); } catch { length = 0; }
      if (length > 0) {
        shape.style.strokeDasharray = String(length);
        shape.style.strokeDashoffset = String(length * (1 - p));
      } else {
        shape.style.opacity = String(p);
      }
    });
  }

  function applyProgress(stepIndex, ratio = 1) {
    const effectiveRatio = reducedMotion() ? 1 : clamp(ratio, 0, 1);
    ui.layer.querySelectorAll(".board-element").forEach(group => {
      const step = Number(group.dataset.step) || 0;
      const firstLabel = scene.guided && stepIndex === 0 && group.querySelector("text")
        && !["arrow", "freehand", "axis", "line-path"].includes(group.dataset.elementType);
      setGroupProgress(group, step < stepIndex ? 1 : step === stepIndex
        ? (firstLabel ? 1 : effectiveRatio) : 0);
    });
    // During a lesson the total is the lesson plan, not the steps received so far ("9 / 9").
    const total = Math.max(1, scene.steps.length, scene.guided ? progressivePlan.length : 0);
    const current = clamp(stepIndex + 1, 0, Math.min(total, Math.max(1, scene.steps.length)));
    if (ui.step) ui.step.textContent = scene.steps.length
      ? (isEn() ? `Step ${current} / ${total}` : `Étape ${current} / ${total}`)
      : (isEn() ? "Free drawing" : "Dessin libre");
    if (ui.progress) ui.progress.style.width = (scene.steps.length ? clamp((stepIndex + effectiveRatio) / total * 100, 0, 100) : 0) + "%";
    if (stepIndex >= 0 && scene.steps[stepIndex]) ui.caption.textContent = scene.steps[stepIndex].text;
    else if (stepIndex < 0 && scene.guided) ui.caption.textContent = "";
  }

  function renderComplete() {
    renderScene();
    applyProgress(Number.MAX_SAFE_INTEGER, 1);
    if (!scene.steps.length) ui.caption.textContent = isEn()
      ? "Draw directly or ask the professor for a diagram, a cycle or a chart."
      : "Dessinez directement ou demandez au professeur un schéma, un cycle ou un graphique.";
    else ui.caption.textContent = scene.steps.at(-1)?.text || "";
  }

  function selectElement(id) {
    selectedId = id;
    updateSelection();
    const element = scene.elements.find(item => item.id === id);
    if (element && scene.steps[element.step]) ui.caption.textContent = scene.steps[element.step].text;
  }

  function updateSelection() {
    ui.layer.querySelectorAll(".board-element.is-selected").forEach(group => group.classList.remove("is-selected"));
    const element = scene.elements.find(item => item.id === selectedId);
    if (element) ui.layer.querySelector(`[data-element-id="${CSS.escape(selectedId)}"]`)?.classList.add("is-selected");
    if (ui.selection) ui.selection.textContent = element ? elementAriaLabel(element) : (isEn() ? "No selection" : "Aucune sélection");
    if (ui.explain) ui.explain.disabled = !element || !scene.steps.length;
    if (ui.deleteSelection) ui.deleteSelection.disabled = !element;
  }

  function deleteElement(id) {
    const element = scene.elements.find(item => item.id === id);
    if (!element) return;
    stopNarrationForEdit();
    pushUndo();
    scene.elements = scene.elements.filter(item => item.id !== id);
    scene.steps.forEach(step => { step.elementIds = step.elementIds.filter(elementId => elementId !== id); });
    selectedId = "";
    renderComplete();
    saveHistory();
    setStatus(isEn() ? "Element deleted. Undo remains available." : "Élément supprimé. Annulation toujours disponible.");
  }

  function clearBoard() {
    stopNarrationForEdit();
    pushUndo();
    scene = emptyScene(ui.title.value || (isEn() ? "Learning board" : "Tableau pédagogique"));
    selectedId = "";
    renderComplete();
    renderHistory();
    notice(isEn() ? "Board cleared. Previous diagrams remain in history." : "Tableau effacé. Les schémas précédents restent dans l’historique.");
  }

  function renderHistory() {
    if (!ui.history) return;
    ui.history.replaceChildren();
    ui.historyEmpty.hidden = historyEntries.length > 0;
    historyEntries.forEach(entry => {
      const item = document.createElement("li");
      item.className = "board-history-item" + (entry.scene.id === scene.id ? " is-current" : "");
      const restore = document.createElement("button");
      restore.type = "button";
      restore.className = "board-history-restore";
      restore.dataset.historyId = entry.id;
      const date = new Date(entry.savedAt);
      const when = Number.isNaN(date.getTime()) ? "" : new Intl.DateTimeFormat(language(), {day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"}).format(date);
      const title = document.createElement("strong");
      title.textContent = entry.scene.title;
      const meta = document.createElement("span");
      meta.textContent = when + " · " + entry.scene.elements.length + (isEn() ? " elements" : " éléments");
      restore.append(title, meta);
      restore.addEventListener("click", () => restoreHistory(entry.id));
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "board-history-delete";
      remove.setAttribute("aria-label", (isEn() ? "Delete " : "Supprimer ") + entry.scene.title);
      remove.textContent = "×";
      remove.addEventListener("click", () => {
        historyEntries = historyEntries.filter(item => item.id !== entry.id);
        persistHistory();
        renderHistory();
        setStatus(isEn() ? "Diagram removed from history." : "Schéma retiré de l’historique.");
      });
      item.append(restore, remove);
      ui.history.append(item);
    });
  }

  function restoreHistory(id) {
    const entry = historyEntries.find(item => item.id === id);
    const restored = normalizeScene(entry?.scene);
    if (!restored) return;
    stopNarrationForEdit();
    pushUndo();
    scene = restored;
    selectedId = "";
    renderComplete();
    saveHistory();
    setStatus(isEn() ? "Diagram restored. You can replay its narration." : "Schéma restauré. Vous pouvez rejouer sa narration.");
  }

  function addTemplateStep(target, text, elements) {
    const index = target.steps.length;
    elements.forEach(element => { element.step = index; });
    target.elements.push(...elements);
    target.steps.push({id: "step-" + index, text: cleanText(text, 600), elementIds: elements.map(element => element.id)});
  }

  function arrowBetween(a, b, color = "#6698ff", curved = false) {
    const sameRow = Math.abs(a.cy - b.cy) < 20;
    const x = sameRow ? (b.cx > a.cx ? a.cx + a.w / 2 : a.cx - a.w / 2) : a.cx;
    const y = sameRow ? a.cy : (b.cy > a.cy ? a.cy + a.h / 2 : a.cy - a.h / 2);
    const x2 = sameRow ? (b.cx > a.cx ? b.cx - b.w / 2 : b.cx + b.w / 2) : b.cx;
    const y2 = sameRow ? b.cy : (b.cy > a.cy ? b.cy - b.h / 2 : b.cy + b.h / 2);
    const d = curved
      ? `M ${x} ${y} Q 600 340 ${x2} ${y2}`
      : `M ${x} ${y} L ${x2} ${y2}`;
    return makeElement("arrow", {x, y, x2, y2, d, color, width: 4});
  }

  function defaultLabels(kind) {
    if (kind === "cycle") return isEn() ? ["Read", "Practice", "Review"] : ["Lire", "Pratiquer", "Réviser"];
    return isEn() ? ["Learner", "AI professor", "Local knowledge"] : ["Élève", "Professeur IA", "Connaissances"];
  }

  function createFlow(labels, title, kind = "flow") {
    const target = emptyScene(title || (isEn() ? "Guided concept diagram" : "Schéma guidé des notions"));
    target.kind = kind;
    const values = labels.slice(0, 6);
    const cycle = kind === "cycle";
    const columns = cycle ? values.length : Math.min(3, values.length);
    const rows = cycle ? 1 : Math.ceil(values.length / columns);
    const centers = values.map((label, index) => {
      if (cycle) {
        const angle = -Math.PI / 2 + index * Math.PI * 2 / values.length;
        return {cx: 600 + Math.cos(angle) * 330, cy: 340 + Math.sin(angle) * 215, w: 230, h: 92, label};
      }
      const col = index % columns;
      const row = Math.floor(index / columns);
      return {cx: (col + 1) * 1200 / (columns + 1), cy: rows === 1 ? 340 : 205 + row * 270, w: 250, h: 100, label};
    });
    centers.forEach((center, index) => {
      const elements = [];
      if (index > 0 && kind !== "lesson") elements.push(arrowBetween(centers[index - 1], center, "#6698ff", cycle));
      if (cycle && index === centers.length - 1 && centers.length > 2) elements.push(arrowBetween(center, centers[0], "#6698ff", true));
      elements.push(makeElement(cycle ? "cycle-node" : "node", {
        x: center.cx - center.w / 2,
        y: center.cy - center.h / 2,
        w: center.w,
        h: center.h,
        label: center.label,
        color: index % 2 ? "#2dd4bf" : "#6698ff",
      }));
      const narrationText = index === 0
        ? (isEn() ? `Let's begin with ${center.label}. This is the starting point of our diagram.` : `Commençons par ${center.label}. C’est le point de départ de notre schéma.`)
        : cycle && index === centers.length - 1
          ? (isEn() ? `Now ${center.label}. The loop returns to ${centers[0].label}, so learning can continue.` : `Voici maintenant ${center.label}. La boucle revient vers ${centers[0].label}, pour poursuivre l’apprentissage.`)
          : (isEn() ? `Next comes ${center.label}. The arrow shows how it connects with ${centers[index - 1].label}.` : `Vient ensuite ${center.label}. La flèche montre son lien avec ${centers[index - 1].label}.`);
      addTemplateStep(target, narrationText, elements);
    });
    return target;
  }

  function chartValues(labels, values) {
    const count = clamp(Math.max(labels.length, values.length), 1, 8);
    return Array.from({length: count}, (_, index) => ({
      label: labels[index] || (isEn() ? `Step ${index + 1}` : `Étape ${index + 1}`),
      value: Math.max(0, Number(values[index]) || 0),
    }));
  }

  function createChart(labels, values, title, kind = "bars") {
    const target = emptyScene(title || (isEn() ? "Interactive learning chart" : "Graphique pédagogique interactif"));
    target.kind = kind;
    const rows = chartValues(labels, values);
    const maximum = Math.max(1, ...rows.map(row => row.value));
    const axis = makeElement("axis", {d: "M 105 535 L 1110 535 M 105 535 L 105 85", color: "#888888", width: 2});
    addTemplateStep(target, isEn() ? "First, here are the chart axes. Each value will appear progressively with my explanation." : "Voici d’abord les axes du graphique. Chaque valeur apparaîtra progressivement avec mon explication.", [axis]);
    const slot = 960 / rows.length;
    if (kind === "line") {
      const points = rows.map((row, index) => [125 + slot * (index + 0.5), 535 - row.value / maximum * 390]);
      const path = makeElement("line-path", {d: points.map((point, index) => `${index ? "L" : "M"} ${point[0]} ${point[1]}`).join(" "), color: "#6698ff", width: 6});
      addTemplateStep(target, isEn() ? "The line now reveals the overall trend across all values." : "La courbe révèle maintenant la tendance générale de l’ensemble des valeurs.", [path]);
      rows.forEach((row, index) => {
        const point = makeElement("line-point", {x: points[index][0], y: points[index][1], label: row.label, value: row.value, color: index % 2 ? "#2dd4bf" : "#6698ff"});
        addTemplateStep(target, isEn() ? `${row.label} reaches ${row.value}. Compare this point with the previous part of the curve.` : `${row.label} atteint ${row.value}. Comparez ce point avec la partie précédente de la courbe.`, [point]);
      });
    } else {
      rows.forEach((row, index) => {
        const width = Math.min(110, slot * 0.58);
        const height = row.value / maximum * 390;
        const bar = makeElement("bar", {x: 125 + slot * index + (slot - width) / 2, y: 535 - height, w: width, h: height, label: row.label, value: row.value, color: index % 2 ? "#2dd4bf" : "#6698ff"});
        addTemplateStep(target, isEn() ? `${row.label} has a value of ${row.value}. The bar height makes the comparison immediate.` : `${row.label} a une valeur de ${row.value}. La hauteur de la barre rend la comparaison immédiate.`, [bar]);
      });
    }
    return target;
  }

  function createTemplate(kind, {labels = [], values = [], title = ""} = {}) {
    stopNarrationForEdit();
    pushUndo();
    const cleanedLabels = labels.map(label => cleanText(label, 50)).filter(Boolean).slice(0, 8);
    if (kind === "bars" || kind === "line") {
      scene = createChart(cleanedLabels, values.slice(0, 8), title, kind);
    } else {
      scene = createFlow(cleanedLabels.length ? cleanedLabels : defaultLabels(kind), title, kind === "cycle" ? "cycle" : "flow");
    }
    selectedId = "";
    renderComplete();
    saveHistory();
    setStatus(isEn() ? "Diagram ready. Start narration for progressive drawing." : "Schéma prêt. Lancez la narration pour le dessin progressif.");
    return clone(scene);
  }

  function updateNarrationUi() {
    const external = externalNarration;
    const state = external ? external.state : narration.state;
    const active = narration.active || Boolean(external);
    panel.dataset.narrationState = state;
    panel.dataset.narrating = String(active);
    if (ui.play) ui.play.disabled = active && state === "playing";
    if (ui.pause) ui.pause.disabled = !active;
    if (ui.pause) ui.pause.textContent = state === "paused"
      ? (isEn() ? "Resume" : "Reprendre")
      : (isEn() ? "Pause" : "Pause");
  }

  function cancelNarration(nextState = "idle") {
    narration.token += 1;
    if (narration.raf) cancelAnimationFrame(narration.raf);
    narration = {
      active: false, state: nextState, step: narration.step, timing: null, raf: 0, token: narration.token,
      segmentOffset: 0, segmentLength: 0, segmentClipLength: 0,
    };
    updateNarrationUi();
  }

  function stopNarrationForEdit(course = null) {
    if (coursePlayback !== course) coursePlayback?.abort();
    if (narration.active || narration.state === "preparing") adapter.stopSpeaking?.();
    cancelNarration("idle");
  }

  function handleSpeechStop() {
    coursePlayback?.abort();
    if (narration.active || narration.state === "preparing") cancelNarration("stopped");
  }

  function audioRatio() {
    const player = adapter.player;
    if (!player) return 0;
    const current = Math.max(0, Number(player.currentTime) || 0);
    const duration = Number.isFinite(player.duration) && player.duration > 0
      ? player.duration
      : Number(narration.timing?.duration) || 0;
    if (!duration) return 0;
    const drawingDuration = scene.guided ? Math.min(duration, 1.25) : duration;
    return clamp(current / drawingDuration, 0, 1);
  }

  function syncNarrationFrame(token) {
    if (token !== narration.token || !narration.active || narration.state !== "playing") return;
    const segmentProgress = narration.segmentLength > 0 && narration.segmentClipLength > 0
      ? (narration.segmentOffset + narration.segmentClipLength * audioRatio()) / narration.segmentLength
      : audioRatio();
    narration.revealed = Math.max(narration.revealed, clamp(segmentProgress, 0, 1));
    applyProgress(narration.step, narration.revealed);
    narration.raf = requestAnimationFrame(() => syncNarrationFrame(token));
  }

  function completeNarration(token) {
    if (token !== narration.token) return;
    if (narration.raf) cancelAnimationFrame(narration.raf);
    narration.active = false;
    narration.state = "complete";
    narration.raf = 0;
    applyProgress(Number.MAX_SAFE_INTEGER, 1);
    updateNarrationUi();
    setStatus(isEn() ? "Narration complete. Select an element to review it." : "Narration terminée. Sélectionnez un élément pour le réviser.");
  }

  function lessonDiagram(visual, title, fallbackLabels) {
    const items = Array.isArray(visual?.items) ? visual.items.slice(0, 6) : [];
    const labels = items.map(item => cleanText(item?.label, 50));
    if (labels.length < 2 || labels.some(label => !label)) {
      if (fallbackLabels.length === 1) return createFlow(fallbackLabels, title, "lesson");
      const map = emptyScene(title);
      map.kind = "concept-map";
      const root = {cx: 600, cy: 340, w: 220, h: 100};
      const placeNode = (point, label, color) => makeElement("node", {
        x: point.cx - point.w / 2, y: point.cy - point.h / 2,
        w: point.w, h: point.h, label, color,
      });
      fallbackLabels.forEach((label, index) => {
        const angle = -Math.PI / 2 + (index * Math.PI * 2) / fallbackLabels.length;
        const branch = {cx: 600 + Math.cos(angle) * 355, cy: 340 + Math.sin(angle) * 205, w: 245, h: 106};
        const elements = [arrowBetween(root, branch), placeNode(branch, label, "#007c74")];
        if (index === 0) elements.unshift(placeNode(root, cleanText(title, 50), "#315ecc"));
        addTemplateStep(map, label, elements);
      });
      return map;
    }
    const values = items.map(item => /^\d+(?:[.,]\d+)?$/.test(item.detail)
      ? Number(item.detail.replace(",", ".")) : NaN);
    const diagramTitle = cleanText(visual.title, 90) || title;
    if (visual.kind === "bars" && values.every(Number.isFinite)) {
      return createChart(labels, values, diagramTitle);
    }
    const target = createFlow(labels, diagramTitle, visual.kind === "timeline" ? "timeline" : "lesson");
    const nodes = target.elements.filter(element => element.type === "node");
    nodes.forEach((node, index) => { node.pictogram = lessonPictogram(node.label, items[index]?.icon); });
    for (const link of Array.isArray(visual.links) ? visual.links.slice(0, 8) : []) {
      const origin = nodes[link.from - 1];
      const destination = nodes[link.to - 1];
      if (!origin || !destination || origin === destination) continue;
      const center = node => ({cx: node.x + node.w / 2, cy: node.y + node.h / 2, w: node.w, h: node.h});
      const arrow = arrowBetween(center(origin), center(destination));
      arrow.step = Math.max(origin.step, destination.step);
      arrow.label = cleanText(link.label, 36);
      target.elements.unshift(arrow);
    }
    return target;
  }

  function lessonLabelMatches(label, text) {
    const normalize = value => fold(value).replace(/[^a-z0-9]+/g, " ").trim();
    const words = " " + normalize(text) + " ";
    const ignored = new Set(["a", "an", "and", "de", "des", "du", "d", "et", "for", "la", "le", "les", "of", "the"]);
    const labelWords = normalize(label).split(" ").filter(word => word && !ignored.has(word));
    const initialism = labelWords.length >= 2 && labelWords.length <= 8
      ? labelWords.map(word => word[0]).join("")
      : "";
    const variants = [
      label,
      ...label.split(/[()]/),
      ...(label.match(/\b[A-Z]{2,8}\b/g) || []),
      initialism,
    ];
    return variants.some(variant => {
      const term = normalize(variant);
      return term && words.includes(" " + term + " ");
    });
  }

  function lessonActors(sections, lessonLanguage) {
    const cloud = /\b(?:cloud|nuage|infonuagique)\b/;
    const company = /\b(?:entreprises?|organisations?|organizations?|companies|company|offices?)\b/;
    const speech = sections.map(fold);
    const cloudStep = speech.findIndex(text => cloud.test(text));
    if (cloudStep < 0) return {actors: [], exchanges: []};
    const companyStep = speech.findIndex(text => cloud.test(text) && company.test(text));
    const service = sections[cloudStep].match(/^\s*(?:[-*#]+\s+)?([^.!?:*]{2,45}?)\s+(?:est un service|is a service|is a cloud)\b/i)?.[1].trim();
    const actors = [{label: service || (lessonLanguage === "en" ? "Cloud" : "Nuage"), step: cloudStep, term: "cloud", pictogram: "cloud"}];
    if (companyStep >= 0) actors.push({
      label: lessonLanguage === "en" ? "Organization" : "Entreprise",
      step: companyStep, term: "building", pictogram: "building",
    });
    const device = /\b(?:appareil|appareils|terminaux|devices?|endpoints?)\b/;
    const deviceStep = speech.findIndex(text => cloud.test(text) && device.test(text));
    if (deviceStep >= 0) actors.push({
      label: lessonLanguage === "en" ? "Managed devices" : "Appareils gérés",
      step: deviceStep, term: "managed-device", pictogram: "smartphone",
    });
    const exchanges = [];
    for (const [step, text] of speech.entries()) {
      for (const clause of text.split(/[;\n]|\b(?:tandis que|whereas)\b/)) {
        const fromCompany = company.exec(clause);
        const fromCloud = cloud.exec(clause);
        if (!fromCompany || !fromCloud) continue;
        const companyFirst = fromCompany.index < fromCloud.index;
        const source = companyFirst ? fromCompany : fromCloud;
        const destination = companyFirst ? fromCloud : fromCompany;
        const phrase = clause.slice(source.index + source[0].length, destination.index);
        if (/\b(?:pas|jamais|not|never)\b/.test(phrase)) continue;
        const sends = /\b(?:envoi\w*|renvoi\w*|transmet\w*|retourn\w*|send\w*|transmit\w*|return\w*)\b/.test(phrase);
        const receives = /\b(?:recoi\w*|recev\w*|receiv\w*)\b/.test(phrase);
        const directsData = /\b(?:donnees|data|resultats|results)\b/.test(clause) && /\b(?:vers|to)\b/.test(phrase);
        if (!sends && !receives && !directsData) continue;
        const outbound = receives && !sends ? !companyFirst : companyFirst;
        if (!exchanges.some(exchange => exchange.outbound === outbound)) exchanges.push({step, outbound});
      }
    }
    return {actors, exchanges};
  }

  function lessonArchitecture(sections, lessonLanguage) {
    const components = [
      {
        term: "intune-admin-center",
        pattern: /\b(?:centre d[’']administration|intune admin center)\b/,
        label: lessonLanguage === "en" ? "Intune admin center" : "Centre d’administration Intune",
        pictogram: "terminal",
      },
      {
        term: "entra-id-group",
        pattern: /\bgroupes?\b.{0,70}\bentra id\b|\bentra id\b.{0,35}\bgroupes?\b|\bgroups?\b.{0,70}\bentra id\b|\bentra id\b.{0,35}\bgroups?\b/,
        label: lessonLanguage === "en" ? "Entra ID group" : "Groupe Entra ID",
        pictogram: "network",
      },
      {
        term: "managed-device",
        pattern: /\b(?:points? de terminaison|appareils|terminaux|endpoints?|managed devices?)\b/,
        label: lessonLanguage === "en" ? "Managed device" : "Appareil géré",
        pictogram: "smartphone",
      },
    ];
    const text = sections.map(fold);
    const joined = text.join(" ");
    const found = components.map(component => {
      const match = component.pattern.exec(joined);
      if (!match) return null;
      return {
        ...component,
        index: match.index,
        step: text.findIndex(section => component.pattern.test(section)),
      };
    }).filter(Boolean);
    const hasManagementContext = found.some(component =>
      component.term === "intune-admin-center" || component.term === "entra-id-group");
    const hasEndpointMention = /\b(?:points? de terminaison|terminaux|endpoints?)\b/.test(joined);
    const actors = found.filter(component =>
      component.term !== "managed-device" || hasManagementContext || hasEndpointMention);
    const flows = [];
    for (const [fromTerm, toTerm, action, label] of [
      ["intune-admin-center", "entra-id-group", /\b(?:affect\w*|attribu\w*|assign\w*|target\w*)\b/, lessonLanguage === "en" ? "Assigns" : "Affecte"],
      ["entra-id-group", "managed-device", /\b(?:remi\w*|transmet\w*|d[eé]plo\w*|send\w*|deliver\w*|receiv\w*)\b/, lessonLanguage === "en" ? "Delivers" : "Remet"],
    ]) {
      const from = actors.find(component => component.term === fromTerm);
      const to = actors.find(component => component.term === toTerm);
      if (!from || !to || from.index >= to.index) continue;
      if (!action.test(joined.slice(from.index + from.pattern.exec(joined.slice(from.index))[0].length, to.index))) continue;
      flows.push({source: fromTerm, target: toTerm, step: to.step, label});
    }
    return {actors: actors.map(({term, label, pictogram, step}) => ({term, label, pictogram, step})), flows};
  }

  function lessonTopicMatches(note, text) {
    if (lessonLabelMatches(note.term, text) || lessonLabelMatches(note.label, text)) return true;
    const expansion = String(note.label || "").split(/[—–:]/).slice(1).join(" ");
    const keywords = fold(expansion).split(/[^a-z0-9]+/)
      .filter(word => word.length > 4 && !["gestion", "mobile", "mobiles", "management"].includes(word));
    const words = new Set(fold(text).split(/[^a-z0-9]+/));
    return keywords.some(word => words.has(word));
  }

  function genericLessonLabel(value) {
    return /^(?:objectifs?|objectives?|avantages?|advantages?|inconv[ée]nients?|disadvantages?|exemples?(?: concrets?)?|(?:concrete )?examples?|sc[eè]ne|scene|lesson|leçon)(?:\s+\d+(?:\/\d+)?)?\s*[:.]?$/iu.test(String(value || "").trim());
  }

  function lessonNotes(sections, visual, lessonLanguage, topicContext = []) {
    const notes = [];
    const seen = new Set();
    let currentTopic = "";
    for (const [step, section] of sections.entries()) {
      const previousTopic = currentTopic;
      const line = section.replace(/^\s*(?:[-*#]+|\d+[.)])\s+/, "").trim();
      const example = line.match(/^(?:par exemple|exemple(?: concret)?|pour illustrer[^,:]{0,45}|for example|(?:concrete )?example|to illustrate[^,:]{0,35})\b\s*[:,–-]?\s+(.+)/i);
      const definitions = [...line.matchAll(/([\p{L}][\p{L}’' -]{4,58})\s*\(([A-Z]{2,8})\)/gu)];
      for (const [, phrase, acronym] of definitions) {
        const name = phrase.trim().replace(/^(?:la|le|les|the)\s+/i, "");
        currentTopic = acronym;
        if (seen.has(acronym)) continue;
        seen.add(acronym);
        notes.push({label: `${acronym} — ${name}`, term: acronym, step});
      }
      const heading = line.match(/^\*\*([^*]+)\*\*\s*[:–—-]?/)?.[1]
        || line.match(/^([\p{L}][\p{L}\d ’'/-]{2,45})\s*[:–—]\s+/u)?.[1];
      if (heading && !genericLessonLabel(heading) && !example && !definitions.length) {
        currentTopic = heading;
        const key = fold(heading);
        if (!seen.has(key)) {
          seen.add(key);
          notes.push({label: cleanText(heading, 58), term: heading, step});
        }
      }
      if (example) {
        const subject = example[1].split(/[.!?\n]/)[0].trim();
        const comparison = subject.match(/^(.+?)\s*,?\s*(?:tandis que|alors que|alors qu['’]|whereas|while)\s+(.+)$/i);
        const examples = comparison ? [comparison[1], comparison[2]] : [subject];
        const localConcepts = notes.filter(note => note.term && !note.example);
        const conceptIndex = new Map((topicContext || [])
          .filter(note => note?.term)
          .map(note => [note.term, note]));
        for (const note of localConcepts) conceptIndex.set(note.term, note);
        const concepts = [...conceptIndex.values()];
        const recentConcepts = localConcepts.slice(-2);
        for (const [index, exampleText] of examples.entries()) {
          // Owner video 13: an example card ended mid-sentence ("… permet une"). Keep a whole
          // clause when one fits, otherwise mark the cut.
          const clause = exampleText.length <= 132 ? "" : exampleText.slice(0, 133).match(/^.{40,}[,;:—–](?=\s)/)?.[0];
          const excerpt = exampleText.length <= 132 ? exampleText
            : clause ? clause.replace(/[\s,;:—–]+$/, "") + "…" : wordSafe(exampleText, 131);
          if (!excerpt) continue;
          const label = lessonLanguage === "en" ? "Example" : "Exemple";
          const matchedTopics = concepts.filter(note => lessonTopicMatches(note, exampleText));
          const topics = matchedTopics.length
            ? matchedTopics.map(note => note.term)
            : comparison && recentConcepts.length === 2
              ? [recentConcepts[index].term]
              : previousTopic ? [previousTopic] : [];
          notes.push({label: excerpt, step, example: true, topic: topics[0] || "", topics, heading: label});
        }
      }
    }
    const linkedTopicSteps = new Map();
    for (const note of notes) {
      if (!note.example) continue;
      for (const topic of note.topics || (note.topic ? [note.topic] : [])) {
        if (topic && !linkedTopicSteps.has(topic)) linkedTopicSteps.set(topic, note.step);
      }
    }
    for (const concept of topicContext || []) {
      const step = linkedTopicSteps.get(concept.term);
      if (step === undefined || notes.some(note => !note.example && note.term === concept.term)) continue;
      notes.unshift({...concept, step});
    }
    const items = Array.isArray(visual?.items) ? visual.items : [];
    const missing = notes.some(note => !note.example
      && !items.some(item => lessonLabelMatches(note.term, item?.label || "")));
    if (!missing && !notes.some(note => note.example)) return [];
    return notes.slice(0, 9);
  }

  function lessonPresentationDetails(sections, lessonLanguage) {
    const english = lessonLanguage === "en";
    const actors = [];
    const flows = [];
    const seen = new Map();
    const add = (term, label, pictogram, step) => {
      if (seen.has(term)) return seen.get(term);
      const actor = {term, label, pictogram, step};
      seen.set(term, actor);
      actors.push(actor);
      return actor;
    };
    for (const [step, line] of sections.entries()) {
      const text = fold(line);
      const plain = line.replace(/\*\*|__/g, "").trim();
      const cloudService = plain.match(/^(?:[-*#0-9.)\s]*)?([^.!?:*]{2,40}?)\s+(?:est un service (?:dans le )?(?:cloud|infonuagique)|is a (?:cloud service|cloud-based service))\b/i)?.[1].trim();
      if (cloudService) {
        const term = /\bintune\b/i.test(cloudService) ? "intune-product" : "named-cloud-service";
        add(term, cloudService, "terminal", step);
        if (!flows.some(flow => flow.source === term && flow.target === "cloud")) {
          flows.push({source: term, target: "cloud", step, label: english ? "Runs in" : "Fonctionne dans"});
        }
      }
      const namedSuite = line.match(/\b(?:Microsoft|Office) 365\b/i)?.[0];
      const integration = /\b(?:integr\w*|connect\w*|ecosystem\w*)\b/.test(text);
      if (namedSuite) {
        add("product-suite", namedSuite, "cloud", step);
        if (integration && /\bintune\b/.test(text)) {
          add("intune-product", "Intune", "terminal", step);
          if (!flows.some(flow => flow.target === "product-suite")) {
            flows.push({source: "intune-product", target: "product-suite", step,
              label: english ? "Integrates with" : "S’intègre à"});
          }
        }
      }
      for (const [term, pattern, french, englishLabel, icon] of [
        ["apply-security", /\b(?:appliqu\w*|renforc\w*|configur\w*|apply|enforce)\b.{0,32}\b(?:securite|security)\b/, "Appliquer la sécurité", "Apply security", "shield"],
        ["deploy-apps", /\b(?:deplo[iy]\w*|deploy\w*)\b.{0,28}\b(?:applications?|apps?)\b/, "Déployer des applications", "Deploy apps", "terminal"],
        ["monitor-health", /\b(?:surveill\w*|monitor\w*)\b.{0,26}\b(?:integrite|conformite|health|compliance)\b/, "Surveiller l’état des appareils", "Monitor device health", "network"],
      ]) {
        if (pattern.test(text)) add(term, english ? englishLabel : french, icon, step);
      }
      for (const [term, match, icon] of [
        ["configuration-manager", plain.match(/\b(?:Microsoft )?Configuration Manager\b/i)?.[0], "server"],
        ["intune-product", plain.match(/\b(?:Microsoft )?Intune\b/i)?.[0], "cloud"],
        ["entra-id", plain.match(/\b(?:Microsoft )?Entra ID\b/i)?.[0], "network"],
        ["distribution-points", plain.match(/\b(?:points? de distribution|distribution points?)\b/i)?.[0], "server"],
        ["device-fleet", plain.match(/\b(?:[0-9][0-9 \u00a0\u202f]*\s+)?(?:ordinateurs? portables?|laptops?|appareils Windows|Windows devices)\b/i)?.[0], "terminal"],
        ["organization-example", plain.match(/\b(?:entreprise (?:de [^,.]{1,35} )?appel[ée]e|company (?:named|called))\s+([\p{Lu}][\p{L}\d-]*)/u)?.[1], "building"],
      ]) {
        if (match) add(term, match, icon, step);
      }
      const fleet = seen.get("device-fleet");
      const manager = seen.get("configuration-manager");
      if (fleet && manager && /\b(?:geres? par|managed by)\b/.test(text)
        && lessonLabelMatches(fleet.label, plain) && lessonLabelMatches(manager.label, plain)) {
        flows.push({source: manager.term, target: fleet.term, step, label: english ? "Manages" : "Gère"});
      }
      const platforms = [...new Set(line.match(/\b(?:Windows|macOS|iOS(?:\/iPadOS)?|iPadOS|Android|Linux|ChromeOS)\b/gi) || [])];
      if (platforms.length >= 2) add("managed-platforms", platforms.join(" · "), "smartphone", step);
    }
    return {actors, flows};
  }

  const RELATION_VERBS = [
    [/\bprovoqu|\bcaus|\bentra[iî]n|\bd[eé]clench|\bg[eé]n[eè]r|\bprodui/, "provoque", "causes"],
    [/\bpermet|\ballow|\benabl/, "permet", "allows"],
    [/\bcondui|\bm[eè]ne\b|\blead|\babouti/, "conduit à", "leads to"],
    [/\btransform|\bdevient|\bconverti/, "transforme", "transforms"],
    [/\benvoi|\bsend|\bexpedi/, "envoie", "sends"],
    [/\btransmet|\bdeliver|\bremet\b/, "transmet", "delivers"],
    [/\bappliqu|\bapply|\baffect|\bassign|\battribu/, "applique", "applies"],
    [/\bd[eé]ploi|\bdeploy/, "déploie", "deploys"],
    [/\bsynchronis|\bsync/, "synchronise", "syncs"],
    [/\bprot[eè]g|\bprotect|\bchiffr|\bencrypt/, "protège", "protects"],
    [/\bg[eè]re\b|\bg[eé]r[eé]|\bmanag|\bcontr[oô]l/, "gère", "manages"],
    [/\bd[eé]pend|\bdepend/, "dépend de", "depends on"],
    [/\baliment|\bfeed/, "alimente", "feeds"],
    [/\butilis|\buse\b|\buses\b/, "utilise", "uses"],
  ];

  function lessonRelationFlows(notes, sections, lessonLanguage) {
    const escape = value => String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const notions = notes
      .filter(note => note && note.term && !note.example && String(note.label || "").trim())
      .map(note => ({
        term: note.term,
        step: Number.isInteger(note.step) ? note.step : 0,
        names: [...new Set([String(note.label).trim(), String(note.term).trim()])].filter(Boolean),
      }));
    if (notions.length < 2) return [];
    const flows = [];
    const cloudNote = notions.find(notion => ["cloud", "nuage"].includes(fold(notion.term))
      || notion.names.some(name => ["cloud", "nuage"].includes(fold(name))));
    for (const [step, sentence] of sections.entries()) {
      const source = String(sentence || "");
      if (!source.trim()) continue;
      if (cloudNote && cloudNote.step <= step) {
        const cloudService = source.replace(/\*\*|__/g, "").trim().match(
          /^(?:[-*#0-9.)\s]*)?([^.!?:*]{2,40}?)\s+(?:est un service (?:dans le )?(?:cloud|infonuagique)|is a (?:cloud service|cloud-based service))\b/i,
        );
        const name = cloudService?.[1]?.trim();
        const serviceNote = name && notions.find(notion => notion.step <= step && notion.names.some(candidate =>
          fold(candidate) === fold(name) || fold(candidate).includes(fold(name)) || fold(name).includes(fold(candidate))));
        if (serviceNote && serviceNote.term !== cloudNote.term
          && !flows.some(flow => flow.source === serviceNote.term && flow.target === cloudNote.term)) {
          flows.push({source: serviceNote.term, target: cloudNote.term, step,
            label: cleanText(lessonLanguage === "en" ? "runs in" : "fonctionne dans", 36)});
        }
      }
      const found = [];
      for (const notion of notions) {
        if (notion.step > step) continue;
        let hit = null;
        for (const name of notion.names) {
          const match = new RegExp(escape(name), "i").exec(source);
          if (match) {
            hit = {start: match.index, end: match.index + match[0].length};
            break;
          }
        }
        if (hit) found.push({...notion, ...hit});
      }
      found.sort((left, right) => left.start - right.start);
      for (let index = 1; index < found.length; index += 1) {
        const from = found[index - 1];
        const to = found[index];
        if (from.term === to.term || to.start < from.end) continue;
        const between = fold(source.slice(from.end, to.start));
        const rule = RELATION_VERBS.find(([pattern]) => pattern.test(between));
        if (!rule) continue;
        if (flows.some(flow => flow.source === from.term && flow.target === to.term)) continue;
        const label = cleanText(lessonLanguage === "en" ? rule[2] : rule[1], 36);
        flows.push({source: from.term, target: to.term, step, label});
      }
    }
    return flows;
  }

  function lessonLayout(notes, title, sentences, flows) {
    const comparison = /\b(?:comparaison|compare[rs]?|difference|versus|vs|tandis que|alors que|whereas|comparison)\b/;
    const cues = [title, ...sentences].filter(text => comparison.test(fold(text)));
    const concepts = notes.filter(note => note.term && !note.example);
    const pair = cues.map(cue => concepts.filter(note => lessonLabelMatches(note.term, cue) ||
      lessonLabelMatches(note.label, cue))).find(matches => matches.length === 2);
    if (pair) {
      const columns = pair.map(note => [note]);
      for (const note of notes.filter(item => !pair.includes(item))) {
        const topics = [note.topic, ...(note.topics || [])];
        const related = pair.findIndex(item => topics.includes(item.term));
        const side = related >= 0 ? related : Number(columns[1].length < columns[0].length);
        columns[side].push(note);
      }
      if (columns.every(column => column.length <= 4)) {
        const row = 480 / Math.max(...columns.map(column => column.length));
        return {kind: "comparison", order: [...pair, ...columns.flatMap(column => column.slice(1))],
          positions: new Map(columns.flatMap((column, side) => column.map((note, index) =>
            [note, {x: 42 + side * 568, y: 151 + index * row, w: 546, h: Math.min(265, row - 18)}])))};
      }
    }
    if (notes.length >= 2 && notes.length <= 4 && concepts.length === notes.length) {
      const links = new Map();
      for (const link of flows) {
        if (!links.has(link.source)) links.set(link.source, new Set());
        links.get(link.source).add(link.target);
      }
      const targets = new Set([...links.values()].flatMap(set => [...set]));
      const beginnings = notes.filter(note => !targets.has(note.term));
      if (beginnings.length === 1 && [...links.values()].every(outgoing => outgoing.size === 1)) {
        const order = [];
        let next = beginnings[0];
        while (next && !order.includes(next)) {
          order.push(next);
          const target = links.get(next.term)?.values().next().value;
          next = target && notes.find(note => note.term === target);
        }
        if (!next && order.length === notes.length) {
          const width = 1120 / order.length;
          return {kind: "process", order, positions: new Map(order.map((note, index) =>
            [note, {x: 40 + index * width + 16, y: 212, w: width - 32, h: 285}]))};
        }
      }
    }
    return null;
  }

  function createLessonNotes(title, notes, exchanges, flows, sentences) {
    const target = emptyScene(title);
    const layout = exchanges.length ? null : lessonLayout(notes, title, sentences, flows);
    target.kind = layout?.kind || "lesson-notes";
    const columns = Math.min(notes.length, notes.length <= 4 ? 2 : 3);
    const slot = 1120 / columns;
    const width = slot - 24;
    const rows = Math.ceil(notes.length / columns);
    const rowHeight = 480 / rows;
    const height = Math.min(rowHeight - 20, 320);
    const centers = new Map();
    const root = makeElement("node", {x: 60, y: 24, w: 1080, h: 98, label: title, color: "#315ecc"});
    root.design = "heading";
    target.elements.push(root);
    for (const [index, note] of (layout?.order || notes).entries()) {
      const {x, y, w, h} = layout?.positions.get(note) || {
        x: 40 + (index % columns) * slot + (slot - width) / 2,
        y: 152 + Math.floor(index / columns) * rowHeight + (rowHeight - height) / 2,
        w: width, h: height,
      };
      const label = note.example ? `${note.heading} · ${note.label}` : note.label;
      const pictogram = note.pictogram || lessonPictogram(label);
      const card = makeElement("node", {x, y, w, h, label, pictogram, color: note.example ? "#a56204" : "#007c74"}, note.step);
      Object.assign(card,{index, design:layout?.kind || (notes.length>4?"summary":"architecture")});
      const center = {cx: x + w / 2, cy: y + h / 2, w, h};
      if (note.example) {
        const topics = [...new Set([note.topic, ...(note.topics || [])].filter(Boolean))];
        for (const topic of topics) {
          const source = centers.get(topic);
          if (!source) continue;
          const link = arrowBetween(source, center, "#a56204");
          link.step = note.step;
          target.elements.push(link);
        }
      }
      if (note.term) centers.set(note.term, center);
      target.elements.push(card);
    }
    for (const exchange of exchanges) {
      const cloud = centers.get("cloud");
      const company = centers.get("building");
      if (!cloud || !company) break;
      const cloudEdge = cloud.cx + cloud.w / 2;
      const companyEdge = company.cx - company.w / 2;
      const x = exchange.outbound ? companyEdge : cloudEdge;
      const x2 = exchange.outbound ? cloudEdge : companyEdge;
      const y = cloud.cy + (exchange.outbound ? -27 : 27);
      target.elements.push(makeElement("arrow", {x, y, x2, y2: y,
        d: `M ${x} ${y} L ${x2} ${y}`, color: exchange.outbound ? "#315ecc" : "#007c74",
      }, exchange.step));
    }
    for (const flow of flows) {
      const source = centers.get(flow.source);
      const destination = centers.get(flow.target);
      if (!source || !destination) continue;
      const arrow = arrowBetween(source, destination);
      arrow.step = flow.step;
      arrow.label = cleanText(flow.label, 36);
      target.elements.push(arrow);
    }
    return target;
  }

  function lessonParagraphs(answer) {
    const paragraphs = String(answer || "").trim().split(/\n\s*\n/)
      .flatMap(paragraph => paragraph.split(/\n(?=\s*(?:#{1,6}\s|\d+[.)]\s|[-*]\s|\*\*))/))
      .map(paragraph => paragraph.trim()).filter(paragraph => paragraph &&
        !/^(?:\*+|#{1,6}\s+)?(?:\[Page \d+\]\s*$|Enseigne en t['’]appuyant sur le tableau|Teach using the board|Explique[rz]? clairement cette partie du cours|Question de vérification|Check your understanding|Peux-tu expliquer l[’']idée principale avec tes propres mots)/i.test(paragraph));
    const marker = /^(exemple(?: concret)?|(?:concrete )?example)\s*:?$/i;
    const result = [];
    for (let index = 0; index < paragraphs.length; index += 1) {
      const paragraph = paragraphs[index];
      const lines = paragraph.split("\n");
      const heading = lines[0].replace(/^[#\s]+|\*\*/g, "").trim();
      if (!marker.test(heading)) {
        result.push(paragraph);
        continue;
      }
      const next = lines.slice(1).join("\n").trim() || paragraphs[index + 1];
      if (!next || /^(?:#{1,6}\s|\*\*)/.test(next)) continue;
      if (lines.length === 1) index += 1;
      result.push(/example/i.test(heading) ? `For example, ${next}` : `Par exemple, ${next}`);
    }
    return result;
  }

  function chapterSections(text, pageTitle) {
    const sections = [{title: pageTitle, lines: []}];
    for (const raw of String(text || "").split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || fold(line) === fold(pageTitle)) continue;
      const markdown = line.match(/^#{1,6}\s+(.+)$/);
      const shortHeading = line.length <= 72 && line.split(/\s+/).length <= 10 && !/[.,:;!]$/.test(line)
        && !/^(?:[-*•]|\d+[.)])\s/.test(line);
      if (markdown || shortHeading) {
        sections.push({title: markdown?.[1] || line, lines: []});
      } else {
        sections.at(-1).lines.push(line);
      }
    }
    return sections.filter((section, index) => index || section.lines.length);
  }

  function outlineItem(text, content) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = text;
    details.append(summary, content);
    return details;
  }

  async function showChapterOutline(title, source) {
    chapterOutlineRequest?.abort();
    const panel = byId("boardChapterOutline");
    const body = byId("boardChapterSections");
    panel.hidden = !source;
    panel.open = false;
    body.replaceChildren();
    if (!source) return;
    const request = new AbortController();
    chapterOutlineRequest = request;
    body.textContent = isEn() ? "Loading chapter sections…" : "Chargement des sections du chapitre…";
    const result = document.createDocumentFragment();
    const multiplePages = source.start !== source.end;
    let missing = false;
    for (let page = source.start; page <= source.end && !request.signal.aborted; page += 4) {
      const pages = Array.from({length: Math.min(4, source.end - page + 1)}, (_, index) => page + index);
      const batch = await Promise.allSettled(pages.map(number => source.loadPage(number, request.signal)));
      if (request.signal.aborted) return;
      for (const [index, entry] of batch.entries()) {
        if (entry.status === "rejected") {
          missing = true;
          continue;
        }
        const unit = document.createElement("div");
        for (const section of chapterSections(entry.value.text, title)) {
          const list = document.createElement("ul");
          for (const line of section.lines) {
            const item = document.createElement("li");
            const terms = /^(.{3,85}?\([A-Z]{2,10}\))(?=\s|$)|^([^:]{3,70})\s*:/.exec(line);
            const namedServices = Array.from(line.matchAll(/(\p{Lu}[\p{L}\d-]+(?: [\p{Lu}\d][\p{L}\d-]*){1,4})\s*\((?:pour|for)\s/gu), match => match[1]);
            if (line.length > 115 || terms || namedServices.length) {
              const label = terms?.[1] || terms?.[2] || namedServices.join(" · ") || cleanText(line, 100) + "…";
              const paragraph = document.createElement("p");
              paragraph.textContent = line;
              item.append(outlineItem(label, paragraph));
            } else {
              item.textContent = line;
            }
            list.append(item);
          }
          unit.append(outlineItem(section.title, list));
        }
        result.append(multiplePages ? outlineItem(`Page ${pages[index]}`, unit) : unit);
      }
    }
    if (request.signal.aborted) return;
    body.replaceChildren(result);
    if (missing || !body.textContent) {
      const status = document.createElement("p");
      status.textContent = isEn()
        ? "Some chapter text could not be loaded."
        : "Une partie du texte du chapitre est indisponible.";
      body.append(status);
    }
  }

  function checkConcept(frame, signal) {
    if (signal.aborted) return Promise.resolve(false);
    const box=byId("boardUnderstanding"), answer=byId("boardOwnAnswer"), reference=byId("boardCheckReference");
    const question=byId("boardCheckQuestion"), check=byId("boardCheckAnswer"), next=byId("boardNextScene");
    const label=box.querySelector("label");
    const controls=[question,check,next,label];
    const original=controls.map(c=>c.textContent);
    const en=frame.settings.language==="en";
    question.textContent=(en?"How would you explain this in another situation? ":"Comment expliquerais-tu cette notion dans une autre situation ? ")+frame.settings.title;
    label.textContent=en?"Your explanation":"Ton explication";
    check.textContent=en?"Compare":"Comparer";
    next.textContent=en?"Continue":"Continuer";
    answer.value="";check.disabled=false;reference.hidden=true;box.hidden=false;
    box.scrollIntoView({block:"nearest"});
    return new Promise(resolve=>{
      const events=new AbortController();
      const finish=ok=>{
        events.abort();box.hidden=true;reference.hidden=true;
        controls.forEach((c,i)=>c.textContent=original[i]);
        resolve(ok);
      };
      signal.addEventListener("abort",()=>finish(false),{once:true,signal:events.signal});
      next.addEventListener("click",()=>finish(true),{signal:events.signal});
      check.addEventListener("click",()=>{
        const words=new Set(fold(answer.value).split(/[^a-z0-9]+/).filter(w=>w.length>=5));
        const sentences=frame.scene.steps.map(s=>s.text);
        const missing=sentences.find(s=>!fold(s).split(/[^a-z0-9]+/).some(w=>words.has(w)));
        reference.textContent=(missing?(en?"Consider this point. ":"Pense aussi à ce point. "):(en?"Compare your reasoning. ":"Compare ton raisonnement. "))+
          (missing ? [missing,...sentences.filter(s=>s!==missing)] : sentences).join(" ");
        reference.hidden=false;
      },{signal:events.signal});
    });
  }

  function narrateCourse(options) {
    ensureContext();
    void showChapterOutline(options.title, options.source);
    if (!byId("pausePerConcept")?.checked && options?.composition && Array.isArray(options.composition.elements) && options.composition.elements.length >= 2) {
      const compScene = renderCompositionPlan(options.composition, lessonParagraphs(options.answer).flatMap(
        p=>p.split(/(?<=[.!?])\s+(?=[A-ZÀ-Ü])/u)));
      if (compScene && typeof adapter.play === "function") {
        compScene.guided = true;
        stopNarrationForEdit();
        const course = new AbortController();
        coursePlayback = course;
        return playPreparedScene(compScene, {
          ...options,
          startStep: Number.isInteger(options.startStep) ? options.startStep : 0,
        }, course).finally(() => {
          if (coursePlayback === course) coursePlayback = null;
        });
      }
    }
    const paragraphs = lessonParagraphs(options.answer);
    if (!paragraphs.length || typeof adapter.play !== "function") return narrateLesson(options);
    const topicContext = lessonNotes(paragraphs, null, options.language || language())
      .filter(note => !note.example && note.term);
    const groups = [];
    for (const paragraph of paragraphs) {
      const previous = groups.at(-1);
      const heading = /^#{1,6}\s+|^\*\*[^*]+\*\*/.test(paragraph);
      if (!previous || previous.length >= 3 || (heading && previous.length >= 2)) groups.push([paragraph]);
      else previous.push(paragraph);
    }
    if (groups.length < 2 && !options.prefix) return narrateLesson(options);

    ensureContext();
    stopNarrationForEdit();
    const course = new AbortController();
    coursePlayback = course;
    const prepared = groups.map(group => {
      const answer = group.join("\n\n");
      const heading = group[0].match(/^(?:#{1,6}\s+|\d+[.)]\s+)?\*\*([^*]+)\*\*|^#{1,6}\s+([^\n]+)/);
      const label = cleanText((heading?.[1] || heading?.[2] || "").replace(/\*\*/g, ""), 90);
      const concept = lessonNotes(group, null, options.language || language())
        .find(note => !note.example && note.term)?.label;
      const opening = group[0].replace(/^\s*(?:[-*#]+|\d+[.)])\s+/, "")
        .replace(/\*\*|__/g, "").split(/(?<=[.!?])\s+|[;\n]/)[0].trim();
      const excerpt = opening.length <= 150 ? opening : options.title;
      const title = label && !genericLessonLabel(label) ? label
        : concept || (excerpt && !genericLessonLabel(excerpt) ? excerpt : options.title);
      const originalItems = options.visual?.items || [];
      const itemPositions = new Map();
      const items = originalItems.filter((item, position) => {
        if (!item?.label || !lessonLabelMatches(item.label, answer)) return false;
        itemPositions.set(position + 1, itemPositions.size + 1);
        return true;
      });
      const links = (options.visual?.links || []).filter(link => itemPositions.has(link.from) && itemPositions.has(link.to))
        .map(link => ({...link, from: itemPositions.get(link.from), to: itemPositions.get(link.to)}));
      const settings = {
        ...options, title, answer, topicContext,
        visual: items.length >= 2 ? {...options.visual, title, items, links} : null,
        prefix: "",
      };
      return {settings, scene: buildLessonScene(settings)};
    });
    const intro = options.prefix && {
      ...options,
      title: /^(?:petit bilan|quick recap)\b/i.test(options.prefix.trim())
        ? (options.language === "en" ? "Previous chapter recap" : "Récapitulatif du chapitre précédent")
        : (options.language === "en" ? "Course introduction" : "Introduction au cours"),
      answer: options.prefix,
      visual: null,
      prefix: "",
    };
    const introScene = intro && buildLessonScene(intro);
    return (async () => {
      const firstScene = Number.isInteger(options.startScene) ? clamp(options.startScene, 0, groups.length - 1) : 0;
      if (firstScene === 0 && introScene && !await playPreparedScene(introScene, intro, course)) return false;
      for (let index = firstScene; index < prepared.length; index += 1) {
        if (course.signal.aborted) return false;
        const frame = prepared[index];
        if (!frame.scene) continue;
        options.onScene?.(index);
        const completed = await playPreparedScene(frame.scene, {
          ...frame.settings,
          startStep: index === firstScene ? options.startStep : 0,
        }, course);
        if (!completed || course.signal.aborted) return false;
        if (index+1<prepared.length && byId("pausePerConcept")?.checked &&
            !await checkConcept(frame,course.signal)) return false;
      }
      return true;
    })().finally(() => {
      if (coursePlayback === course) coursePlayback = null;
    });
  }

  function buildLessonScene({title, answer, visual, language: lessonLanguage, topicContext = []}) {
    title = String(title || "").replace(/\*\*|__/g, "");
    if (Array.isArray(visual?.items) && visual.items.some(item => genericLessonLabel(item?.label))) {
      const positions = new Map();
      const items = visual.items.filter((item, index) => {
        if (!item?.label || genericLessonLabel(item.label)) return false;
        positions.set(index + 1, positions.size + 1);
        return true;
      });
      const links = (visual.links || []).filter(link => positions.has(link.from) && positions.has(link.to))
        .map(link => ({...link, from: positions.get(link.from), to: positions.get(link.to)}));
      visual = items.length ? {...visual, items, links} : null;
    }
    let paragraphs = lessonParagraphs(answer);
    if (!paragraphs.length || typeof adapter.play !== "function") return null;
    if (paragraphs.length === 1 && typeof Intl.Segmenter === "function") {
      const sentences = new Intl.Segmenter(lessonLanguage, {granularity: "sentence"});
      paragraphs = Array.from(sentences.segment(paragraphs[0]), item => item.segment.trim()).filter(Boolean);
    }
    const labels = paragraphs.slice(0, 6).map(section => {
      const firstLine = section.split("\n")[0].replace(/^\s*(?:#{1,6}\s+|\d+[.)]\s+|[-*]\s+)/, "");
      const heading = firstLine.match(/^\*\*([^*]+)\*\*/)?.[1]
        || firstLine.match(/^(.{3,48}?)\s+(?:est|sont|désigne|permet|is|are|means|allows)\s+/i)?.[1]
        || firstLine.split(/[:.!?]/)[0];
      const label = genericLessonLabel(heading)
        ? firstLine.replace(/^\*\*[^*]+\*\*|^[^:]+:/, "").replace(/^[:\s–—*-]+/, "").trim()
        : heading.trim() || firstLine;
      return label.length > 72 ? label.slice(0, 72).replace(/\s+\S*$/, "") + "…" : label;
    });
    const segmenter = typeof Intl.Segmenter === "function" ? new Intl.Segmenter(lessonLanguage, {granularity: "sentence"}) : null;
    const paragraphStarts = [];
    const sentenceSections = [];
    for (const paragraph of paragraphs) {
      paragraphStarts.push(sentenceSections.length);
      const sentences = segmenter
        ? Array.from(segmenter.segment(paragraph), item => item.segment.trim()).filter(Boolean)
        : [paragraph];
      sentences.forEach(sentence => sentenceSections.push(
        ...sentence.split(/(?<=[,;:])\s+(?=(?:par exemple|for example|pour illustrer|to illustrate|ce qui signifie|which means|d[eé]ployer|deploy(?:ing)?)\b)|\s+(?=(?:et surveiller|and monitor)\b)/i),
      ));
    }
    // Owner video 13 (23 Dec): the illustration agent had drawn a 5-step diagram with a
    // sentence under each step, but the board kept only icons guessed from the spoken words,
    // so the answer ended with no real illustration. A structured diagram is now shown as is.
    const drawn = structuredDiagramScene(visual, title, sentenceSections, lessonLanguage);
    if (drawn) return drawn;
    const {actors, exchanges} = lessonActors(sentenceSections, lessonLanguage);
    const architecture = lessonArchitecture(sentenceSections, lessonLanguage);
    const lessonCards = lessonNotes(sentenceSections, visual, lessonLanguage, topicContext);
    const structuredItems = Array.isArray(visual?.items) ? visual.items : [];
    const needsActors = exchanges.length || architecture.flows.length || lessonCards.length || structuredItems.length < 2
      || actors.some(actor => !structuredItems.some(item => lessonPictogram(item.label, item.icon) === actor.pictogram))
      || architecture.actors.some(actor => !actors.some(existing => existing.term === actor.term)
        && !structuredItems.some(item => item?.label && lessonLabelMatches(actor.label, item.label)));
    const actorCards = needsActors
      ? [...actors, ...architecture.actors.filter(actor => !actors.some(existing => existing.term === actor.term)
        && !structuredItems.some(item => item?.label && lessonLabelMatches(actor.label, item.label)))]
      : [];
    const relatedItems = actorCards.length || lessonCards.length ? structuredItems.flatMap((item, index) => {
      const label = cleanText(item.label, 50);
      const pictogram = lessonPictogram(label, item.icon);
      const step = sentenceSections.findIndex(text => label && lessonLabelMatches(label, text));
      if (step < 0 || actorCards.some(actor => fold(actor.label) === fold(label))
        || lessonCards.some(note => !note.example && lessonLabelMatches(note.term, label))) return [];
      return [{label, pictogram, step, term: "visual-item-" + index}];
    }) : [];
    const presentation = lessonPresentationDetails(sentenceSections, lessonLanguage);
    if (structuredItems.length >= 2 && presentation.actors.length === 1 && presentation.actors[0].term === "intune-product") {
      presentation.actors.length = 0;
    }
    const namedCloud = presentation.flows.some(flow => flow.target === "cloud");
    const cards = actorCards.map(actor => namedCloud && actor.term === "cloud"
      ? {...actor, label: lessonLanguage === "en" ? "Cloud" : "Nuage"} : actor);
    const notes = [...cards, ...lessonCards, ...presentation.actors.filter(actor =>
      ![...cards, ...lessonCards].some(note => fold(note.label) === fold(actor.label))
    ), ...relatedItems].slice(0, 9);
    const relationFlows = lessonRelationFlows(notes, sentenceSections, lessonLanguage);
    const structuredFlows = (Array.isArray(visual?.links) ? visual.links : []).flatMap(link => {
      const fromLabel = structuredItems[link.from - 1]?.label;
      const toLabel = structuredItems[link.to - 1]?.label;
      if (!fromLabel || !toLabel) return [];
      const from = notes.find(note => note.term && !note.example && lessonLabelMatches(note.label, fromLabel));
      const to = notes.find(note => note.term && !note.example && lessonLabelMatches(note.label, toLabel));
      if (!from || !to || from === to) return [];
      const firstStep = Math.max(from.step, to.step);
      const step = sentenceSections.findIndex((text, index) => index >= firstStep &&
        ((lessonLabelMatches(fromLabel, text) && lessonLabelMatches(toLabel, text)) || lessonLabelMatches(link.label, text)));
      return step < 0 ? [] : [{source: from.term, target: to.term, step, label: link.label}];
    });
    const preparedScene = notes.length
      ? createLessonNotes(title, notes, exchanges, [...architecture.flows, ...presentation.flows, ...structuredFlows, ...relationFlows], sentenceSections)
      : lessonDiagram(visual, title, labels);
    if (!notes.length) {
      preparedScene.elements.forEach(element => {
        if (element.type === "node" && !element.pictogram) element.pictogram = lessonPictogram(element.label);
      });
    }
    preparedScene.guided = true;
    const sections = preparedScene.kind === "concept-map" ? paragraphs : sentenceSections;
    const revealSteps = preparedScene.steps.map((_, index) => {
      if (preparedScene.kind === "concept-map") return index;
      const label = preparedScene.elements.filter(element => element.step === index && element.label && element.type !== "arrow").at(-1)?.label;
      const match = label ? sections.findIndex(text => lessonLabelMatches(label, text)) : -1;
      return match >= 0 ? match : (paragraphStarts[index] ?? sections.length - 1);
    });
    preparedScene.steps = sections.map((text, index) => ({id: "step-" + index, text: text.replace(/\*\*|__/g, ""), elementIds: []}));
    preparedScene.elements.forEach(element => {
      if (!notes.length) element.step = revealSteps[element.step] ?? 0;
      preparedScene.steps[element.step].elementIds.push(element.id);
    });
    return preparedScene;
  }

  function structuredDiagramScene(visual, title, sections, lessonLanguage) {
    const kinds = new Set(["diagram", "process", "flow", "steps", "timeline", "cycle"]);
    const items = (Array.isArray(visual?.items) ? visual.items : [])
      .map(item => ({label: cleanText(item?.label || "", 60),
        detail: String(item?.detail || "").replace(/\s*\[(?:Page|p\.)[^\]]*\]/gi, "").replace(/\s+/g, " ").trim(),
        icon: item?.icon || ""}))
      .filter(item => item.label);
    if (!kinds.has(visual?.kind) || items.length < 3 || items.length > 6 || !sections.length) return null;
    if (items.filter(item => item.detail.length >= 20).length < items.length - 1) return null;
    const target = emptyScene(cleanText(visual.title, 90) || title);
    target.kind = "lesson-diagram";
    target.guided = true;
    const n = items.length, cols = n <= 3 ? n : n === 4 ? 2 : 3, rows = Math.ceil(n / cols);
    const left = 48, gap = 40, w = (1104 - (cols - 1) * gap) / cols;
    let size = 18;
    const cardH = sz => Math.max(...items.map(item => slideCardHeight({label: item.label, body: wordSafe(item.detail, 170), w, size: sz, pictogram: "x"})));
    while (size > 15 && 96 + rows * cardH(size) + (rows - 1) * 26 > 650) size -= 1;
    const h = cardH(size);
    // each card appears with the sentence that speaks about it, in order
    let from = 0;
    const steps = items.map((item, index) => {
      const words = [item.label, item.detail.split(" ").slice(0, 6).join(" ")];
      const found = sections.findIndex((text, i) => i >= from && words.some(word => word && lessonLabelMatches(word, text)));
      const even = Math.min(sections.length - 1, Math.round(index * (sections.length - 1) / Math.max(1, n - 1)));
      const step = found >= 0 ? found : Math.max(from, even);
      from = step;
      return Math.min(step, sections.length - 1);
    });
    target.elements.push(makeElement("slide-text", {x: left, y: 26, w: 1104, label: target.title, size: 28, width: 6, color: "#0f172a"}, 0));
    target.elements.push(makeElement("line-path", {d: `M ${left} 74 L ${left + 220} 74`, color: "#34d399", width: 5}, 0));
    const colors = ["#2563eb", "#0d9488", "#7c3aed", "#d97706", "#db2777", "#0891b2"];
    items.forEach((item, index) => {
      const col = index % cols, row = Math.floor(index / cols);
      const x = left + col * (w + gap), y = 96 + row * (h + 26);
      if (col > 0) target.elements.push(makeElement("arrow", {d: `M ${x - gap + 6} ${y + 34} L ${x - 6} ${y + 34}`, color: "#94a3b8", width: 3}, steps[index]));
      target.elements.push(makeElement("slide-card", {x, y, w, h, label: `${index + 1}. ${item.label}`, body: wordSafe(item.detail, 170),
        size, pictogram: lessonPictogram(item.label, item.icon), color: colors[index % colors.length]}, steps[index]));
    });
    target.steps = sections.map((text, index) => ({id: "step-" + index, text: text.replace(/\*\*|__/g, ""), elementIds: []}));
    target.elements.forEach(element => target.steps[clamp(element.step || 0, 0, target.steps.length - 1)].elementIds.push(element.id));
    return target;
  }

  function narrateLesson(options) {
    const prepared = buildLessonScene(options);
    return prepared && playPreparedScene(prepared, options);
  }

  function playPreparedScene(prepared, {prefix, language: lessonLanguage, autoplay = true, startStep = 0, lessonSegments = []}, course = null) {
    ensureContext();
    stopNarrationForEdit(course);
    pushUndo();
    const segmentsByText = new Map(lessonSegments.map(segment => [fold(segment.text), segment]));
    prepared.steps.forEach(step => {
      const segment = segmentsByText.get(fold(step.text));
      if (segment) step.documentarySegmentId = segment.id;
    });
    scene = prepared;
    panel.classList.add("is-guided-board");
    selectedId = "";
    renderComplete();
    saveHistory();
    if (!autoplay) { openBoard(); applyProgress(startStep,1); return false; }
    return startNarration(startStep, {prefix, language: lessonLanguage});
  }

  async function startNarration(startStep = 0, {prefix = "", language: speechLanguage = language()} = {}) {
    if (!scene.steps.length) {
      notice(isEn() ? "Create a diagram or add a drawing before starting narration." : "Créez un schéma ou ajoutez un dessin avant de lancer la narration.");
      return false;
    }
    if (typeof adapter.play !== "function") {
      notice(isEn() ? "The professor voice is not ready yet." : "La voix du professeur n’est pas encore prête.");
      return false;
    }
    openBoard();
    cancelNarration("idle");
    const token = narration.token;
    const first = clamp(Number(startStep) || 0, 0, scene.steps.length - 1);
    const segments = scene.steps.slice(first).map((step, offset) => ({text: step.text, zoneIdx: first + offset, phase: "interactive-board"}));
    if (prefix) segments.unshift({text: prefix, zoneIdx: -1, phase: "interactive-board"});
    applyProgress(-1, 0);
    narration.state = "preparing";
    updateNarrationUi();
    setStatus(isEn() ? "Preparing synchronized professor narration…" : "Préparation de la narration synchronisée du professeur…");
    const result = adapter.play({
      segments,
      language: speechLanguage,
      mount: ui.audioMount,
      audioStatus: ui.audioStatus,
      boardNarration: true,
    }, (clipText, clipIndex, totalClips, allClips, timing, meta) => {
      if (token !== narration.token) return;
      const stepIndex = clamp(meta?.zoneIdx ?? first, -1, scene.steps.length - 1);
      if (!narration.active || narration.step !== stepIndex) narration.revealed = reducedMotion() ? 1 : 0;
      narration.active = true;
      narration.state = "playing";
      narration.step = stepIndex;
      narration.timing = timing;
      narration.segmentOffset = Math.max(0, Number(meta?.segmentOffset) || 0);
      narration.segmentLength = Math.max(0, Number(meta?.segmentLength) || 0);
      narration.segmentClipLength = Math.max(0, String(clipText || "").length);
      if (!reducedMotion() && narration.segmentLength > 0) {
        narration.revealed = Math.max(
          narration.revealed,
          clamp(narration.segmentOffset / narration.segmentLength, 0, 1),
        );
      }
      applyProgress(stepIndex, narration.revealed);
      panel.dispatchEvent(new CustomEvent("board-narration-clip", {
        detail: {text: clipText, step: stepIndex, segmentId: scene.steps[stepIndex]?.documentarySegmentId || null},
      }));
      if (stepIndex === -1) ui.caption.textContent = clipText;
      updateNarrationUi();
      setStatus(isEn() ? "Drawing synchronized with the professor voice." : "Dessin synchronisé avec la voix du professeur.");
      if (narration.raf) cancelAnimationFrame(narration.raf);
      narration.raf = requestAnimationFrame(() => syncNarrationFrame(token));
    });
    return Promise.resolve(result).then(completed => {
      if (token !== narration.token) return false;
      if (completed !== true) {
        cancelNarration("stopped");
        setStatus(isEn() ? "Narration stopped." : "Narration arrêtée.");
      } else {
        completeNarration(token);
      }
      return completed === true;
    }).catch(() => {
      if (token !== narration.token) return;
      cancelNarration("stopped");
      setStatus(isEn() ? "Narration could not be played." : "Impossible de lire la narration.");
      return false;
    });
  }

  function beginExternalNarration({pause, resume} = {}) {
    externalNarration = {pause, resume, state: "playing"};
    updateNarrationUi();
  }
  function setExternalNarrationState(state) {
    if (!externalNarration) return;
    externalNarration.state = state;
    updateNarrationUi();
  }
  function endExternalNarration() {
    if (!externalNarration) return;
    externalNarration = null;
    updateNarrationUi();
  }
  function toggleNarrationPause() {
    if (externalNarration) {
      const external = externalNarration;
      if (external.state === "paused") {
        external.state = "playing";
        void Promise.resolve(external.resume?.()).catch(() => {});
      } else {
        external.state = "paused";
        external.pause?.();
        setStatus(isEn() ? "Lesson paused." : "Leçon en pause.");
      }
      updateNarrationUi();
      return;
    }
    const player = adapter.player;
    if (!narration.active || !player) {
      void startNarration(Math.max(0, narration.step));
      return;
    }
    if (player.paused) {
      void player.play().then(() => {
        narration.state = "playing";
        updateNarrationUi();
        narration.raf = requestAnimationFrame(() => syncNarrationFrame(narration.token));
      }).catch(() => setStatus(isEn() ? "Use the audio player to resume." : "Utilisez le lecteur audio pour reprendre."));
    } else {
      player.pause();
      narration.state = "paused";
      if (narration.raf) cancelAnimationFrame(narration.raf);
      narration.raf = 0;
      updateNarrationUi();
      setStatus(isEn() ? "Voice and drawing paused together." : "Voix et dessin mis en pause ensemble.");
    }
  }

  function bindSpeechPlayer(player) {
    if (!player || player.dataset.boardBound === "yes") return;
    player.dataset.boardBound = "yes";
    player.addEventListener("playing", () => {
      if (!narration.active) return;
      narration.state = "playing";
      updateNarrationUi();
      if (narration.raf) cancelAnimationFrame(narration.raf);
      narration.raf = requestAnimationFrame(() => syncNarrationFrame(narration.token));
    });
    player.addEventListener("pause", () => {
      if (!narration.active || player.ended) return;
      narration.state = "paused";
      if (narration.raf) cancelAnimationFrame(narration.raf);
      narration.raf = 0;
      updateNarrationUi();
    });
    player.addEventListener("ended", () => {
      if (narration.active) {
        const segmentComplete = narration.segmentLength <= 0 ||
          narration.segmentOffset + narration.segmentClipLength >= narration.segmentLength;
        const segmentProgress = segmentComplete
          ? 1
          : (narration.segmentOffset + narration.segmentClipLength) / narration.segmentLength;
        narration.revealed = Math.max(narration.revealed, clamp(segmentProgress, 0, 1));
        applyProgress(narration.step, narration.revealed);
      }
    });
  }

  function pointFromEvent(event) {
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svg.getScreenCTM();
    if (!matrix) return {x: 0, y: 0};
    const local = point.matrixTransform(matrix.inverse());
    return {x: clamp(local.x, 0, frameWidth), y: clamp(local.y, 0, 675)};
  }

  function setTool(tool) {
    activeTool = tool;
    panel.dataset.tool = tool;
    panel.querySelectorAll("[data-board-tool]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.boardTool === tool)));
    svg.style.cursor = tool === "pen" || tool === "arrow" || tool === "rectangle" || tool === "ellipse" ? "crosshair" : tool === "eraser" ? "not-allowed" : tool === "text" ? "text" : "default";
    setStatus((isEn() ? "Active tool: " : "Outil actif : ") + tool + (tool === "text" ? (isEn() ? ". Click the canvas to place your text." : ". Cliquez sur le canevas pour placer le texte.") : ""));
  }

  function manualLabel(type) {
    const labels = isEn()
      ? {freehand: "freehand stroke", arrow: "arrow", rectangle: "rectangle", ellipse: "ellipse", text: "text"}
      : {freehand: "trait libre", arrow: "flèche", rectangle: "rectangle", ellipse: "ellipse", text: "texte"};
    return labels[type] || type;
  }

  function beginManualElement(event) {
    if (panel.classList.contains("is-guided-board")) return;
    if (event.button !== undefined && event.button !== 0) return;
    if (event.target.closest(".board-element")) return;
    if (!["pen", "arrow", "rectangle", "ellipse", "text"].includes(activeTool)) return;
    event.preventDefault();
    ensureContext();
    stopNarrationForEdit();
    const point = pointFromEvent(event);
    if (activeTool === "text" && !cleanText(ui.text.value, 180)) {
      notice(isEn() ? "Write the text in the toolbar first." : "Écrivez d’abord le texte dans la barre d’outils.");
      ui.text.focus();
      return;
    }
    pushUndo();
    const type = activeTool === "pen" ? "freehand" : activeTool;
    const stepIndex = scene.steps.length;
    const element = makeElement(type, {
      x: point.x,
      y: point.y,
      x2: point.x,
      y2: point.y,
      d: `M ${point.x} ${point.y}`,
      label: type === "text" ? ui.text.value : manualLabel(type),
      color: ui.color.value,
      width: Number(ui.width.value) || 4,
    }, stepIndex);
    scene.elements.push(element);
    scene.steps.push({
      id: "step-" + stepIndex,
      text: isEn() ? `Here is the ${manualLabel(type)} added to our board.` : `Voici ${type === "text" ? "le" : "la"} ${manualLabel(type)} ajouté${type === "text" ? "" : "e"} à notre tableau.`,
      elementIds: [element.id],
    });
    drawing = {pointerId: event.pointerId, start: point, element};
    svg.setPointerCapture?.(event.pointerId);
    renderComplete();
  }

  function moveManualElement(event) {
    if (!drawing || drawing.pointerId !== event.pointerId) return;
    event.preventDefault();
    const point = pointFromEvent(event);
    const element = drawing.element;
    element.x2 = point.x;
    element.y2 = point.y;
    if (element.type === "freehand") {
      element.d += ` L ${point.x.toFixed(1)} ${point.y.toFixed(1)}`;
    } else if (element.type === "arrow") {
      element.d = `M ${drawing.start.x} ${drawing.start.y} L ${point.x} ${point.y}`;
    } else if (element.type === "rectangle") {
      element.x = Math.min(drawing.start.x, point.x);
      element.y = Math.min(drawing.start.y, point.y);
      element.w = Math.abs(point.x - drawing.start.x);
      element.h = Math.abs(point.y - drawing.start.y);
    } else if (element.type === "ellipse") {
      element.x = (drawing.start.x + point.x) / 2;
      element.y = (drawing.start.y + point.y) / 2;
      element.w = Math.abs(point.x - drawing.start.x) / 2;
      element.h = Math.abs(point.y - drawing.start.y) / 2;
    }
    renderComplete();
  }

  function endManualElement(event) {
    if (!drawing || drawing.pointerId !== event.pointerId) return;
    const finished = drawing.element;
    drawing = null;
    svg.releasePointerCapture?.(event.pointerId);
    saveHistory();
    setStatus(isEn() ? "Drawing saved in history. You can narrate or undo it." : "Dessin enregistré dans l’historique. Vous pouvez le narrer ou l’annuler.");
    panel.dispatchEvent(new CustomEvent("boarddrawingcomplete", {detail: {elementId: finished.id}}));
  }

  function exportSvg() {
    renderComplete();
    const copy = svg.cloneNode(true);

    copy.querySelectorAll(".board-element").forEach(group => {
      group.style.opacity = "1";
      group.style.transform = "";
      group.style.pointerEvents = "none";
      group.removeAttribute("tabindex");
      group.removeAttribute("role");
      group.classList.remove("is-selected");
      group.querySelectorAll(".board-stroke").forEach(shape => {
        shape.style.strokeDashoffset = "0";
        shape.style.opacity = "1";
      });
    });
    const source = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + new XMLSerializer().serializeToString(copy);
    const blob = new Blob([source], {type: "image/svg+xml;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = (fold(scene.title).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "tableau-pedagogique") + ".svg";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus(isEn() ? "SVG exported with all diagram steps visible." : "SVG exporté avec toutes les étapes du schéma visibles.");
  }

  function openBoard() {
    ensureContext();
    if (typeof adapter.showPanel === "function") adapter.showPanel("interactiveBoard");
    else panel.hidden = false;
    renderScene();
    return true;
  }

  function commandTitle(raw, fallback) {
    const before = cleanText(raw.split(":")[0], 90)
      .replace(/^(?:professeur\s+)?(?:peux[- ]tu\s+|veux[- ]tu\s+)?(?:dessine(?:r)?|trace(?:r)?|cr[eé]e(?:r)?|fais|affiche|montre|draw|create|show)\s+/i, "")
      .replace(/^(?:un|une|le|la|les|a|an|the)\s+/i, "")
      .replace(/^(?:sch[eé]ma|diagramme|cycle|graphique(?:\s+en\s+(?:barres|courbe))?|diagram|chart|graph)(?:\s+(?:avec|sur|de|du|des|about|of|with))?\b/i, "")
      .replace(/\s+(?:sur|dans)\s+(?:le\s+)?tableau.*$/i, "")
      .trim();
    return cleanText(before || fallback, 90);
  }

  function commandPayload(raw) {
    let payload = raw.includes(":") ? raw.slice(raw.indexOf(":") + 1) : raw;
    const withMatch = payload.match(/\b(?:avec|with)\b\s+(.+)$/i);
    if (withMatch) payload = withMatch[1];
    return payload.replace(/\s+(?:sur|dans)\s+(?:le\s+)?tableau.*$/i, "").trim();
  }

  function parseSeries(raw) {
    const payload = commandPayload(raw);
    const labels = [];
    const values = [];
    const named = /([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_' -]{0,36}?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)/g;
    let match;
    while ((match = named.exec(payload)) && labels.length < 8) {
      const label = cleanText(match[1].replace(/^(?:et|and|puis|then)\s+/i, ""), 40);
      if (label && !/^(?:graphique|diagramme|barres|courbe|chart|graph|line|bars)$/i.test(label)) {
        labels.push(label);
        values.push(Number(match[2].replace(",", ".")));
      }
    }
    if (!values.length) {
      (payload.match(/\d+(?:[.,]\d+)?/g) || []).slice(0, 8).forEach(value => values.push(Number(value.replace(",", "."))));
    }
    return {labels, values};
  }

  function parseDiagramLabels(raw) {
    const payload = commandPayload(raw)
      .replace(/^(?:un|une|des|les|the|a|an)\s+/i, "")
      .replace(/^(?:sch[eé]ma|diagramme|cycle|diagram)\s+/i, "");
    return payload.split(/\s*(?:→|->|,|;|\bet\b|\band\b|\bpuis\b|\bthen\b)\s*/i)
      .map(label => cleanText(label.replace(/^(?:l['’]|le\s+|la\s+|les\s+)/i, ""), 50))
      .filter(label => label && !/^(?:schema|schéma|diagramme|cycle|tableau|board)$/i.test(label))
      .slice(0, 6);
  }

  function addTextFromCommand(raw) {
    const match = raw.match(/(?:[eé]cris|write|ajoute(?:r)?\s+(?:le\s+)?texte|add\s+text)\s+(?:sur\s+(?:le\s+)?tableau\s+)?(.+)/i);
    if (!match) return false;
    const value = cleanText(match[1].replace(/\s+(?:sur|dans)\s+(?:le\s+)?tableau.*$/i, ""), 180);
    if (!value) return false;
    openBoard();
    stopNarrationForEdit();
    pushUndo();
    const stepIndex = scene.steps.length;
    const element = makeElement("text", {x: 600, y: 330, label: value, color: ui.color.value, width: Number(ui.width.value) || 4}, stepIndex);
    scene.elements.push(element);
    scene.steps.push({id: "step-" + stepIndex, text: isEn() ? `Read this key idea with me: ${value}.` : `Lisons ensemble cette idée essentielle : ${value}.`, elementIds: [element.id]});
    renderComplete();
    saveHistory();
    void startNarration(stepIndex);
    return true;
  }

  function handleCommand(raw) {
    const original = cleanText(raw, 1000);
    const command = fold(original);
    if (!command) return false;
    const boardWord = /\b(?:tableau|board|dessin|drawing|schema|graphique|diagramme|diagram|cycle|chart|courbe)\b/.test(command);
    const drawCommand = /^(?:professeur\s+)?(?:peux[- ]tu\s+)?(?:dessine|dessiner|trace|tracer|draw)\b/.test(command);
    if (!boardWord && !drawCommand) return false;
    // Une question sur un graphique ou un cycle relève toujours du tuteur.
    if (/^(?:explique|explain|pourquoi|comment|what|why|how|qu['’]est|quel|quelle)\b/.test(command)) return false;

    if (/^(?:(?:ouvre|ouvrir|affiche|montre|show|open)\s+)?(?:le\s+|the\s+)?(?:tableau|tableau interactif|board)(?:\s+interactif)?[.! ]*$/.test(command)) {
      openBoard();
      setStatus(isEn() ? "Board ready for your instructions." : "Tableau prêt pour vos instructions.");
      return true;
    }
    if (/(?:efface|effacer|vide|nettoye|clear|erase).*(?:tableau|board|dessin|drawing)|(?:tableau|board).*(?:efface|clear|erase)/.test(command)) {
      openBoard();
      clearBoard();
      return true;
    }
    if (/(?:annule|undo).*(?:tableau|dessin|board|drawing)|(?:tableau|board).*(?:annule|undo)/.test(command)) {
      openBoard();
      undo();
      return true;
    }
    if (/(?:retabli|restaure|redo).*(?:tableau|dessin|board|drawing)|(?:tableau|board).*(?:retabli|redo)/.test(command)) {
      openBoard();
      redo();
      return true;
    }
    if (/(?:pause|suspend).*(?:tableau|board|narration)/.test(command)) {
      openBoard();
      if (narration.active && !adapter.player?.paused) toggleNarrationPause();
      return true;
    }
    if (/(?:reprend|reprends|resume|continue).*(?:tableau|board|narration)/.test(command)) {
      openBoard();
      toggleNarrationPause();
      return true;
    }
    if (/(?:arrete|stop).*(?:tableau|board|narration)/.test(command)) {
      openBoard();
      adapter.stopSpeaking?.();
      cancelNarration("stopped");
      setStatus(isEn() ? "Board narration stopped." : "Narration du tableau arrêtée.");
      return true;
    }
    if (/(?:rejoue|relis|recommence|replay|repeat).*(?:tableau|board|schema|narration)/.test(command)) {
      openBoard();
      void startNarration(0);
      return true;
    }
    if (/(?:exporte|telecharge|export|download).*(?:tableau|board|svg)/.test(command)) {
      openBoard();
      exportSvg();
      return true;
    }
    if (/(?:historique|history).*(?:tableau|board|schema)|(?:tableau|board).*(?:historique|history)/.test(command)) {
      openBoard();
      byId("boardHistoryDock")?.scrollIntoView({behavior: reducedMotion() ? "auto" : "smooth", block: "nearest"});
      setStatus(isEn() ? "Choose any diagram in history to restore it." : "Choisissez un schéma dans l’historique pour le restaurer.");
      return true;
    }
    if (/(?:ecris|write|ajoute(?:r)?\s+(?:le\s+)?texte|add\s+text)/.test(command) && addTextFromCommand(original)) return true;

    if (/\b(?:graphique|chart|graph|courbe)\b/.test(command)) {
      const kind = /\b(?:courbe|line|lines)\b/.test(command) ? "line" : "bars";
      const series = parseSeries(original);
      if (!series.values.length) {
        openBoard();
        notice(isEn() ? "Give values, for example: bar chart: Reading 40, Practice 70." : "Indiquez des valeurs, par exemple : graphique en barres : Lecture 40, Pratique 70.");
        return true;
      }
      openBoard();
      createTemplate(kind, {...series, title: commandTitle(original, isEn() ? "Learning chart" : "Graphique d’apprentissage")});
      void startNarration(0);
      return true;
    }
    if (/\b(?:schema|diagramme|cycle|diagram)\b/.test(command) || drawCommand) {
      const kind = /\bcycle\b/.test(command) ? "cycle" : "flow";
      const labels = parseDiagramLabels(original);
      openBoard();
      createTemplate(kind, {labels, title: commandTitle(original, isEn() ? "Concept diagram" : "Schéma des notions")});
      void startNarration(0);
      return true;
    }
    openBoard();
    notice(isEn()
      ? "Try: draw a cycle with Read, Practice, Review; or bar chart: Reading 40, Practice 70."
      : "Essayez : dessine un cycle avec Lire, Pratiquer, Réviser ; ou graphique en barres : Lecture 40, Pratique 70.");
    return true;
  }

  function refreshLanguage() {
    localizer.forEach(([element, fr]) => { element.textContent = t(fr, element.dataset.en); });
    renderComplete();
    renderHistory();
    updateNarrationUi();
  }

  function t(fr, en) {
    return isEn() ? en : fr;
  }

  panel.querySelectorAll("[data-board-tool]").forEach(button => {
    button.addEventListener("click", () => setTool(button.dataset.boardTool));
  });
  panel.querySelectorAll("[data-board-template]").forEach(button => {
    button.addEventListener("click", () => {
      openBoard();
      const kind = button.dataset.boardTemplate;
      if (kind === "bars") createTemplate(kind, {labels: isEn() ? ["Reading", "Practice", "Review"] : ["Lecture", "Pratique", "Révision"], values: [45, 70, 90], title: isEn() ? "Learning progress" : "Progression d’apprentissage"});
      else if (kind === "line") createTemplate(kind, {labels: isEn() ? ["Day 1", "Day 2", "Day 3", "Day 4"] : ["Jour 1", "Jour 2", "Jour 3", "Jour 4"], values: [25, 45, 68, 88], title: isEn() ? "Memory trend" : "Progression de la mémoire"});
      else createTemplate(kind, {labels: defaultLabels(kind), title: kind === "cycle" ? (isEn() ? "Active learning cycle" : "Cycle d’apprentissage actif") : (isEn() ? "Local AI learning flow" : "Parcours d’apprentissage IA local")});
    });
  });

  ui.commandForm.addEventListener("submit", event => {
    event.preventDefault();
    const value = ui.command.value.trim();
    if (!value) return;
    if (handleCommand(value)) ui.command.value = "";
  });
  ui.title.addEventListener("change", () => {
    const next = cleanText(ui.title.value, 90) || (isEn() ? "Learning board" : "Tableau pédagogique");
    if (next === scene.title) return;
    pushUndo();
    scene.title = next;
    saveHistory();
    renderComplete();
  });
  ui.undo.addEventListener("click", undo);
  ui.redo.addEventListener("click", redo);
  byId("boardClear").addEventListener("click", clearBoard);
  byId("boardExport").addEventListener("click", exportSvg);
  byId("boardSave").addEventListener("click", () => {
    saveHistory();
    setStatus(isEn() ? "Current diagram saved at the top of history." : "Schéma actuel enregistré en tête de l’historique.");
  });
  ui.play.addEventListener("click", () => void startNarration(0));
  ui.pause.addEventListener("click", toggleNarrationPause);
  ui.stop.addEventListener("click", () => {
    externalNarration = null;
    coursePlayback?.abort();
    adapter.stopSpeaking?.();
    cancelNarration("stopped");
    setStatus(isEn() ? "Voice and drawing stopped." : "Voix et dessin arrêtés.");
  });
  ui.deleteSelection.addEventListener("click", () => deleteElement(selectedId));
  ui.explain.addEventListener("click", () => {
    const element = scene.elements.find(item => item.id === selectedId);
    if (element) void startNarration(element.step);
  });

  svg.addEventListener("pointerdown", beginManualElement);
  svg.addEventListener("pointermove", moveManualElement);
  svg.addEventListener("pointerup", endManualElement);
  svg.addEventListener("pointercancel", endManualElement);
  svg.addEventListener("lostpointercapture", endManualElement);

  document.addEventListener("keydown", event => {
    if (panel.hidden || panel.classList.contains("is-guided-board")) return;
    const tag = event.target?.tagName?.toLowerCase();
    const editing = ["input", "textarea", "select"].includes(tag) || event.target?.isContentEditable;
    if ((event.ctrlKey || event.metaKey) && !editing && event.key.toLowerCase() === "z") {
      event.preventDefault();
      if (event.shiftKey) redo();
      else undo();
    } else if ((event.ctrlKey || event.metaKey) && !editing && event.key.toLowerCase() === "y") {
      event.preventDefault();
      redo();
    } else if (!editing && (event.key === "Delete" || event.key === "Backspace") && selectedId) {
      event.preventDefault();
      deleteElement(selectedId);
    }
  });
  byId("language")?.addEventListener("change", refreshLanguage);

  function configure(options = {}) {
    adapter = {...adapter, ...options};
    bindSpeechPlayer(adapter.player);
    ensureContext();
    refreshLanguage();
  }

  localizer = [...panel.querySelectorAll("[data-en]")].map(element => [element, element.textContent]);
  ensureContext();
  setTool("pen");
  updateNarrationUi();

  // Round 10: never cut a word on a card ("solution de ges").
  function wordSafe(text, max) {
    const clean = text.trim();
    if (clean.length <= max) return clean;
    const cut = clean.slice(0, max).replace(/\s+\S*$/, "").replace(/[\s,;:.!?'’-]+$/, "");
    return (cut || clean.slice(0, max - 1)) + "…";
  }

  // Agent 3 (VPB v1): one slide per spoken segment, from the server's illustration built only
  // from the segment's own words. Consecutive role segments add their cards to the same
  // slide (who manages what, side by side). No arrow except cited steps.
  let slideKind = "";
  function slideIcon(text, fallback = "") {
    return lessonPictogram(text, fallback) || fallback || "";
  }
  // ── Deck mode (video 9): a slide that builds up like a PowerPoint. Every spoken sentence
  // adds its block (server: illustration_plan.board_blocks, words copied from the course);
  // earlier blocks stay, the newest is highlighted, a full slide continues on the next one.
  let deck = null;
  let deckTimers = [];
  let deckTitle = "";
  let sentenceDeck = null;
  const DECK = {W: 1200, H: 675, M: 48, TOP: 92, BOTTOM: 655, GAP: 14};
  // A tablet held upright: a narrower slide, so its text is larger, drawn from the top of the
  // board; the professor's window then stands in the free space below it.
  const upright = window.matchMedia("(pointer: coarse) and (min-width: 600px) and (orientation: portrait)");
  function fitDeckFrame(narrowest = 1200) {
    // width the board really has at 675 high, up to a readable line length
    const box = svg.getBoundingClientRect();
    svg.setAttribute("preserveAspectRatio", upright.matches ? "xMidYMin meet" : "xMidYMid meet");
    const aspect = box.width > 0 && box.height > 0 ? box.width / box.height : 16 / 9;
    DECK.W = Math.round(Math.min(3200, Math.max(narrowest, 675 * aspect)));  // Agent 4: no dark band at the sides
    if (scene) { scene.deckFrame = true; scene.frameWidth = DECK.W; }
    if (DECK.W !== frameWidth) setFrameWidth(DECK.W);
    // Owner video 13: the teacher's picture sits over the right of the board; keep text clear of it.
    DECK.R = 0;
    const dock = document.getElementById("professorAvatarDock");
    const d = dock && !dock.hidden ? dock.getBoundingClientRect() : null;
    const drawnBottom = upright.matches ? Math.min(box.bottom, box.top + 675 * box.width / DECK.W) : box.bottom;
    if (d && box.width > 0 && d.width > 0 && d.left < box.right && d.right > box.left && d.top < drawnBottom && d.bottom > box.top) {
      DECK.R = Math.min(DECK.W * 0.3, Math.max(0, (box.right - d.left) * DECK.W / box.width + 12 - DECK.M));
    }
  }
  function deckTextWidth() { return Math.min(DECK.W - 2 * DECK.M - (DECK.R || 0), 1800); }
  const INK = "#0f172a", SOFT = "#cbd5e1";
  const RELATION_ROW_HEIGHT = 164;
  function flushDeckTimers() { deckTimers.forEach(clearTimeout); deckTimers = []; }
  function blockHeight(block, w) {
    const inner = w - 40;
    const lines = (t, size) => slideLines(t, inner, size) * size * 1.25;
    switch (block.kind) {
      case "relations": return block.relations.length * RELATION_ROW_HEIGHT;
      case "sentence": return Math.max(60, slideLines(block.sentence, w - 94, 22) * 27.5 + 20);
      case "concepts": return Math.max(...block.columns.map(column => conceptColumn(column, block.columns.length, w).h));
      case "question": return slideCardHeight({label: "Question", body: block.sentence, w, size: 24, pictogram: "x"});
      case "definition": return 64 + 18 + lines(block.sentence, 23) + 18;
      case "role": return slideCardHeight({label: block.label, body: block.detail, note: block.exclusion || "", w, size: 21, pictogram: "person"});
      case "pros": case "cons": {
        const items = block.items?.length ? block.items : [block.sentence];
        return 64 + 14 + items.reduce((h, i) => h + slideLines("✓ " + i, inner, 21) * 26.25 + 6, 0) + 12;
      }
      case "list": case "states": {
        const items = block.items || [], cols = Math.min(3, items.length || 1), rows = Math.ceil(items.length / cols);
        const tileW = (w - (cols - 1) * 12) / cols;
        const tileH = Math.max(...items.map(i => slideCardHeight({label: i, w: tileW, pictogram: "x"})), 64);
        return (block.title ? lines(block.title, 22) + 10 : 0) + rows * (tileH + 10);
      }
      case "contrast": {
        const cw = (w - 70) / 2;
        return Math.max(...(block.sides || []).map(side => slideCardHeight({label: "x", body: side, w: cw, size: 21, pictogram: "x"})));
      }
      case "steps": {
        const n = block.steps.length, cw = (w - (n - 1) * 34) / n;
        return Math.max(...block.steps.map(t => slideCardHeight({label: "1", body: t, w: cw, size: 19})));
      }
      case "example": {
        const parts = block.scenario || [block.sentence];
        if (parts.length < 2) return slideCardHeight({label: "Exemple", body: block.sentence, w, size: 21, pictogram: "x"});
        const n = parts.length, cw = (w - (n - 1) * 30) / n;
        return 64 + Math.max(...parts.map(t => slideLines(t, cw - 24, 18) * 22.5)) + 40;
      }
      default: return lines(block.sentence || "", 22) + 20;
    }
  }
  // A notion with its abbreviation: drawing, short name, full name, then what the course says of it.
  function conceptColumn(column, count, w) {
    const cw = count > 1 ? (w - 30) / 2 : w;
    const above = cw < 560;  // narrow window: the drawing goes above the words
    const pic = above ? {w: 150, h: 130} : {w: 150, h: 190};
    const tx = above ? 20 : 20 + pic.w + 20, tw = cw - tx - 20;
    const rows = [
      {label: column.other ? `${column.short} (${column.other})` : column.short, size: 34, width: 6, name: true},
      {label: column.term, size: 22, width: 6},
      {label: column.body, size: 20, width: 3},
      ...column.more.map(item => ({label: item.text, size: 20, width: 3, order: item.order, bar: true})),
    ];
    let y = above ? pic.h + 30 : 18;
    rows.forEach(row => { row.y = y; row.h = slideLines(row.label, tw, row.size) * row.size * 1.25; y += row.h + (row.name ? 4 : 12); });
    return {cw, pic, tx, tw, rows, above, h: Math.max(y + 8, pic.h + 36)};
  }
  function drawBlock(block, x, y, w, step, active) {
    const color = active ? "#2563eb" : SOFT;
    const els = [];
    const add = (type, values) => { const el = makeElement(type, {color, ...values}, step); els.push(el); return el; };
    const h = blockHeight(block, w);
    switch (block.kind) {
      case "concepts": {
        block.columns.forEach((column, i) => {
          const box = conceptColumn(column, block.columns.length, w);
          const cx = x + i * (box.cw + 30), ink = i ? "#c2410c" : "#1d4ed8";
          const spoken = active && (column.order === block.now || column.more.some(item => item.order === block.now));
          add("slide-card", {x: cx, y, w: box.cw, h, label: "", body: "", color: spoken ? ink : "#94a3b8"});
          add("concept-drawing", {x: box.above ? cx + (box.cw - box.pic.w) / 2 : cx + 20, y: y + 18, w: box.pic.w, h: box.pic.h,
            design: column.drawing, pictogram: slideIcon(column.term + " " + column.body, "network"), color: ink});
          box.rows.forEach(row => add("slide-text", {x: cx + box.tx, y: y + row.y, w: box.tw, label: row.label, size: row.size,
            width: row.bar && row.order === block.now && active ? 5 : row.width, color: INK}));
        });
        break;
      }
      case "relations": {
        const nodeWidth = w * 0.29;
        const targetX = x + w - nodeWidth;
        const linkX = x + nodeWidth + 15;
        block.relations.forEach((relation, i) => {
          const top = y + i * RELATION_ROW_HEIGHT;
          const nodeY = top + 62;
          const middle = nodeY + 48;
          const node = (left, label, icon) => {
            const inset = icon ? 56 : 17;
            const labelWidth = nodeWidth - inset - 14;
            const labelHeight = slideLines(label, labelWidth, 20) * 25;
            add("slide-card", {x: left, y: nodeY, w: nodeWidth, h: 96,
              pictogram: icon, color: "#0891b2"});
            add("slide-text", {x: left + inset, y: middle - labelHeight / 2, w: labelWidth,
              label, size: 20, width: 6, color: INK});
          };
          node(x, relation.source, relation.source_icon);
          node(targetX, relation.target, relation.target_icon);
          // The words sit just above their arrow; a long clause gets smaller, never onto the line.
          const linkWidth = targetX - linkX - 12;
          const size = slideLines(relation.action, linkWidth, 20) > 3 ? 17 : 20;
          const wordsHeight = slideLines(relation.action, linkWidth, size) * size * 1.25;
          add("slide-text", {x: linkX, y: Math.max(top, middle - 14 - wordsHeight), w: linkWidth,
            label: relation.action, size, width: 6, color: INK});
          add("arrow", {d: `M ${linkX} ${middle} L ${targetX - 10} ${middle}`, width: 5, color: "#0891b2"});
        });
        break;
      }
      case "sentence": {
        const icon = block.subject ? block.subject.icon : slideIcon(block.sentence, "idea");
        add("slide-card", {x, y, w, h, label: "", body: "", pictogram: icon, color: active ? "#2563eb" : "#94a3b8"});
        const textH = slideLines(block.sentence, w - 94, 22) * 27.5;
        add("slide-text", {x: x + 76, y: y + (h - textH) / 2 + 3, w: w - 94, label: block.sentence, size: 22, color: INK, width: active ? 5 : 3});
        break;
      }
      case "question":
        add("slide-card", {x, y, w, h, label: isEn() ? "Question for you" : "Question pour toi", body: block.sentence, size: 24, pictogram: "person", color: active ? "#db2777" : SOFT});
        break;
      case "definition":
        add("slide-card", {x, y, w, h, label: block.term, body: block.sentence, size: 23, pictogram: slideIcon(block.term + " " + block.sentence, "network"), color: active ? "#7c3aed" : SOFT});
        break;
      case "role":
        add("slide-card", {x, y, w, h, label: block.label, body: block.detail, note: block.exclusion || "", size: 21, pictogram: "person", color: active ? "#2563eb" : SOFT});
        break;
      case "pros": case "cons": {
        const good = block.kind === "pros", items = block.items?.length ? block.items : [block.sentence];
        add("slide-card", {x, y, w, h, label: block.label, pictogram: good ? "shield" : "", color: active ? (good ? "#16a34a" : "#dc2626") : SOFT});
        let iy = y + 64 + 14;
        items.forEach(item => {
          add("slide-text", {x: x + 20, y: iy, w: w - 40, label: (good ? "✓ " : "✕ ") + item, size: 21, color: good ? "#166534" : "#991b1b", width: 4});
          iy += slideLines((good ? "✓ " : "✕ ") + item, w - 40, 21) * 26.25 + 6;
        });
        break;
      }
      case "list": case "states": {
        let iy = y;
        if (block.title) { add("slide-text", {x, y: iy, w, label: block.title, size: 22, color: INK, width: 6}); iy += slideLines(block.title, w - 40, 22) * 27.5 + 10; }
        const items = block.items || [], cols = Math.min(3, items.length || 1), tileW = (w - (cols - 1) * 12) / cols;
        const tileH = Math.max(...items.map(i => slideCardHeight({label: i, w: tileW, pictogram: "x"})), 64);
        const palette = ["#16a34a", "#dc2626", "#64748b", "#2563eb", "#9333ea", "#ea580c"];
        items.forEach((item, i) => add("slide-card", {x: x + (i % cols) * (tileW + 12), y: iy + Math.floor(i / cols) * (tileH + 10), w: tileW, h: tileH,
          label: item, pictogram: block.kind === "states" ? "shield" : (slideIcon(item) || "network"),
          color: active ? (block.kind === "states" ? palette[i % 6] : "#0891b2") : SOFT}));
        break;
      }
      case "contrast": {
        const cw = (w - 70) / 2;
        (block.sides || []).slice(0, 2).forEach((side, i) => add("slide-card", {x: x + i * (cw + 70), y, w: cw, h,
          label: block.heads?.[i] || (i === 0 ? (isEn() ? "On one side" : "D’un côté") : block.marker), body: side, size: 21,
          pictogram: slideIcon(side) || (i === 0 ? "network" : "shield"), color: active ? (i === 0 ? "#2563eb" : "#ea580c") : SOFT}));
        add("slide-text", {x: x + cw + 20, y: y + h / 2 - 28, w: 40, label: "≠", size: 44, color: "#64748b", width: 6});
        break;
      }
      case "steps": {
        const n = block.steps.length, gap = 34, cw = (w - (n - 1) * gap) / n;
        block.steps.forEach((step, i) => {
          const sx = x + i * (cw + gap);
          add("slide-card", {x: sx, y, w: cw, h, label: String(i + 1), body: step, size: 19, pictogram: slideIcon(step), color: active ? "#2563eb" : SOFT});
          if (i > 0) els.push(makeElement("arrow", {d: `M ${sx - gap + 4} ${y + h / 2} L ${sx - 6} ${y + h / 2}`, color: active ? "#2563eb" : "#94a3b8", width: 4}, step));
        });
        break;
      }
      case "example": {
        const parts = block.scenario || [block.sentence];
        const label = isEn() ? "Example from the course" : "Exemple du cours";
        if (parts.length < 2) { add("slide-card", {x, y, w, h, label, body: block.sentence, size: 21, pictogram: "building", color: active ? "#d97706" : SOFT}); break; }
        add("slide-card", {x, y, w, h, label, pictogram: "building", color: active ? "#d97706" : SOFT});
        const n = parts.length, gap = 30, cw = (w - 24 - (n - 1) * gap) / n;
        parts.forEach((part, i) => {
          const px = x + 12 + i * (cw + gap);
          add("slide-text", {x: px + 12, y: y + 76, w: cw - 24, label: part, size: 18, color: INK, width: 3});
          if (i > 0) els.push(makeElement("arrow", {d: `M ${px - gap + 2} ${y + 70} L ${px - 4} ${y + 70}`, color: active ? "#d97706" : "#94a3b8", width: 3}, step));
        });
        break;
      }
      default:
        add("slide-text", {x, y, w, label: block.sentence || "", size: 22, color: INK, width: 3});
    }
    return {els, h};
  }
  function sizeDeck(blocks) {
    // Beside a picture the drawing is narrower: a narrower slide keeps its text large, as long
    // as everything still fits in its height. Returns the height the blocks need.
    const beside = sentenceDeck && document.getElementById("boardNarrationFigure")?.hidden === false;
    const used = () => {
      const room = deckTextWidth();
      return blocks.reduce((sum, block) => sum + blockHeight(block, room) + DECK.GAP, DECK.TOP);
    };
    fitDeckFrame(upright.matches ? 900 : beside ? 1000 : 1200);
    let height = used();
    if (DECK.W < 1200 && height > DECK.BOTTOM) { fitDeckFrame(); height = used(); }
    return height;
  }
  // Owner videos 9 and 29 Dec: the slide builds up while the teacher speaks. The sentences
  // already explained stay, the current one is highlighted, a full slide continues on the next.
  const DRAWN_KINDS = new Set(["concept", "concepts", "relations", "contrast", "steps", "states"]);
  const rowIsDrawn = row => Boolean(row?.relations?.length || DRAWN_KINDS.has(row?.block?.kind));
  // Owner 30 Dec: a course drawing takes the whole board, without a photograph beside it.
  const slideIsDrawn = () => rowIsDrawn(sentenceDeck?.rows[sentenceDeck.index])
    || Boolean(deck?.blocks.some(block => DRAWN_KINDS.has(block.kind)));
  const PRONOUN = /^(?:elles?|ils?|cette méthode|it|they|this method)\s/i;
  function belongsTo(column, text, last) {
    const says = name => name && new RegExp(`(^|[^\\p{L}\\p{N}])${name}(?![\\p{L}\\p{N}])`, "u").test(text);
    return PRONOUN.test(text) ? last : says(column.short) || says(column.other) || fold(text).includes(fold(column.term));
  }
  // GPM then GAM: the two notions stand side by side, and what is said next of one goes under it.
  function placeOnConcepts(block, order, earlier) {
    const at = earlier.findLastIndex(item => item.kind === "concepts");
    const host = at >= 0 ? earlier[at] : null;
    let next = null;
    if (block.kind === "concept") {
      const column = {short: block.short, other: block.other, term: block.term, body: block.body, drawing: block.drawing, order, more: []};
      if (host && host.columns.length < 2 && host.columns[0].short !== column.short) {
        next = {...host, columns: [...host.columns, column], now: order};
      } else {
        const own = {kind: "concepts", columns: [column], now: order, step: block.step, order, visible: true};
        const all = [...earlier, own];
        const fits = sizeDeck(all) <= DECK.BOTTOM;
        if (!fits && earlier.length) deck.part += 1;
        deck.blocks = fits ? all : [own];
        return true;
      }
    } else if (host && at === earlier.length - 1 && !DRAWN_KINDS.has(block.kind)) {
      const text = block.sentence || "";
      const owners = host.columns.filter((column, i) => belongsTo(column, text, i === host.columns.length - 1));
      if (owners.length !== 1) return false;
      next = {...host, now: order, columns: host.columns.map(column => column === owners[0]
        ? {...column, more: [...column.more, {text, order}]} : column)};
    }
    if (!next) return false;
    const all = earlier.map(item => item === host ? next : item);
    if (sizeDeck(all) <= DECK.BOTTOM) { deck.blocks = all; return true; }
    if (sizeDeck([next]) <= DECK.BOTTOM) { deck.part += 1; deck.blocks = [next]; return true; }
    return false;
  }
  function showSpokenBlock(block, order) {
    const earlier = deck.blocks.filter(item => Number.isFinite(item.order) && item.order < order)
      .map(item => item.kind !== "concepts" ? item : {...item, columns: item.columns.filter(column => column.order < order)
        .map(column => ({...column, more: column.more.filter(note => note.order < order)}))});
    if (placeOnConcepts(block, order, earlier)) return;
    if (block.kind === "concept") {
      const {order: _order, ...single} = block;
      block = {kind: "concepts", step: single.step, now: order, columns: [{...single, order, more: []}]};
    }
    const current = {...block, order, visible: true};
    if (earlier.length && sizeDeck([...earlier, current]) > DECK.BOTTOM) {
      deck.part += 1;
      deck.blocks = [current];
    } else {
      deck.blocks = [...earlier, current];
    }
  }
  function renderDeck() {
    while (sizeDeck(deck.blocks) > DECK.BOTTOM && deck.spoken && deck.blocks.length > 1) deck.blocks.shift();
    const els = [];
    const w = deckTextWidth();  // readable line length, clear of the avatar
    const heading = deck.title + (deck.part > 1 ? (isEn() ? " (continued)" : " (suite)") : "");
    let size = 28;
    while (size > 18 && slideLines(heading, w, size) > 1) size -= 2;  // one line, above its underline
    els.push(makeElement("slide-text", {x: DECK.M, y: 26, w, label: heading, size, width: 6, color: INK}, deck.firstStep));
    els.push(makeElement("line-path", {d: `M ${DECK.M} 74 L ${DECK.M + 220} 74`, color: "#34d399", width: 5}, deck.firstStep));
    let y = DECK.TOP;
    const shown = deck.blocks.filter(b => b.visible);
    shown.forEach((block, i) => {
      const {els: be, h} = drawBlock(block, DECK.M, y, w, block.step, i === shown.length - 1);
      els.push(...be);
      y += h + DECK.GAP;
    });
    scene.elements = els;
    renderScene();
  }
  let deckResize = 0;
  const redrawDeckSoon = () => {
    clearTimeout(deckResize);
    deckResize = setTimeout(() => {
      if (!deck || !scene?.deckFrame) return;
      renderDeck();
      if (sentenceDeck) applyProgress(sentenceDeck.step, 1);
    }, 150);
  };
  window.addEventListener("resize", redrawDeckSoon);
  panel.addEventListener("board-teacher-moved", redrawDeckSoon);
  function deckUsedHeight(extra = []) {
    fitDeckFrame();
    const w = deckTextWidth();  // readable line length, clear of the avatar
    return [...deck.blocks, ...extra].reduce((h, b) => h + blockHeight(b, w) + DECK.GAP, DECK.TOP);
  }
  function appendDeckStep({text = "", blocks = []} = {}) {
    if (!scene || !Array.isArray(scene.steps)) scene = emptyScene("");
    flushDeckTimers();
    if (deck) deck.blocks.forEach(b => { b.visible = true; });
    const stepIndex = scene.steps.length;
    scene.steps.push({text: String(text || "").trim() || "…"});
    scene.kind = "lesson-slides";
    const incoming = blocks.map(b => ({...b, step: stepIndex, visible: false}));
    if (!deck || deckUsedHeight(incoming) > DECK.BOTTOM) {
      const part = deck ? deck.part + 1 : 1;
      deck = {title: deckTitle || (isEn() ? "Lesson" : "Leçon"), blocks: [], part, firstStep: stepIndex};
    }
    // a single segment taller than a slide: keep what fits, the rest goes on the next slide
    const fits = [];
    for (const block of incoming) {
      if (deck.blocks.length + fits.length && deckUsedHeight([...fits, block]) > DECK.BOTTOM) break;
      fits.push(block);
    }
    const overflow = incoming.slice(fits.length);
    deck.blocks.push(...fits);
    // reveal sentence by sentence at speaking pace (about 15 characters per second)
    let delay = 0;
    fits.forEach(block => {
      const reveal = () => { block.visible = true; renderDeck(); applyProgress(stepIndex, 1); };
      if (delay === 0) reveal(); else deckTimers.push(setTimeout(reveal, delay));
      const chars = JSON.stringify(block).length * 0.6;
      delay += Math.min(9000, Math.max(1500, chars / 15 * 1000));
    });
    if (overflow.length) deckTimers.push(setTimeout(() => {
      deck = {title: deck.title, blocks: overflow.map(b => ({...b, visible: true})), part: deck.part + 1, firstStep: stepIndex};
      renderDeck(); applyProgress(stepIndex, 1);
    }, delay));
    renderDeck();
    applyProgress(stepIndex, 1);
    return stepIndex;
  }

  function appendSentenceDeck(text, rows) {
    const transcript = ensureSpokenTranscript();
    if (sentenceDeck) {
      const recap = document.createElement("details");
      const title = document.createElement("summary");
      recap.append(title);
      title.textContent = sentenceDeck.rows.at(-1).text;
      sentenceDeck.rows.slice(0, -1).forEach(row => {
        const paragraph = document.createElement("p");
        paragraph.textContent = row.text;
        recap.append(paragraph);
      });
      transcript.history.append(recap);
    }
    flushDeckTimers();
    const step = scene.steps.length;
    scene.steps.push({text});
    scene.kind = "lesson-slides";
    if (!deck?.spoken) deck = {title: deckTitle, blocks: [], part: 1, firstStep: step, spoken: true};
    sentenceDeck = {rows, step, index: -1, word: -1, relationCount: -1};
    setSentencePlayback(step, 0);
    return step;
  }

  function ensureSpokenTranscript() {
    let host = document.getElementById("boardSpokenTranscript");
    if (!host) {
      host = document.createElement("div");
      host.id = "boardSpokenTranscript";
      const active = document.createElement("p");
      active.className = "board-spoken-current";
      // One strip of a fixed height, scrolled to what was said last: the drawing never moves.
      const strip = document.createElement("div");
      strip.className = "board-spoken-history";
      strip.append(document.createElement("div"), document.createElement("div"));
      host.append(active, strip);
      ui.caption?.after(host);
    }
    const strip = host.lastElementChild;
    return {active: host.firstElementChild, strip, history: strip.firstElementChild, earlier: strip.lastElementChild};
  }

  // The picture of the course passage being taught, beside the verified drawing. Without a
  // picture for this passage the drawing keeps the whole board.
  function redrawBesidePicture() {
    // The drawing got narrower or wider: draw it again for its new size, or its text shrinks.
    if (!deck || !sentenceDeck || !scene?.deckFrame) return;
    renderDeck();
    applyProgress(sentenceDeck.step, 1);
  }
  let pictureHeld = false;
  function showSentencePicture(row) {
    const figure = document.getElementById("boardNarrationFigure");
    const image = document.getElementById("boardNarrationFigureImage");
    if (!figure || !image) return;
    if (row && slideIsDrawn()) row = null;
    const url = row?.image_url || "";
    // An example illustrates the idea just explained: it keeps that idea's picture.
    if (row && !url && row.block?.kind === "example" && !figure.hidden) return;
    // One short sentence without its own picture (3 or 4 seconds) does not make the board jump
    // to full width and back; a longer one, or a second one, does remove the picture.
    if (row && !url && !figure.hidden && row.word_count <= 12 && !pictureHeld) { pictureHeld = true; return; }
    pictureHeld = false;
    if (url && image.getAttribute("src") === url) return;
    if (!url) {
      const wasShown = !figure.hidden;
      figure.hidden = true;
      figure.classList.remove("is-lesson-picture");
      image.removeAttribute("src");
      if (wasShown) redrawBesidePicture();
      return;
    }
    const english = document.documentElement.lang === "en";
    const loader = new Image();
    loader.onload = () => {
      // A slower picture never replaces the one of the sentence being spoken now.
      if (sentenceDeck?.rows[sentenceDeck.index]?.image_url !== url || slideIsDrawn()) return;
      image.src = url;
      image.alt = english ? "Generated illustration of this passage" : "Illustration générée pour ce passage";
      const caption = document.getElementById("boardNarrationFigureCaption");
      if (caption) caption.textContent = english
        ? `Illustration · course page ${row.page}` : `Illustration · page ${row.page} du cours`;
      figure.classList.add("is-lesson-picture");
      const wasHidden = figure.hidden;
      figure.hidden = false;
      if (wasHidden) redrawBesidePicture();
    };
    loader.onerror = () => {
      if (sentenceDeck?.rows[sentenceDeck.index]?.image_url === url) showSentencePicture(null);
    };
    loader.src = url;
  }

  // Pictures finished while the lesson is already playing.
  function refreshSentencePicture() {
    const row = sentenceDeck?.rows[sentenceDeck.index];
    if (row?.image_url) showSentencePicture(row);
  }

  function setSentencePlayback(step, word) {
    const current = sentenceDeck;
    if (!current || !deck || current.step !== step || current.word === word) return;
    const transcript = ensureSpokenTranscript();
    let idx = current.rows.findIndex(row => word < row.first_word + row.word_count);
    if (idx < 0) idx = current.rows.length - 1;
    const row = current.rows[idx];
    const activeWord = word - row.first_word;
    const sentenceChanged = current.index !== idx;
    const relations = (row.relations || []).filter(relation => relation.word <= activeWord);
    if (sentenceChanged) {
      current.index = idx;
      transcript.earlier.replaceChildren(...current.rows.slice(0, idx).map(entry => {
        const note = document.createElement("p");
        note.textContent = entry.text;
        return note;
      }));
      transcript.strip.scrollTop = transcript.strip.scrollHeight;
      transcript.active.scrollTop = 0;
      const pieces = row.text.match(/\s+|\S+/g) || [];
      transcript.active.replaceChildren(...pieces.map(piece => {
        if (/^\s+$/.test(piece)) return document.createTextNode(piece);
        const span = document.createElement("span");
        span.textContent = piece;
        return span;
      }));
      if (rowIsDrawn(row)) showSentencePicture(null);
    }
    if (sentenceChanged || current.relationCount !== relations.length) {
      const shown = row.relations?.length && row.block?.kind !== "concept"
        // Until the first relation is spoken the board shows the sentence, never an empty canvas.
        ? (relations.length ? {kind: "relations", relations}
          : {kind: "sentence", sentence: row.text, subject: row.subject})
        : row.block && row.block.kind !== "sentence"
          ? row.block
          : {kind: "sentence", sentence: row.text, subject: row.subject};
      showSpokenBlock({...shown, step}, step * 1000 + idx);
      if (sentenceChanged) showSentencePicture(row);
      current.relationCount = relations.length;
      renderDeck();
      applyProgress(step, 1);
    }
    current.word = word;
    // French puts a space before "?" and ":": a mark alone is not a word, its word stays lit.
    const spans = Array.from(transcript.active.children);
    let lit = activeWord;
    while (lit > 0 && spans[lit] && !/[\p{L}\p{N}]/u.test(spans[lit].textContent)) lit -= 1;
    spans.forEach((span, i) => span.classList.toggle("is-current", i === lit));
    const wordElement = spans[lit];
    if (wordElement) {
      const top = wordElement.getBoundingClientRect().top - transcript.active.getBoundingClientRect().top;
      if (top < 0 || top + wordElement.offsetHeight > transcript.active.clientHeight) {
        transcript.active.scrollTop += top - 8;
      }
    }
  }

  // Chapter concept map (end of chapter): notions said in the chapter; a link only where one
  // course sentence names both, and that sentence is written, numbered, beside the map.
  let lastConceptMap = null;
  function renderConceptMap(map, step) {
    const nodes = map.nodes.slice(0, 6), links = map.links.slice(0, 6);
    const els = [];
    const add = (type, values) => { const el = makeElement(type, {color: "#2563eb", ...values}, step); els.push(el); return el; };
    add("slide-text", {x: DECK.M, y: 26, w: 1100, label: isEn() ? "Concept map of the chapter" : "Carte des notions du chapitre", size: 28, width: 6, color: INK});
    add("line-path", {d: `M ${DECK.M} 74 L ${DECK.M + 220} 74`, color: "#34d399", width: 5});
    const cx = 300, cy = 370, r = nodes.length > 2 ? 190 : 150, nw = 250, nh = 64;
    const pos = {};
    nodes.forEach((name, i) => {
      const a = -Math.PI / 2 + i * 2 * Math.PI / nodes.length;
      pos[name] = {x: cx + r * Math.cos(a), y: cy + r * Math.sin(a)};
    });
    const palette = ["#2563eb", "#7c3aed", "#0891b2", "#d97706", "#16a34a", "#db2777"];
    links.forEach((link, i) => {
      const a = pos[link.a], b = pos[link.b];
      if (!a || !b) return;
      add("line-path", {d: `M ${a.x} ${a.y} L ${b.x} ${b.y}`, color: "#94a3b8", width: 3});
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      add("ellipse", {x: mx, y: my, w: 17, h: 17, color: "#334155", width: 3});
      add("slide-text", {x: mx - 6, y: my - 11, w: 30, label: String(i + 1), size: 18, width: 6, color: "#334155"});
    });
    nodes.forEach((name, i) => {
      const h = Math.max(nh, slideCardHeight({label: name, w: nw, pictogram: "x"}) - 18);
      add("slide-card", {x: pos[name].x - nw / 2, y: pos[name].y - h / 2, w: nw, h,
        label: name, pictogram: slideIcon(name, "network"), color: palette[i % palette.length]});
    });
    let y = 100;
    const lx = 600, lw = 552;
    links.forEach((link, i) => {
      const label = `${i + 1}. ${link.sentence}`;
      const lines = slideLines(label, lw, 18);
      if (y + lines * 22.5 > DECK.BOTTOM) return;
      add("slide-text", {x: lx, y, w: lw, label, size: 18, color: INK, width: 3});
      y += lines * 22.5 + 12;
    });
    scene.elements = els;
    renderScene();
  }
  function showConceptMap() {
    const map = lastConceptMap;
    if (!map || (map.nodes || []).length < 3 || (map.links || []).length < 2 || !scene) return false;
    // The map sums up the whole chapter: the last sentence's picture has nothing to do with it.
    deck = null;
    sentenceDeck = null;
    showSentencePicture(null);
    const step = scene.steps.length;
    scene.steps.push({text: isEn() ? "Concept map of the chapter" : "Carte des notions du chapitre"});
    scene.deckFrame = false;  // the map is drawn for 1200 x 675
    renderConceptMap(map, step);
    applyProgress(step, 1);
    return true;
  }

  function appendIllustratedStep({text = "", illustration = null, blocks = null, sentences = null, conceptMap = null, accent = "#2563eb"} = {}) {
    if (conceptMap && Array.isArray(conceptMap.nodes)) lastConceptMap = conceptMap;
    if (Array.isArray(sentences) && sentences.length) return appendSentenceDeck(text, sentences);
    if (Array.isArray(blocks) && blocks.length) return appendDeckStep({text, blocks});
    if (scene) scene.deckFrame = false;
    if (!illustration || !illustration.kind) return appendNarrationStep({text, label: "", detail: text, accent});
    if (!scene || !Array.isArray(scene.steps)) scene = emptyScene("");
    const stepIndex = scene.steps.length;
    scene.steps.push({text: String(text || "").trim() || "…"});
    scene.kind = "lesson-slides";
    const ill = illustration;
    const keepRoles = ill.kind === "role" && slideKind === "role"
      && scene.elements.filter(e => e.type === "slide-card").length + (ill.cards || []).length <= 4;
    if (!keepRoles) scene.elements = [];
    slideKind = ill.kind;
    const add = (type, values) => { const el = makeElement(type, {color: accent, ...values}, stepIndex); scene.elements.push(el); return el; };
    const W = 1200, M = 60;
    if (ill.kind === "role") {
      if (!keepRoles) add("slide-text", {x: M, y: 34, w: W - 2 * M, label: isEn() ? "Who manages what" : "Qui gère quoi", size: 32, width: 6, color: "#0f172a"});
      const cards = [...scene.elements.filter(e => e.type === "slide-card"), ...(ill.cards || []).map(card => ({card}))];
      scene.elements = scene.elements.filter(e => e.type !== "slide-card");
      const n = Math.min(4, cards.length), gap = 22, cw = (W - 2 * M - gap * (n - 1)) / n, size = n > 2 ? 19 : 22;
      const all = cards.slice(0, 4).map(entry => ({step: entry.card ? stepIndex : entry.step, values: entry.card
        ? {label: entry.card.label, body: entry.card.detail, note: entry.card.exclusion || "", pictogram: "person"}
        : {label: entry.label, body: entry.body, note: entry.note, pictogram: entry.pictogram}}));
      const h = Math.min(540, Math.max(...all.map(e => slideCardHeight({...e.values, w: cw, size}))));
      all.forEach((e, i) => scene.elements.push(makeElement("slide-card",
        {color: accent, x: M + i * (cw + gap), y: 110, w: cw, h, size, ...e.values}, e.step)));
    } else if (ill.kind === "definition") {
      add("slide-text", {x: M, y: 34, w: W - 2 * M, label: ill.term + (ill.acronym ? ` (${ill.acronym})` : ""), size: 36, width: 6, color: "#0f172a"});
      const def = {label: isEn() ? "Definition from the course" : "Définition du cours", body: ill.sentence, size: 28,
        pictogram: slideIcon(ill.term + " " + ill.sentence, "network"), w: W - 2 * M};
      add("slide-card", {x: M, y: 120, h: slideCardHeight(def), ...def});
    } else if (ill.kind === "list" || ill.kind === "states") {
      add("slide-text", {x: M, y: 34, w: W - 2 * M, label: ill.title || ill.sentence, size: ill.title ? 30 : 24, width: 6, color: "#0f172a"});
      const items = (ill.items || []).slice(0, 6), cols = items.length > 3 ? 3 : items.length, rows = Math.ceil(items.length / cols);
      const gap = 22, cw = (W - 2 * M - gap * (cols - 1)) / cols;
      const ch = Math.max(...items.map(item => slideCardHeight({label: item, w: cw, pictogram: "x"})));
      items.forEach((item, i) => {
        const col = i % cols, row = Math.floor(i / cols);
        add("slide-card", {x: M + col * (cw + gap), y: 150 + row * (ch + gap), w: cw, h: ch, label: item,
          pictogram: ill.kind === "states" ? "shield" : (slideIcon(item) || "network"), color: ill.kind === "states" ? ["#16a34a", "#dc2626", "#64748b", "#2563eb", "#9333ea", "#ea580c"][i % 6] : accent});
      });
      if (ill.title && ill.sentence) {
        const y = 150 + rows * (ch + gap) + 20;
        const quote = {label: isEn() ? "In the course" : "Dans le cours", body: ill.sentence, size: 22, w: W - 2 * M, color: "#64748b"};
        add("slide-card", {x: M, y, h: Math.min(675 - y - 10, slideCardHeight(quote)), ...quote});
      }
    } else if (ill.kind === "contrast") {
      add("slide-text", {x: M, y: 34, w: W - 2 * M, label: ill.sentence, size: 22, width: 4, color: "#0f172a"});
      const sides = (ill.sides || []).slice(0, 2), cw = (W - 2 * M - 120) / 2;
      const ch = Math.min(420, Math.max(...sides.map(side => slideCardHeight({label: ill.marker || "x", body: side, size: 24, w: cw, pictogram: "x"}))));
      const top = 34 + slideLines(ill.sentence, W - 2 * M, 22) * 27.5 + 40;
      sides.forEach((side, i) => add("slide-card", {x: M + i * (cw + 120), y: top, w: cw, h: ch,
        label: i === 0 ? (isEn() ? "On one side" : "D’un côté") : (ill.marker || ""), body: side, size: 24,
        pictogram: slideIcon(side) || (i === 0 ? "network" : "shield"), color: i === 0 ? "#2563eb" : "#ea580c"}));
      add("slide-text", {x: W / 2 - 22, y: top + ch / 2 - 30, w: 80, label: "≠", size: 52, width: 6, color: "#64748b"});
    } else if (ill.kind === "steps") {
      const steps = (ill.steps || []).slice(0, 5), gap = 46, cw = (W - 2 * M - gap * (steps.length - 1)) / steps.length;
      add("slide-text", {x: M, y: 34, w: W - 2 * M, label: isEn() ? "Steps in the course" : "Les étapes du cours", size: 32, width: 6, color: "#0f172a"});
      steps.forEach((step, i) => {
        const x = M + i * (cw + gap);
        add("slide-card", {x, y: 150, w: cw, h: Math.min(480, Math.max(...steps.map(t => slideCardHeight({label: "1", body: t, size: 19, w: cw})))),
          label: String(i + 1), body: step, size: 19, pictogram: slideIcon(step)});
        if (i > 0 && i <= (ill.arrows || 0)) {
          const prevX = x - gap;
          const d = `M ${prevX + 4} 350 L ${x - 6} 350`;
          scene.elements.push(makeElement("arrow", {d, x: prevX, y: 350, x2: x, y2: 350, color: accent, width: 4}, stepIndex));
        }
      });
    } else {
      const key = {label: isEn() ? "Key idea from the course" : "L’idée clé du cours", body: ill.sentence || text, size: 32,
        pictogram: slideIcon(ill.sentence || text, "network"), w: W - 2 * M};
      const kh = Math.min(440, slideCardHeight(key));
      add("slide-card", {x: M, y: 90, h: kh, ...key});
      if (ill.qualifier) {
        const cond = {label: isEn() ? "Condition" : "Condition", body: ill.qualifier, size: 24, pictogram: "shield", color: "#ea580c", w: W - 2 * M};
        add("slide-card", {x: M, y: 90 + kh + 24, h: slideCardHeight(cond), ...cond});
      }
    }
    renderScene();
    applyProgress(stepIndex, 1);
    return stepIndex;
  }

  function appendNarrationStep({text = "", label = "", detail = "", icon = "", accent = "#2563eb"} = {}) {
    if (!scene || !Array.isArray(scene.steps)) scene = emptyScene(label || "");
    scene.deckFrame = false;
    const stepIndex = scene.steps.length;
    const cleanStepText = String(text || "").trim();
    if (!cleanStepText && !label) return stepIndex;
    scene.steps.push({text: cleanStepText || label});
    const nodeCount = scene.elements.filter(e => e.type === "node").length;
    if (label && nodeCount < 6) {
      const col = nodeCount % 3;
      const row = Math.floor(nodeCount / 3);
      const w = 310;
      const h = 160;
      const gapX = 28;
      const gapY = 34;
      const x = 68 + col * (w + gapX);
      const y = 114 + row * (h + gapY);
      const node = makeElement("node", {
        x, y, w, h,
        label: wordSafe(String(label), 42),
        detail: wordSafe(String(detail || cleanStepText), 140),
        color: accent || "#2563eb",
        fill: "#ffffff",
        textColor: "#111827",
        pictogram: lessonPictogram(label, icon),
      }, stepIndex);
      scene.elements.push(node);
      if (nodeCount > 0) {
        const prevNodes = scene.elements.filter(e => e.type === "node");
        const prev = prevNodes[prevNodes.length - 2];
        if (prev && Math.floor((nodeCount - 1) / 3) === row) {
          const fromBox = {cx: prev.x + prev.w / 2, cy: prev.y + prev.h / 2, w: prev.w, h: prev.h};
          const toBox = {cx: node.x + node.w / 2, cy: node.y + node.h / 2, w: node.w, h: node.h};
          scene.elements.push(arrowBetween(fromBox, toBox, accent || "#2563eb"));
        }
      }
    }
    renderScene();
    applyProgress(stepIndex, 1);
    return stepIndex;
  }

  function renderCompositionPlan(composition, stepTexts = []) {
    if (!composition || !Array.isArray(composition.elements) || !composition.elements.length) return null;
    const next = emptyScene(composition.title || "");
    next.kind = composition.layout || "diagram";
    next.composition = composition;
    const count=composition.elements.length;
    const layout=next.kind;
    const cues = Array.isArray(composition.narration_cues) ? composition.narration_cues : [];
    const hub=["mindmap","concept_hub","org_chart","network"].includes(layout) && count>=3 && count<=7;
    const chain=["architecture","process","process_flow","timeline","formula_steps","code_trace"].includes(layout) && count<=4;
    const table=["comparison","comparison_grid"].includes(layout);
    const metrics=layout==="metric_bars";
    const maxValue=Math.max(0,...composition.elements.map(e=>Number(e.value)||0));
    if (next.title) next.elements.push(makeElement("node",{design:"heading",label:next.title,x:40,y:0,w:1120,h:98}));
    function box(i) {
      if(layout==="timeline") return {x:36+i*1128/count,y:i%2?425:110,w:1128/count,h:216};
      if(layout==="cycle_diagram" && count<=6) {
        const angle=2*Math.PI*i/count-Math.PI/2;
        return {x:456+402*Math.cos(angle),y:312+196*Math.sin(angle),w:288,h:126};
      }
      if(metrics) return {x:24,y:110+i*540/count,w:1152,h:530/count};
      if(hub){
        if(!i) return {x:453,y:272,w:294,h:210};
        const row=Math.floor((i-1)/2), rows=Math.ceil((count-1)/2);
        return {x:i%2?36:844,y:116+(row+.5)*530/rows-65,w:320,h:130};
      }
      if(chain){
        const pitch=1160/count;
        return {x:20+i*pitch+46,y:202,w:pitch-92,h:320};
      }
      const cols=table||count<=4?2:3, rows=Math.ceil(count/cols);
      const pitch=1150/cols, dy=535/rows;
      return {x:25+i%cols*pitch+12,y:116+Math.floor(i/cols)*dy,w:pitch-24,h:dy-18};
    }
    const idToElement = new Map();
    composition.elements.forEach((el, idx) => {
      const cue=cues.find(c=>c.element_id===el.id)?.sentence_index;
      const stepIdx = stepTexts.length ? clamp(Number.isInteger(cue)?cue:idx,0,stepTexts.length-1) : idx;
      const node = makeElement("node", {
        ...box(idx), index:idx, design:layout,
        value:el.value, ratio:maxValue>0?Number(el.value)/maxValue:0,
        label: el.label || "",
        detail: el.detail || "",
        color: el.accent || composition.canvas?.accent || "#2563eb",
        fill: "#ffffff",
        textColor: "#111827",
        pictogram: lessonPictogram(el.label || "", el.icon || ""),
      }, stepIdx);
      next.elements.push(node);
      idToElement.set(el.id, node);
    });
    const seenEdges=new Set();
    (composition.connectors || []).forEach(conn => {
      const edge=JSON.stringify([conn.from_id,conn.to_id]);
      if(seenEdges.has(edge)) return;
      seenEdges.add(edge);
      const fromEl = idToElement.get(conn.from_id);
      const toEl = idToElement.get(conn.to_id);
      if (fromEl && toEl && fromEl!==toEl && !metrics && layout!=="timeline") {
        const fromBox = {cx: fromEl.x + fromEl.w / 2, cy: fromEl.y + fromEl.h / 2, w: fromEl.w, h: fromEl.h};
        const toBox = {cx: toEl.x + toEl.w / 2, cy: toEl.y + toEl.h / 2, w: toEl.w, h: toEl.h};
        const arrow = arrowBetween(fromBox, toBox, composition.canvas?.accent || "#2563eb");
        arrow.step = Math.max(fromEl.step, toEl.step);
        if(layout==="cycle_diagram"){
          const dx=toBox.cx-fromBox.cx,dy=toBox.cy-fromBox.cy;
          const inset=Math.min(.46,1/Math.max(Math.abs(dx)*2/fromBox.w,Math.abs(dy)*2/fromBox.h));
          arrow.x=fromBox.cx+dx*inset;arrow.x2=toBox.cx-dx*inset;
          arrow.y=fromBox.cy+dy*inset;arrow.y2=toBox.cy-dy*inset;
          arrow.d="M "+arrow.x+" "+arrow.y+" L "+arrow.x2+" "+arrow.y2;
        }
        if (chain || hub) {
          const dir=toBox.cx>fromBox.cx?1:-1;
          arrow.x=fromBox.cx+dir*(hub?fromBox.w/2:63);
          arrow.x2=toBox.cx-dir*(hub?toBox.w/2:63);
          arrow.y=hub?fromBox.cy:268;
          arrow.y2=hub?toBox.cy:268;
          arrow.d="M "+arrow.x+" "+arrow.y+" L "+arrow.x2+" "+arrow.y2;
        }
        if (conn.label) arrow.label = conn.label;
        next.elements.push(arrow);
      }
    });
    const totalSteps = stepTexts.length || count;
    for (let i = 0; i < totalSteps; i += 1) {
      next.steps.push({text: stepTexts[i] || composition.elements[i]?.detail || composition.elements[i]?.label || ""});
    }
    scene = next;
    renderComplete();
    return next;
  }

  // CL-R8-15: the lesson plan is shown first; item i becomes "active" when segment i is
  // audibly playing and "done" afterwards. The plan lives outside the SVG scene so the
  // narrated board steps are never re-laid out by it.
  let progressivePlan = [];
  function planList() {
    let list = byId("boardProgressivePlan");
    // The plan lives in the playback row, beside the step indicator: it uses the row's
    // spare width and never takes height from the drawing (1366x768 keeps >= 640x360).
    const indicator = byId("boardStepIndicator");
    const host = indicator?.parentNode || ui.caption?.parentNode;
    if (!list && host) {
      list = document.createElement("ol");
      list.id = "boardProgressivePlan";
      list.className = "board-progressive-plan";
      list.setAttribute("aria-label", isEn() ? "Lesson plan" : "Plan de la leçon");
      if (indicator) indicator.after(list);
      else host.insertBefore(list, ui.caption);
    }
    return list;
  }
  function renderProgressivePlan() {
    const list = planList();
    if (!list) return;
    list.replaceChildren(...progressivePlan.map(item => {
      const li = document.createElement("li");
      li.textContent = item.objective;
      li.dataset.order = String(item.order);
      li.dataset.state = item.state;
      if (item.state === "active") li.setAttribute("aria-current", "step");
      return li;
    }));
    list.hidden = !progressivePlan.length;
    const active = list.querySelector('[data-state="active"]');
    if (active) list.scrollLeft = Math.max(0, active.offsetLeft - list.offsetLeft - 8);
  }
  // The server cuts long objectives at a fixed length: end on a whole word, and say it is cut.
  function planLabel(objective) {
    const label = String(objective).trim();
    if (label.length < 80 || (label.length <= 120 && /[.!?…»)]$/.test(label))) return label;
    return label.slice(0, 120).replace(/[\s,;:]*\s\S*$/, "") + "…";
  }
  function showProgressivePlan(segments = []) {
    const seen = new Set();
    progressivePlan = (Array.isArray(segments) ? segments : [])
      .filter(item => Number.isInteger(item?.order) && String(item?.objective || "").trim())
      .filter(item => !seen.has(item.order) && seen.add(item.order))
      .sort((a, b) => a.order - b.order)
      .map(item => ({order: item.order, objective: planLabel(item.objective), state: "pending"}));
    renderProgressivePlan();
    if (progressivePlan.length) {
      setStatus(isEn() ? "Lesson plan shown. The first segment is being prepared."
        : "Plan de la leçon affiché. Le premier segment est en préparation.");
    }
    return progressivePlan.length;
  }
  function markProgressivePlan(order, phase = "active") {
    if (!progressivePlan.length || !Number.isInteger(order)) return false;
    let found = false;
    progressivePlan.forEach(item => {
      if (item.order === order) { item.state = phase; found = true; }
      else if (item.order < order) item.state = "done";
      else if (item.state === "active") item.state = "pending";
    });
    renderProgressivePlan();
    return found;
  }
  function progressiveCheckpoint() {
    return {scene: clone(scene), plan: clone(progressivePlan),
      deck: deck?.spoken ? clone(deck) : null, sentenceDeck: sentenceDeck ? clone(sentenceDeck) : null,
      deckTitle, guided: panel.classList.contains("is-guided-board")};
  }
  function restoreProgressiveCheckpoint(checkpoint) {
    if (!checkpoint?.scene) return false;
    ensureContext();
    stopNarrationForEdit();
    scene = clone(checkpoint.scene);
    progressivePlan = clone(checkpoint.plan || []);
    // The slide of the interrupted lesson comes back, not the one of the answer.
    deck = checkpoint.deck ? clone(checkpoint.deck) : null;
    deckTitle = checkpoint.deckTitle || deckTitle;
    sentenceDeck = checkpoint.sentenceDeck ? {...clone(checkpoint.sentenceDeck), index: -1, word: -1} : null;
    panel.classList.toggle("is-guided-board", Boolean(checkpoint.guided));
    selectedId = "";
    renderScene();
    applyProgress(Math.max(0, (scene.steps?.length || 1) - 1), 1);
    renderProgressivePlan();
    openBoard();
    return true;
  }

  function beginProgressiveLesson({title = "", language: lessonLanguage = ""} = {}) {
    slideKind = "";
    flushDeckTimers();
    deck = null;
    sentenceDeck = null;
    showSentencePicture(null);
    document.getElementById("boardSpokenTranscript")?.remove();
    lastConceptMap = null;
    deckTitle = String(title || "").replace(/\s+/g, " ").trim();
    if (deckTitle.length > 90) deckTitle = `${deckTitle.slice(0, 88).replace(/\s+\S*$/, "")}…`;
    ensureContext();
    progressivePlan = [];
    renderProgressivePlan();
    stopNarrationForEdit();
    pushUndo();
    scene = emptyScene(title || "");
    scene.guided = true;
    selectedId = "";
    renderComplete();
    saveHistory();
    openBoard();
    applyProgress(-1, 0);
    if (lessonLanguage === "en" || lessonLanguage === "fr" || !lessonLanguage) {
      if (ui.caption) ui.caption.textContent = "";
    }
    setStatus(isEn()
      ? "Progressive lesson ready. First validated segment will play immediately."
      : "Leçon progressive prête. Le premier segment validé sera lu immédiatement.");
    return true;
  }

  function presentProgressiveLesson(options = {}) {
    ensureContext();
    if (scene?.kind === "lesson-slides") {
      // Agent 3 slides stay as narrated; the old grouped summary would replace them. At the end
      // of the chapter, the concept map follows the last slide once its sentences are shown.
      progressivePlan.forEach(item => { item.state = "done"; });
      renderProgressivePlan();
      const wait = deckTimers.length ? 9000 : 2500;
      deckTimers.push(setTimeout(showConceptMap, wait));
      return false;
    }
    const prepared = buildLessonScene(options);
    if (!prepared) return false;
    // Never drop an already narrated educational segment when the final
    // presentation groups the lesson into fewer visual steps.
    if ((scene?.steps?.length || 0) > prepared.steps.length) {
      setStatus(isEn()
        ? "Progressive lesson complete. All narrated board steps preserved."
        : "Leçon progressive terminée. Toutes les étapes narrées du tableau sont conservées.");
      return false;
    }
    stopNarrationForEdit();
    pushUndo();
    const segmentsByText = new Map((options.lessonSegments || [])
      .filter(segment => segment?.text)
      .map(segment => [fold(segment.text), segment]));
    prepared.steps.forEach(step => {
      const segment = segmentsByText.get(fold(step.text));
      if (segment) step.documentarySegmentId = segment.id;
    });
    scene = prepared;
    panel.classList.add("is-guided-board");
    selectedId = "";
    renderComplete();
    saveHistory();
    openBoard();
    applyProgress(Math.max(0, prepared.steps.length - 1), 1);
    progressivePlan.forEach(item => { item.state = "done"; });
    renderProgressivePlan();
    setStatus(isEn()
      ? "Progressive lesson complete. Board synchronized with validated segments."
      : "Leçon progressive terminée. Tableau synchronisé avec les segments validés.");
    return true;
  }

  window.ProfesseurBoard = {
    configure,
    handleCommand,
    handleSpeechStop,
    createTemplate,
    startNarration,
    narrateLesson,
    narrateCourse,
    appendNarrationStep,
    appendIllustratedStep,
    setSentencePlayback,
    refreshSentencePicture,
    beginProgressiveLesson,
    presentProgressiveLesson,
    showProgressivePlan,
    beginExternalNarration,
    setExternalNarrationState,
    endExternalNarration,
    markProgressivePlan,
    progressiveCheckpoint,
    restoreProgressiveCheckpoint,
    renderCompositionPlan,
    openBoard,
    restoreHistory,
    refreshContext: ensureContext,
    exportSvg,
    getScene: () => clone(scene),
    showConceptMap,
    getHistory: () => clone(historyEntries),
    applyProgress,
  };
})();
