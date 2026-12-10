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
  let narration = {active: false, state: "idle", step: -1, timing: null, raf: 0, token: 0};

  function emptyScene(title = "") {
    return {
      version: 1,
      id: uid("scene"),
      title: cleanText(title || (isEn() ? "Learning board" : "Tableau pédagogique"), 90),
      kind: "blank",
      elements: [],
      steps: [],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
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
      label: cleanText(values.label, 180),
      value: Number.isFinite(Number(values.value)) ? Number(values.value) : null,
      color: /^#[0-9a-f]{6}$/i.test(values.color || "") ? values.color : "#6698ff",
      width: clamp(Number(values.width) || 4, 1, 24),
    };
  }

  function normalizeScene(raw) {
    if (!raw || raw.version !== 1 || !Array.isArray(raw.elements) || !Array.isArray(raw.steps)) return null;
    const allowed = new Set(["node", "cycle-node", "arrow", "freehand", "rectangle", "ellipse", "text", "axis", "bar", "line-path", "line-point"]);
    const elements = raw.elements.slice(0, 400).filter(item => item && allowed.has(item.type)).map(item => ({
      ...makeElement(item.type, item, clamp(Number(item.step) || 0, 0, 400)),
      id: cleanText(item.id, 40) || uid(item.type),
      points: Array.isArray(item.points) ? item.points.slice(0, 24).map(point => [Number(point[0]) || 0, Number(point[1]) || 0]) : [],
    }));
    const ids = new Set(elements.map(item => item.id));
    const steps = raw.steps.slice(0, 400).map((item, index) => ({
      id: cleanText(item?.id, 40) || "step-" + index,
      text: cleanText(item?.text, 600),
      elementIds: Array.isArray(item?.elementIds) ? item.elementIds.filter(id => ids.has(id)) : [],
    })).filter(item => item.text);
    return {
      ...emptyScene(cleanText(raw.title, 90)),
      id: cleanText(raw.id, 40) || uid("scene"),
      kind: cleanText(raw.kind, 30) || "blank",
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
    return lines.slice(0, 4);
  }

  function appendCenteredText(group, x, y, label, {size = 22, max = 22, weight = 650} = {}) {
    const lines = wrapLabel(label, max);
    const text = svgNode("text", {x, y: y - ((lines.length - 1) * size * 0.55), "text-anchor": "middle", "dominant-baseline": "middle", fill: "#000000", "font-size": size, "font-weight": weight, "font-family": "Segoe UI, system-ui, sans-serif", "pointer-events": "none"});
    lines.forEach((line, index) => text.append(svgNode("tspan", {x, dy: index === 0 ? 0 : size * 1.12}, line)));
    group.append(text);
    return text;
  }

  function elementAriaLabel(element) {
    const names = isEn()
      ? {node: "Concept", "cycle-node": "Cycle step", arrow: "Arrow", freehand: "Freehand stroke", rectangle: "Rectangle", ellipse: "Ellipse", text: "Text", axis: "Chart axes", bar: "Value", "line-path": "Trend", "line-point": "Data point"}
      : {node: "Notion", "cycle-node": "Étape du cycle", arrow: "Flèche", freehand: "Trait libre", rectangle: "Rectangle", ellipse: "Ellipse", text: "Texte", axis: "Axes du graphique", bar: "Valeur", "line-path": "Tendance", "line-point": "Point de données"};
    return (names[element.type] || element.type) + (element.label ? " : " + element.label : "") + (element.value !== null ? " " + element.value : "");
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
      group.append(svgNode("rect", {x: element.x, y: element.y, width: element.w, height: element.h, rx: element.type === "cycle-node" ? element.h / 2 : 18, fill: "#ffffff", stroke: element.color, "stroke-width": 3, class: "board-node-shape board-stroke", filter: "url(#boardSoftShadow)"}));
      appendCenteredText(group, element.x + element.w / 2, element.y + element.h / 2, element.label, {max: 20});
    } else if (element.type === "arrow") {
      group.classList.add("board-arrow");
      group.append(svgNode("path", {...stroke, d: element.d, "marker-end": "url(#boardArrowhead)"}));
      if (element.label) appendCenteredText(group, (element.x + element.x2) / 2, (element.y + element.y2) / 2 - 14, element.label, {size: 16, max: 24, weight: 500});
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
      if (activeTool === "eraser") deleteElement(element.id);
      else selectElement(element.id);
    });
    group.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      if (activeTool === "eraser") deleteElement(element.id);
      else selectElement(element.id);
    });
    return group;
  }

  function renderScene() {
    const order = {axis: 0, arrow: 1, "line-path": 2, freehand: 3, rectangle: 4, ellipse: 4, node: 5, "cycle-node": 5, bar: 6, "line-point": 7, text: 8};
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
      setGroupProgress(group, step < stepIndex ? 1 : step === stepIndex ? effectiveRatio : 0);
    });
    const total = Math.max(1, scene.steps.length);
    const current = clamp(stepIndex + 1, 0, total);
    if (ui.step) ui.step.textContent = scene.steps.length
      ? (isEn() ? `Step ${current} / ${total}` : `Étape ${current} / ${total}`)
      : (isEn() ? "Free drawing" : "Dessin libre");
    if (ui.progress) ui.progress.style.width = (scene.steps.length ? clamp((stepIndex + effectiveRatio) / total * 100, 0, 100) : 0) + "%";
    if (stepIndex >= 0 && scene.steps[stepIndex]) ui.caption.textContent = scene.steps[stepIndex].text;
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
      if (index > 0) elements.push(arrowBetween(centers[index - 1], center, "#6698ff", cycle));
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
    panel.dataset.narrationState = narration.state;
    panel.dataset.narrating = String(narration.active);
    if (ui.play) ui.play.disabled = narration.active && narration.state === "playing";
    if (ui.pause) ui.pause.disabled = !narration.active;
    if (ui.pause) ui.pause.textContent = narration.state === "paused"
      ? (isEn() ? "Resume" : "Reprendre")
      : (isEn() ? "Pause" : "Pause");
  }

  function cancelNarration(nextState = "idle") {
    narration.token += 1;
    if (narration.raf) cancelAnimationFrame(narration.raf);
    narration = {active: false, state: nextState, step: narration.step, timing: null, raf: 0, token: narration.token};
    updateNarrationUi();
  }

  function stopNarrationForEdit() {
    if (narration.active || narration.state === "preparing") adapter.stopSpeaking?.();
    cancelNarration("idle");
  }

  function handleSpeechStop() {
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
    return clamp(current / duration, 0, 1);
  }

  function syncNarrationFrame(token) {
    if (token !== narration.token || !narration.active || narration.state !== "playing") return;
    applyProgress(narration.step, audioRatio());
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

  async function startNarration(startStep = 0) {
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
    narration.state = "preparing";
    updateNarrationUi();
    setStatus(isEn() ? "Preparing synchronized professor narration…" : "Préparation de la narration synchronisée du professeur…");
    const result = adapter.play({
      segments,
      language: language(),
      mount: ui.audioMount,
      audioStatus: ui.audioStatus,
      boardNarration: true,
    }, (clipText, clipIndex, totalClips, allClips, timing, meta) => {
      if (token !== narration.token) return;
      const stepIndex = clamp(Number(meta?.zoneIdx) || first, first, scene.steps.length - 1);
      narration.active = true;
      narration.state = "playing";
      narration.step = stepIndex;
      narration.timing = timing;
      applyProgress(stepIndex, reducedMotion() ? 1 : 0);
      updateNarrationUi();
      setStatus(isEn() ? "Drawing synchronized with the professor voice." : "Dessin synchronisé avec la voix du professeur.");
      if (narration.raf) cancelAnimationFrame(narration.raf);
      narration.raf = requestAnimationFrame(() => syncNarrationFrame(token));
    });
    Promise.resolve(result).then(completed => {
      if (token !== narration.token) return;
      if (completed !== true) {
        cancelNarration("stopped");
        setStatus(isEn() ? "Narration stopped." : "Narration arrêtée.");
      } else {
        completeNarration(token);
      }
    }).catch(() => {
      if (token !== narration.token) return;
      cancelNarration("stopped");
      setStatus(isEn() ? "Narration could not be played." : "Impossible de lire la narration.");
    });
    return true;
  }

  function toggleNarrationPause() {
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
      if (narration.active) applyProgress(narration.step, 1);
    });
  }

  function pointFromEvent(event) {
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svg.getScreenCTM();
    if (!matrix) return {x: 0, y: 0};
    const local = point.matrixTransform(matrix.inverse());
    return {x: clamp(local.x, 0, 1200), y: clamp(local.y, 0, 675)};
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
    if (panel.hidden) return;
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

  window.ProfesseurBoard = {
    configure,
    handleCommand,
    handleSpeechStop,
    createTemplate,
    startNarration,
    openBoard,
    restoreHistory,
    refreshContext: ensureContext,
    exportSvg,
    getScene: () => clone(scene),
    getHistory: () => clone(historyEntries),
    applyProgress,
  };
})();
