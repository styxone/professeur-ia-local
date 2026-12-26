/* Video avatar player for Professeur IA. No dependency, no network call except the clips.
   One <video> per clip, stacked in the portrait frame and crossfaded.
   talk clips start and end close to the same picture, so a short crossfade hides each join. */
(function () {
  "use strict";
  const FADE_MS = 200;        // crossfade between two clips
  const SILENCE_MS = 450;     // silence in the voice before the avatar stops talking
  const MIN_LISTEN_MS = 500;  // no flicker between two short pauses
  const TALK_END_S = 0.22;    // start the next talk clip this long before the end

  function create(frame, clips) {
    // clips = {poster, talk: [url, ...], listen: url}
    const layers = [];
    let state = "still", active = null, talkIdx = 0, zTop = 1;
    let silentSince = 0, listenSince = 0, destroyed = false, watch = 0;
    const calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

    function layer(url, loop) {
      const v = document.createElement("video");
      v.muted = true; v.defaultMuted = true; v.playsInline = true;
      v.loop = loop; v.preload = "auto"; v.poster = clips.poster || "";
      v.setAttribute("aria-hidden", "true"); v.tabIndex = -1;
      v.className = "video-avatar-layer";
      Object.assign(v.style, {position: "absolute", inset: "0", width: "100%", height: "100%",
        objectFit: "cover", opacity: "0", transition: "opacity " + FADE_MS + "ms linear"});
      v.src = url;
      frame.append(v);
      const item = {v, url, broken: false, timer: 0};
      v.addEventListener("error", () => { item.broken = true; if (active === item) refresh(); });
      layers.push(item);
      return item;
    }
    const talk = calm ? [] : clips.talk.map(url => layer(url, false));
    const listen = calm || !clips.listen ? null : layer(clips.listen, true);

    function show(item, restart) {
      if (!item || destroyed) return;
      clearTimeout(item.timer);
      // Read before the seek: seeking back to 0 drops readyState under 2 in Edge and Chrome on
      // Windows, and loadeddata never fires a second time, so the clip would stay invisible.
      const wasReady = item.v.readyState >= 2;
      if (restart) { try { item.v.currentTime = 0; } catch { /* not loaded yet */ } }
      void item.v.play().catch(() => {});
      if (active === item) return;
      const old = active;
      active = item;
      const reveal = () => {
        if (active !== item || destroyed) return;
        item.v.style.zIndex = String(++zTop);
        item.v.style.opacity = "1";
        // The old layer stays opaque underneath until the new one covers it: no dark flash.
        if (old) old.timer = setTimeout(() => {
          if (active !== old) { old.v.style.opacity = "0"; old.v.pause(); }
        }, FADE_MS + 40);
      };
      if (wasReady || item.v.readyState >= 2) reveal();
      else {
        const ready = () => {
          item.v.removeEventListener("loadeddata", ready);
          item.v.removeEventListener("canplay", ready);
          reveal();
        };
        item.v.addEventListener("loadeddata", ready);
        item.v.addEventListener("canplay", ready);
      }
    }
    const usableTalk = () => talk.filter(t => !t.broken);
    function nextTalk() {
      const list = usableTalk();
      if (!list.length) return;
      let item = list[talkIdx++ % list.length];
      if (item === active && list.length > 1) item = list[talkIdx++ % list.length];
      show(item, true);
    }
    function refresh() {
      if (state === "talk") nextTalk();
      else if (state === "listen") {
        if (listen && !listen.broken) show(listen, active !== listen);
        else if (active) active.v.pause();
      }
    }
    // Chain the talk clips a little before the end, so that the crossfade hides the join.
    function tick() {
      if (destroyed) return;
      if (state === "talk" && active && talk.includes(active)) {
        const v = active.v;
        if (v.ended || (v.duration && v.currentTime >= v.duration - TALK_END_S)) {
          if (usableTalk().length > 1) nextTalk();
          else if (v.ended) show(active, true);
        }
      }
      watch = requestAnimationFrame(tick);
    }
    watch = requestAnimationFrame(tick);

    function set(next) {
      if (next === state || destroyed) return;
      state = next;
      silentSince = 0;
      if (next === "listen") listenSince = performance.now();
      if (next === "still") layers.forEach(l => l.v.pause());
      else refresh();
    }
    return {
      /* "talk", "listen" (moves, mouth closed) or "still" (paused picture) */
      set,
      /* Call on every frame while the lesson voice plays. */
      voice(isSounding, ts = performance.now()) {
        if (isSounding) {
          silentSince = 0;
          if (state !== "talk" && ts - listenSince >= MIN_LISTEN_MS) set("talk");
          else if (state === "still") set("talk");
        } else if (state === "talk") {
          if (!silentSince) silentSince = ts;
          else if (ts - silentSince >= SILENCE_MS) set("listen");
        }
      },
      get state() { return state; },
      get current() { return active ? active.url : ""; },
      destroy() {
        destroyed = true;
        cancelAnimationFrame(watch);
        layers.forEach(l => { clearTimeout(l.timer); l.v.pause(); l.v.removeAttribute("src"); l.v.load(); l.v.remove(); });
      },
    };
  }
  window.ProfesseurVideoAvatar = {create};
})();
