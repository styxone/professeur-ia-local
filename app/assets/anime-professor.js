/* Professeur IA — Live2D-Style Animated Anime Professor Engine (Aria & Léo)
 * 60 FPS Retina Canvas2D character rig with real-time French & English phoneme/audio lip-sync,
 * organic blinking, course-following eye gaze, hair/head physics, breathing & gesturing hands.
 */
(function initAnimeProfessorEngine() {
  "use strict";

  const VIS_CLOSED = { w: 12, h: 1.5, round: 0, smile: 1.0 };
  const VIS_MBP    = { w: 11, h: 1.0, round: 0, smile: 0.25 };
  const VIS_EE     = { w: 16.5, h: 5.5, round: 0.1, smile: 0.85 };
  const VIS_OH     = { w: 9.2, h: 10.2, round: 0.95, smile: 0.1 };
  const VIS_AH     = { w: 14.5, h: 11.8, round: 0.35, smile: 0.35 };
  const VIS_WIDE   = { w: 16.0, h: 14.5, round: 0.25, smile: 0.45 };

  function lerp(a, b, t) { return a + (b - a) * t; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function pickVisemeFromWordAndAudio(word, level, lowBand, midBand, highBand, speaking, ts) {
    if (!speaking || level < 0.04) return VIS_CLOSED;
    const clean = String(word || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    // Blend real word vowel/consonant cues with live audio formant energy
    const pulse = Math.sin(ts * 0.022);
    if (clean) {
      const idx = Math.floor((ts * 0.011) % Math.max(1, clean.length));
      const ch = clean[idx] || "";
      if ("pbm".includes(ch) && level < 0.38) return VIS_MBP;
      if ("ou".includes(ch)) return { ...VIS_OH, h: clamp(VIS_OH.h * (0.75 + level * 0.6), 5.5, 13.5) };
      if ("iey".includes(ch)) return { ...VIS_EE, h: clamp(VIS_EE.h * (0.75 + level * 0.7), 4.0, 9.5) };
      if ("a".includes(ch)) return level > 0.62 ? VIS_WIDE : VIS_AH;
    }
    if (level > 0.68) return VIS_WIDE;
    if (lowBand > midBand * 1.15 && lowBand > 0.22) return VIS_OH;
    if (highBand > lowBand * 1.15 && highBand > 0.18) return VIS_EE;
    if (pulse < -0.68 && level < 0.26) return VIS_MBP;
    return {
      w: lerp(VIS_EE.w, VIS_AH.w, clamp(level * 1.1, 0, 1)),
      h: clamp(3.2 + level * 12.5, 2.5, 14.2),
      round: clamp(lowBand * 0.6, 0, 0.7),
      smile: 0.35,
    };
  }

  const DUO_PROFILES = {
    female: {
      src: "/assets/avatar-duo-female.png?v=originkit-v32",
      skin: "rgb(243, 212, 207)",
      lip: "rgb(214, 114, 128)",
      lipDark: "rgb(176, 76, 92)",
      mouthX: 201,
      mouthY: 249,
      maskX: 162,
      maskY: 237,
      maskW: 78,
      maskH: 25,
      leftEye: { x: 159, y: 180, rx: 22, ry: 11.5 },
      rightEye: { x: 237.5, y: 180, rx: 22, ry: 11.5 },
      lensTint: "rgba(186, 224, 245, 0.24)",
      aura: "rgba(45, 212, 191, ",
    },
    male: {
      src: "/assets/avatar-duo-male.png?v=originkit-v32",
      skin: "rgb(240, 199, 177)",
      lip: "rgb(212, 124, 130)",
      lipDark: "rgb(175, 88, 96)",
      mouthX: 199,
      mouthY: 253,
      maskX: 163,
      maskY: 243,
      maskW: 72,
      maskH: 26,
      leftEye: { x: 162, y: 184.5, rx: 21, ry: 12 },
      rightEye: { x: 237, y: 184.5, rx: 21, ry: 12 },
      lensTint: "rgba(186, 224, 245, 0.20)",
      aura: "rgba(56, 189, 248, ",
    },
  };

  const duoImages = {};
  function getDuoImage(gender) {
    const key = gender === "male" ? "male" : "female";
    if (!duoImages[key]) {
      const img = new Image();
      img.decoding = "async";
      img.src = DUO_PROFILES[key].src;
      duoImages[key] = img;
    }
    return duoImages[key];
  }

  function createEngine(canvas) {
    const ctx = canvas.getContext("2d");
    const state = {
      style: "anime",
      gender: "female", // "female" (Aria) | "male" (Léo)
      language: "fr",
      speaking: false,
      paused: false,
      level: 0,
      low: 0,
      mid: 0,
      high: 0,
      currentWord: "",
      followingCourse: false,
      // Smooth animated internals
      mW: 12, mH: 1.5, mRound: 0, mSmile: 1,
      headTilt: 0, headNod: 0, headX: 0,
      hairSway: 0,
      gazeX: 0, gazeY: 0,
      browLift: 0,
      blink: 0,
      nextBlinkTs: performance.now() + 2600,
      gesturePhase: 0,
      rightArmLift: 0,
      leftArmLift: 0,
      smoothLevel: 0,
      lastTs: performance.now(),
    };

    const sparkles = Array.from({ length: 14 }, (_, i) => ({
      x: (i * 29 + 19) % 180,
      y: (i * 43 + 11) % 165,
      r: 0.9 + (i % 3) * 0.65,
      spd: 0.4 + (i % 4) * 0.25,
      ph: i * 1.3,
    }));

    function drawBackground(c, t, isMale, lang, lvl) {
      const bg = c.createLinearGradient(0, 0, 180, 180);
      if (isMale) {
        bg.addColorStop(0, "#14213d");
        bg.addColorStop(0.55, "#1b2848");
        bg.addColorStop(1, "#0d162a");
      } else {
        bg.addColorStop(0, "#1e1b4b");
        bg.addColorStop(0.52, "#192646");
        bg.addColorStop(1, "#0c1428");
      }
      c.fillStyle = bg;
      c.fillRect(0, 0, 180, 180);

      // Soft warm studio halo behind character
      const halo = c.createRadialGradient(90, 74, 10, 90, 76, 86);
      if (isMale) {
        halo.addColorStop(0, `rgba(56, 189, 248, ${(0.22 + lvl * 0.18).toFixed(3)})`);
        halo.addColorStop(0.6, "rgba(99, 102, 241, 0.10)");
        halo.addColorStop(1, "rgba(15, 23, 42, 0)");
      } else {
        halo.addColorStop(0, `rgba(45, 212, 191, ${(0.22 + lvl * 0.18).toFixed(3)})`);
        halo.addColorStop(0.55, "rgba(129, 140, 248, 0.12)");
        halo.addColorStop(1, "rgba(15, 23, 42, 0)");
      }
      c.fillStyle = halo;
      c.fillRect(0, 0, 180, 180);

      // Subtle futuristic academy holographic board in background
      c.save();
      c.strokeStyle = isMale ? "rgba(56,189,248,0.16)" : "rgba(45,212,191,0.16)";
      c.lineWidth = 1;
      c.beginPath();
      c.roundRect(14, 18, 152, 72, 10);
      c.stroke();
      // Soft glowing lines like notes on a glass board
      c.strokeStyle = "rgba(148,163,184,0.14)";
      c.beginPath();
      c.moveTo(22, 34); c.lineTo(52, 34);
      c.moveTo(22, 44); c.lineTo(44, 44);
      c.moveTo(126, 34); c.lineTo(156, 34);
      c.moveTo(132, 44); c.lineTo(156, 44);
      c.stroke();
      c.restore();

      // Floating soft bokeh particles
      for (const sp of sparkles) {
        const py = (sp.y - t * 6 * sp.spd + 180) % 180;
        const alpha = 0.14 + 0.18 * (0.5 + 0.5 * Math.sin(t * 2.1 + sp.ph));
        c.fillStyle = isMale ? `rgba(125,211,252,${alpha.toFixed(2)})` : `rgba(153,246,228,${alpha.toFixed(2)})`;
        c.beginPath();
        c.arc(sp.x, py, sp.r, 0, Math.PI * 2);
        c.fill();
      }

      // Live bilingual language pill (FR / EN)
      c.save();
      c.fillStyle = "rgba(15, 23, 42, 0.72)";
      c.strokeStyle = isMale ? "rgba(56,189,248,0.55)" : "rgba(45,212,191,0.55)";
      c.lineWidth = 1;
      c.beginPath();
      c.roundRect(12, 11, 28, 15, 7);
      c.fill();
      c.stroke();
      c.fillStyle = "#e0f2fe";
      c.font = "700 8.5px system-ui, sans-serif";
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.fillText((lang || "fr").toUpperCase().slice(0, 2), 26, 18.8);
      c.restore();
    }

    function drawTorsoAndArms(c, t, isMale, breathe, lvl) {
      const by = breathe * 1.6;
      c.save();
      c.translate(0, by);

      // Shoulders & tailored blazer
      const blazerGrad = c.createLinearGradient(42, 116, 138, 180);
      if (isMale) {
        blazerGrad.addColorStop(0, "#1e293b");
        blazerGrad.addColorStop(1, "#0f172a");
      } else {
        blazerGrad.addColorStop(0, "#243054");
        blazerGrad.addColorStop(1, "#131b36");
      }

      // Crisp inner shirt / blouse
      const shirtGrad = c.createLinearGradient(70, 116, 110, 178);
      shirtGrad.addColorStop(0, isMale ? "#e0f2fe" : "#ffffff");
      shirtGrad.addColorStop(1, isMale ? "#bae6fd" : "#e2e8f0");

      c.fillStyle = blazerGrad;
      c.beginPath();
      c.moveTo(34, 182);
      c.quadraticCurveTo(38, 126, 68, 118);
      c.lineTo(112, 118);
      c.quadraticCurveTo(142, 126, 146, 182);
      c.closePath();
      c.fill();

      // Shirt V-neck
      c.fillStyle = shirtGrad;
      c.beginPath();
      c.moveTo(74, 118);
      c.lineTo(90, 154);
      c.lineTo(106, 118);
      c.closePath();
      c.fill();

      // Blazer lapels
      c.fillStyle = isMale ? "#334155" : "#312e81";
      c.beginPath();
      c.moveTo(68, 118); c.lineTo(86, 156); c.lineTo(75, 160); c.lineTo(59, 132); c.closePath();
      c.fill();
      c.beginPath();
      c.moveTo(112, 118); c.lineTo(94, 156); c.lineTo(105, 160); c.lineTo(121, 132); c.closePath();
      c.fill();

      if (isMale) {
        // Sleek tie for Léo
        const tieGrad = c.createLinearGradient(90, 125, 90, 178);
        tieGrad.addColorStop(0, "#0ea5e9");
        tieGrad.addColorStop(1, "#4f46e5");
        c.fillStyle = tieGrad;
        c.beginPath();
        c.moveTo(86, 124); c.lineTo(94, 124); c.lineTo(92, 131); c.lineTo(95, 178); c.lineTo(85, 178); c.lineTo(88, 131);
        c.closePath();
        c.fill();
      } else {
        // Subtle gold pendant necklace for Aria
        c.strokeStyle = "#fbbf24";
        c.lineWidth = 1.2;
        c.beginPath();
        c.arc(90, 120, 13, 0.25 * Math.PI, 0.75 * Math.PI);
        c.stroke();
        c.fillStyle = "#fde68a";
        c.beginPath();
        c.arc(90, 133.5, 2.2, 0, Math.PI * 2);
        c.fill();
      }

      // Glowing academy lapel pin
      c.fillStyle = isMale ? "#38bdf8" : "#2dd4bf";
      c.shadowColor = isMale ? "#38bdf8" : "#2dd4bf";
      c.shadowBlur = 6 + lvl * 8;
      c.beginPath();
      c.arc(110, 141, 2.4, 0, Math.PI * 2);
      c.fill();
      c.shadowBlur = 0;

      // Left explaining hand (rises gently on emphasis)
      const lLift = state.leftArmLift;
      c.save();
      c.translate(45, 145);
      c.rotate(-0.25 - lLift * 0.42);
      c.strokeStyle = isMale ? "#1e293b" : "#243054";
      c.lineWidth = 15;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(0, 16);
      c.quadraticCurveTo(-14, 0, -10, -24);
      c.stroke();
      // Cuff
      c.strokeStyle = "#f1f5f9";
      c.lineWidth = 4.5;
      c.beginPath();
      c.moveTo(-12, -20); c.lineTo(-8, -23);
      c.stroke();
      // Expressive anime hand
      c.fillStyle = isMale ? "#f3c7a8" : "#f7d4bc";
      c.beginPath();
      c.ellipse(-10, -30, 6.2, 7.2, -0.2, 0, Math.PI * 2);
      c.fill();
      c.restore();

      // Right gesturing hand + glowing holographic pointer wand
      const rLift = state.rightArmLift;
      c.save();
      c.translate(135, 145);
      c.rotate(0.22 + rLift * 0.38);
      c.strokeStyle = isMale ? "#1e293b" : "#243054";
      c.lineWidth = 15;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(0, 16);
      c.quadraticCurveTo(14, 0, 11, -26);
      c.stroke();
      // Luminous pointer stylus
      const wandGrad = c.createLinearGradient(11, -30, 25, -78);
      wandGrad.addColorStop(0, "#818cf8");
      wandGrad.addColorStop(1, isMale ? "#38bdf8" : "#2dd4bf");
      c.strokeStyle = wandGrad;
      c.lineWidth = 2.8;
      c.beginPath();
      c.moveTo(11, -28);
      c.lineTo(24, -76);
      c.stroke();
      // Glowing tip synced to live audio level
      c.fillStyle = isMale ? "#7dd3fc" : "#5eead4";
      c.shadowColor = isMale ? "#38bdf8" : "#2dd4bf";
      c.shadowBlur = 7 + lvl * 14;
      c.beginPath();
      c.arc(24.5, -77.5, 3.2 + lvl * 2.2, 0, Math.PI * 2);
      c.fill();
      c.shadowBlur = 0;
      // Hand gripping stylus
      c.fillStyle = isMale ? "#f3c7a8" : "#f7d4bc";
      c.beginPath();
      c.ellipse(11, -31, 6.2, 6.8, 0.25, 0, Math.PI * 2);
      c.fill();
      c.restore();

      c.restore();
    }

    function drawEye(c, cx, cy, isMale, gazeX, gazeY, blinkAmt) {
      c.save();
      c.translate(cx, cy);
      const openScale = Math.max(0.06, 1 - blinkAmt);
      c.scale(1, openScale);

      // Sclera (white)
      c.fillStyle = "#ffffff";
      c.beginPath();
      c.ellipse(0, 0, isMale ? 8.2 : 9.0, isMale ? 6.4 : 7.8, 0, 0, Math.PI * 2);
      c.fill();

      // Clip iris inside sclera
      c.save();
      c.beginPath();
      c.ellipse(0, 0, isMale ? 8.0 : 8.8, isMale ? 6.2 : 7.6, 0, 0, Math.PI * 2);
      c.clip();

      const ix = gazeX * 2.6;
      const iy = gazeY * 1.5;
      const irisR = isMale ? 4.6 : 5.5;
      const irisGrad = c.createRadialGradient(ix, iy - 1, 0.8, ix, iy + 1, irisR + 1.2);
      if (isMale) {
        irisGrad.addColorStop(0, "#38bdf8");
        irisGrad.addColorStop(0.55, "#1d4ed8");
        irisGrad.addColorStop(1, "#0f172a");
      } else {
        irisGrad.addColorStop(0, "#2dd4bf");
        irisGrad.addColorStop(0.52, "#4f46e5");
        irisGrad.addColorStop(1, "#1e1b4b");
      }
      c.fillStyle = irisGrad;
      c.beginPath();
      c.arc(ix, iy, irisR, 0, Math.PI * 2);
      c.fill();

      // Pupil
      c.fillStyle = "#0b1020";
      c.beginPath();
      c.arc(ix, iy, irisR * 0.48, 0, Math.PI * 2);
      c.fill();

      // Soft lower iris crescent glow
      c.fillStyle = isMale ? "rgba(125,211,252,0.45)" : "rgba(153,246,228,0.55)";
      c.beginPath();
      c.arc(ix, iy + 2.4, irisR * 0.45, 0, Math.PI);
      c.fill();

      // Anime glossy double catchlights
      c.fillStyle = "#ffffff";
      c.beginPath();
      c.arc(ix - 1.9, iy - 2.0, isMale ? 1.5 : 1.9, 0, Math.PI * 2);
      c.fill();
      c.beginPath();
      c.arc(ix + 1.7, iy + 1.4, 0.9, 0, Math.PI * 2);
      c.fill();

      c.restore();

      // Sculpted upper eyelash arc
      c.strokeStyle = "#0f172a";
      c.lineWidth = isMale ? 2.2 : 2.7;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(isMale ? -8.6 : -9.4, -1.2);
      c.quadraticCurveTo(0, isMale ? -8.6 : -10.2, isMale ? 8.6 : 9.6, -1.0);
      c.stroke();

      c.restore();
    }

    function drawMouth(c, cx, cy, isMale) {
      const w = state.mW;
      const h = state.mH;
      const r = state.mRound;
      const sm = state.mSmile;

      c.save();
      c.translate(cx, cy);

      if (h <= 2.1) {
        // Serene anime warm smile / closed mouth
        c.strokeStyle = isMale ? "#8b4a3a" : "#b85552";
        c.lineWidth = 1.9;
        c.lineCap = "round";
        c.beginPath();
        c.moveTo(-w * 0.65, -0.5);
        c.quadraticCurveTo(0, 2.2 + sm * 2.4, w * 0.65, -0.5);
        c.stroke();
      } else {
        // Open anime talking mouth with realistic upper teeth & warm interior
        const halfW = w * 0.56;
        const halfH = h * 0.55;
        c.beginPath();
        if (r > 0.65) {
          c.ellipse(0, 1.5, halfW * 0.82, halfH * 0.92, 0, 0, Math.PI * 2);
        } else {
          c.moveTo(-halfW, -halfH * 0.25);
          c.quadraticCurveTo(0, -halfH * 0.55, halfW, -halfH * 0.25);
          c.quadraticCurveTo(halfW * 0.72, halfH * 1.15, 0, halfH * 1.12);
          c.quadraticCurveTo(-halfW * 0.72, halfH * 1.15, -halfW, -halfH * 0.25);
          c.closePath();
        }
        c.fillStyle = "#5b1721";
        c.fill();

        c.save();
        c.clip();
        // Tongue tint at bottom
        c.fillStyle = "#e16b78";
        c.beginPath();
        c.ellipse(0, halfH * 0.95, halfW * 0.72, halfH * 0.58, 0, 0, Math.PI * 2);
        c.fill();
        // Crisp upper teeth bar
        if (h > 4.2 && r < 0.75) {
          c.fillStyle = "#ffffff";
          c.fillRect(-halfW, -halfH * 0.65, halfW * 2, Math.min(3.4, halfH * 0.45));
        }
        c.restore();

        // Lip outline
        c.strokeStyle = isMale ? "#7c3f34" : "#ad4648";
        c.lineWidth = 1.45;
        c.stroke();
      }
      c.restore();
    }

    function drawHead(c, t, isMale) {
      c.save();
      c.translate(90 + state.headX, 114);
      c.rotate(state.headTilt);
      c.translate(0, state.headNod - 40);

      const hairDark = isMale ? "#1a2033" : "#1b1d36";
      const hairMid  = isMale ? "#2d3752" : "#312e63";
      const hairSheen = isMale ? "rgba(125,211,252,0.22)" : "rgba(196,181,253,0.32)";

      // Back hair (Aria flowing locks behind neck/shoulders)
      if (!isMale) {
        c.save();
        c.rotate(state.hairSway * 0.045);
        c.fillStyle = hairDark;
        c.beginPath();
        c.moveTo(-34, -8);
        c.quadraticCurveTo(-44, 34, -36, 66);
        c.quadraticCurveTo(-18, 58, -14, 42);
        c.lineTo(14, 42);
        c.quadraticCurveTo(18, 58, 36, 66);
        c.quadraticCurveTo(44, 34, 34, -8);
        c.closePath();
        c.fill();
        c.restore();
      }

      // Neck + soft chin shadow
      const neckGrad = c.createLinearGradient(0, 24, 0, 48);
      neckGrad.addColorStop(0, isMale ? "#d9a07d" : "#e5b293");
      neckGrad.addColorStop(1, isMale ? "#f3c7a8" : "#f7d4bc");
      c.fillStyle = neckGrad;
      c.beginPath();
      c.roundRect(-9.5, 25, 19, 22, 8);
      c.fill();

      // Ears
      c.fillStyle = isMale ? "#efc1a1" : "#f5ceb4";
      c.beginPath();
      c.ellipse(-29.5, 3, 5.2, 7.8, -0.1, 0, Math.PI * 2);
      c.ellipse(29.5, 3, 5.2, 7.8, 0.1, 0, Math.PI * 2);
      c.fill();

      // Sculpted anime face contour
      const skinGrad = c.createLinearGradient(0, -34, 0, 34);
      skinGrad.addColorStop(0, isMale ? "#f7cfb2" : "#fce0cc");
      skinGrad.addColorStop(1, isMale ? "#ebb897" : "#f3c4a6");
      c.fillStyle = skinGrad;
      c.beginPath();
      c.moveTo(-29, -8);
      c.bezierCurveTo(-30, -36, 30, -36, 29, -8);
      c.bezierCurveTo(29, 14, 15, 31, 0, 33);
      c.bezierCurveTo(-15, 31, -29, 14, -29, -8);
      c.closePath();
      c.fill();

      // Soft warm anime cheek blush
      const blushColor = isMale ? "rgba(239, 118, 118, 0.14)" : "rgba(244, 114, 182, 0.22)";
      c.fillStyle = blushColor;
      c.beginPath();
      c.ellipse(-16.5, 10, 6.2, 3.2, 0, 0, Math.PI * 2);
      c.ellipse(16.5, 10, 6.2, 3.2, 0, 0, Math.PI * 2);
      c.fill();

      // Expressive anime eyes (live gaze + organic blink)
      drawEye(c, -13.5, 0.5, isMale, state.gazeX, state.gazeY, state.blink);
      drawEye(c, 13.5, 0.5, isMale, state.gazeX, state.gazeY, state.blink);

      // Glasses for Professeur Léo (sleek studio frames + subtle gleam)
      if (isMale) {
        c.save();
        c.strokeStyle = "#cbd5e1";
        c.lineWidth = 1.5;
        c.beginPath();
        c.roundRect(-23.5, -7.5, 19.5, 14.5, 4.5);
        c.roundRect(4.0, -7.5, 19.5, 14.5, 4.5);
        c.moveTo(-4.0, -1); c.lineTo(4.0, -1);
        c.stroke();
        c.fillStyle = "rgba(186, 230, 253, 0.14)";
        c.fillRect(-21, -5.5, 5, 10);
        c.fillRect(6.5, -5.5, 5, 10);
        c.restore();
      }

      // Expressive eyebrows (lift with voice emphasis)
      const bY = -10.5 - state.browLift * 2.6;
      c.strokeStyle = hairDark;
      c.lineWidth = isMale ? 2.4 : 1.9;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(-21, bY + 1.2);
      c.quadraticCurveTo(-13.5, bY - 2.2, -6.5, bY + 0.6);
      c.moveTo(6.5, bY + 0.6);
      c.quadraticCurveTo(13.5, bY - 2.2, 21, bY + 1.2);
      c.stroke();

      // Delicate anime nose highlight
      c.strokeStyle = isMale ? "#c58967" : "#d49a79";
      c.lineWidth = 1.4;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(0, 4.5);
      c.lineTo(-1.2, 9.8);
      c.lineTo(1.2, 10.6);
      c.stroke();

      // Real-time lip-synced anime mouth
      drawMouth(c, 0, 20.5, isMale);

      // Front hair crown + expressive anime bangs with spring sway
      c.save();
      c.rotate(state.hairSway * 0.02);
      const hairGrad = c.createLinearGradient(0, -44, 0, 12);
      hairGrad.addColorStop(0, hairMid);
      hairGrad.addColorStop(1, hairDark);
      c.fillStyle = hairGrad;

      if (isMale) {
        // Stylish modern wavy short anime hair (Léo)
        c.beginPath();
        c.moveTo(-32, -4);
        c.bezierCurveTo(-36, -34, -14, -46, 2, -44);
        c.bezierCurveTo(20, -44, 36, -32, 32, -4);
        c.quadraticCurveTo(25, -18, 16, -14);
        c.quadraticCurveTo(8, -24, 1, -13);
        c.quadraticCurveTo(-7, -23, -16, -13);
        c.quadraticCurveTo(-24, -18, -32, -4);
        c.closePath();
        c.fill();
      } else {
        // Layered bangs & side locks (Aria)
        c.beginPath();
        c.moveTo(-34, 8);
        c.bezierCurveTo(-37, -34, -18, -45, 0, -44);
        c.bezierCurveTo(18, -45, 37, -34, 34, 8);
        c.quadraticCurveTo(28, -14, 21, -12);
        c.lineTo(14, -19);
        c.lineTo(7, -10);
        c.lineTo(0, -21);
        c.lineTo(-9, -10);
        c.lineTo(-17, -19);
        c.lineTo(-24, -11);
        c.quadraticCurveTo(-29, -12, -34, 8);
        c.closePath();
        c.fill();

        // Side framing strands
        c.beginPath();
        c.moveTo(-32, -4); c.quadraticCurveTo(-36, 18, -26, 36); c.quadraticCurveTo(-27, 16, -24, -6); c.closePath();
        c.moveTo(32, -4);  c.quadraticCurveTo(36, 18, 26, 36);  c.quadraticCurveTo(27, 16, 24, -6);  c.closePath();
        c.fill();
      }

      // Glossy anime hair halo sheen
      c.strokeStyle = hairSheen;
      c.lineWidth = 3.2;
      c.lineCap = "round";
      c.beginPath();
      c.arc(0, -20, 21, -2.55, -0.58);
      c.stroke();

      c.restore();
      c.restore();
    }

    function drawPortraitPuppet(c, t, isMale) {
      const key = isMale ? "male" : "female";
      const prof = DUO_PROFILES[key];
      const img = getDuoImage(key);
      const activeSpeak = state.speaking && !state.paused;
      const wordStr = String(state.currentWord || "");
      const isCurious = /\?/.test(wordStr);
      const isHappy = /(!|bravo|parfait|excellent|super|génial|great|awesome)/i.test(wordStr);

      // Subtle backdrop gradient while image loads
      const bg = c.createLinearGradient(0, 0, 180, 180);
      bg.addColorStop(0, isMale ? "#10233a" : "#1b0b3d");
      bg.addColorStop(1, isMale ? "#1e3a52" : "#0b1a33");
      c.fillStyle = bg;
      c.fillRect(0, 0, 180, 180);

      c.save();
      // Natural head breathing, nod, and slight tilt toward the lesson
      const breatheY = Math.sin(t * 2.0) * 1.1;
      const headScale = 1.07 + state.smoothLevel * 0.014;
      const tilt = state.headTilt * 0.72 + (isCurious ? 0.045 : 0);
      const tx = 90 + state.headX * 0.75 + (activeSpeak && state.followingCourse ? state.gazeX * 1.6 : 0);
      const ty = 92 + breatheY + state.headNod * 0.55;

      c.translate(tx, ty);
      c.rotate(tilt);
      c.scale(headScale, headScale);

      // Map 400x400 image cleanly onto [-90..90, -90..90]
      const scale = 180 / 400;
      c.translate(-90, -90);
      c.scale(scale, scale);

      if (img && img.complete && img.naturalWidth > 0) {
        c.drawImage(img, 0, 0, 400, 400);

        // 1. Realistic smooth blinking eyelids (calibrated to each portrait's exact eye ellipses)
        if (state.blink > 0.04) {
          const b = clamp(state.blink, 0, 1);
          [prof.leftEye, prof.rightEye].forEach((eye) => {
            c.save();
            c.beginPath();
            c.ellipse(eye.x, eye.y, eye.rx + 1, eye.ry + 1, 0, 0, Math.PI * 2);
            c.clip();
            // Upper eyelid sweeps down smoothly
            const lidBottom = eye.y - eye.ry + b * (eye.ry * 2.15);
            c.fillStyle = prof.skin;
            c.fillRect(eye.x - eye.rx - 2, eye.y - eye.ry - 2, (eye.rx + 2) * 2, Math.max(0, lidBottom - (eye.y - eye.ry - 2)));
            // Preserve subtle blue glass tint over closed eyelid
            c.fillStyle = prof.lensTint;
            c.fillRect(eye.x - eye.rx - 2, eye.y - eye.ry - 2, (eye.rx + 2) * 2, Math.max(0, lidBottom - (eye.y - eye.ry - 2)));
            // Crisp upper lash line along eyelid edge
            c.strokeStyle = "#2b1d1d";
            c.lineWidth = 3.2;
            c.lineCap = "round";
            c.beginPath();
            c.moveTo(eye.x - eye.rx * 0.9, lidBottom);
            c.quadraticCurveTo(eye.x, lidBottom + (b > 0.7 ? 3.5 : -2.0), eye.x + eye.rx * 0.9, lidBottom);
            c.stroke();
            c.restore();
          });
        }

        // 2. Seamless 6-viseme AI-synced animated mouth (exact skin mask + vector lips/teeth/tongue)
        const normW = clamp(state.mW / 14.5, 0.55, 1.2);
        const normH = clamp((state.mH - 1.5) / 13.0, 0, 1);
        if (normH > 0.06 || activeSpeak || isHappy) {
          // Soft-edged skin mask strictly over closed lips (never touching nose)
          c.save();
          c.fillStyle = prof.skin;
          c.beginPath();
          c.roundRect(prof.maskX, prof.maskY, prof.maskW, prof.maskH, 12);
          c.fill();

          const mx = prof.mouthX;
          const my = prof.mouthY + normH * 2.2;
          const halfW = (26 * normW) * (1 - state.mRound * 0.34);
          const halfH = Math.max(1.5, normH * 13.0);
          const smileLift = (state.mSmile + (isHappy ? 0.4 : 0)) * 4.5;

          if (normH <= 0.12) {
            // Expressive closed smile matching original vector style
            c.fillStyle = prof.lip;
            c.beginPath();
            c.moveTo(mx - halfW, my - smileLift * 0.35);
            c.quadraticCurveTo(mx - halfW * 0.35, my - 5.2, mx, my - 2.8);
            c.quadraticCurveTo(mx + halfW * 0.35, my - 5.2, mx + halfW, my - smileLift * 0.35);
            c.quadraticCurveTo(mx, my + 7.0 + smileLift * 0.18, mx - halfW, my - smileLift * 0.35);
            c.closePath();
            c.fill();

            c.strokeStyle = prof.lipDark;
            c.lineWidth = 1.8;
            c.lineCap = "round";
            c.beginPath();
            c.moveTo(mx - halfW * 0.92, my - smileLift * 0.3);
            c.quadraticCurveTo(mx, my + 2.0 + smileLift * 0.16, mx + halfW * 0.92, my - smileLift * 0.3);
            c.stroke();
          } else {
            // Outer lip contour
            c.fillStyle = prof.lip;
            c.beginPath();
            c.ellipse(mx, my + 1.2, halfW + 4.2, halfH + 4.8, 0, 0, Math.PI * 2);
            c.fill();

            // Inner dark vocal cavity
            c.save();
            c.beginPath();
            if (state.mRound > 0.55) {
              c.ellipse(mx, my + 1.2, halfW * 0.84, halfH * 0.94, 0, 0, Math.PI * 2);
            } else {
              c.moveTo(mx - halfW, my - smileLift * 0.22);
              c.quadraticCurveTo(mx, my - halfH * 0.62, mx + halfW, my - smileLift * 0.22);
              c.quadraticCurveTo(mx + halfW * 0.78, my + halfH * 1.12, mx, my + halfH * 1.12);
              c.quadraticCurveTo(mx - halfW * 0.78, my + halfH * 1.12, mx - halfW, my - smileLift * 0.22);
            }
            c.closePath();
            c.fillStyle = "#5c1b28";
            c.fill();
            c.clip();

            // Subtle upper teeth
            if (normH > 0.22) {
              c.fillStyle = "#fff9f5";
              c.beginPath();
              c.roundRect(mx - halfW * 0.74, my - halfH * 0.64, halfW * 1.48, Math.min(5.2, halfH * 0.45), 2.5);
              c.fill();
            }
            // Warm tongue
            c.fillStyle = "#d95d74";
            c.beginPath();
            c.ellipse(mx, my + halfH * 0.9, halfW * 0.58, halfH * 0.54, 0, 0, Math.PI * 2);
            c.fill();
            c.restore();

            // Subtle lip outline
            c.strokeStyle = prof.lipDark;
            c.lineWidth = 1.6;
            c.beginPath();
            c.moveTo(mx - halfW - 2.5, my - smileLift * 0.22);
            c.quadraticCurveTo(mx, my - halfH - 2.8, mx + halfW + 2.5, my - smileLift * 0.22);
            c.stroke();
          }
          c.restore();
        }
      }
      c.restore();

      // Live audio equalizer & FR/EN badge overlay
      const langLabel = String(state.language || "fr").toUpperCase().slice(0, 2);
      c.save();
      c.fillStyle = "rgba(8, 15, 32, 0.78)";
      c.strokeStyle = prof.aura + "0.65)";
      c.lineWidth = 1.2;
      c.beginPath();
      c.roundRect(10, 10, 32, 17, 8.5);
      c.fill();
      c.stroke();
      c.fillStyle = "#e0f2fe";
      c.font = "700 9.5px 'Segoe UI', system-ui, sans-serif";
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.fillText(langLabel, 26, 18.8);

      // Voice-reactive mini waveform pill bottom-right
      if (activeSpeak) {
        c.fillStyle = "rgba(8, 15, 32, 0.72)";
        c.beginPath();
        c.roundRect(132, 154, 38, 16, 8);
        c.fill();
        for (let b = 0; b < 5; b++) {
          const bh = 3 + Math.abs(Math.sin(t * 9 + b * 1.15)) * (2 + state.smoothLevel * 8);
          c.fillStyle = b % 2 === 0 ? "#2dd4bf" : "#38bdf8";
          c.fillRect(139 + b * 5.2, 162 - bh / 2, 3.0, bh);
        }
      }
      c.restore();
    }

    function updateAndDraw(opts = {}) {
      const ts = opts.ts || performance.now();
      const dt = clamp((ts - state.lastTs) / 1000, 0.001, 0.06);
      state.lastTs = ts;
      const t = ts * 0.001;

      if (opts.style) state.style = opts.style;
      if (opts.gender) state.gender = opts.gender;
      if (opts.language) state.language = opts.language;
      if (typeof opts.speaking === "boolean") state.speaking = opts.speaking;
      if (typeof opts.paused === "boolean") state.paused = opts.paused;
      if (typeof opts.level === "number") state.level = opts.level;
      if (typeof opts.low === "number") state.low = opts.low;
      if (typeof opts.mid === "number") state.mid = opts.mid;
      if (typeof opts.high === "number") state.high = opts.high;
      if (typeof opts.currentWord === "string") state.currentWord = opts.currentWord;
      if (typeof opts.followingCourse === "boolean") state.followingCourse = opts.followingCourse;

      const activeSpeak = state.speaking && !state.paused;
      state.smoothLevel = lerp(state.smoothLevel, activeSpeak ? state.level : 0, clamp(dt * 14, 0.08, 0.55));

      // Organic blinking
      if (ts >= state.nextBlinkTs) {
        const elapsed = ts - state.nextBlinkTs;
        if (elapsed < 75) state.blink = elapsed / 75;
        else if (elapsed < 165) state.blink = 1 - (elapsed - 75) / 90;
        else {
          state.blink = 0;
          state.nextBlinkTs = ts + 2600 + Math.random() * 2400;
        }
      }

      // Target viseme & smooth mouth morphing
      const vis = pickVisemeFromWordAndAudio(
        state.currentWord, state.smoothLevel, state.low, state.mid, state.high, activeSpeak, ts
      );
      const mRate = clamp(dt * 24, 0.15, 0.72);
      state.mW = lerp(state.mW, vis.w, mRate);
      state.mH = lerp(state.mH, vis.h, mRate);
      state.mRound = lerp(state.mRound, vis.round, mRate);
      state.mSmile = lerp(state.mSmile, vis.smile, mRate);

      // Course-following eye gaze (periodically glances left toward #reader lesson text, then back to student)
      const lookCycle = activeSpeak && state.followingCourse ? Math.sin(t * 0.72) : -1;
      const targetGazeX = activeSpeak ? (lookCycle > 0.15 ? -0.78 : Math.sin(t * 0.9) * 0.16) : 0;
      const targetGazeY = activeSpeak && lookCycle > 0.15 ? 0.18 : Math.sin(t * 0.6) * 0.06;
      state.gazeX = lerp(state.gazeX, targetGazeX, dt * 4.5);
      state.gazeY = lerp(state.gazeY, targetGazeY, dt * 4.5);

      // Natural head cadence, brow lift & hair sway
      const targetTilt = activeSpeak ? (Math.sin(t * 1.65) * 0.055 + state.smoothLevel * 0.03 * Math.cos(t * 3.1)) : Math.sin(t * 0.7) * 0.015;
      const targetNod = activeSpeak ? (Math.sin(t * 3.2) * 1.4 * state.smoothLevel + Math.sin(t * 1.3) * 0.9) : Math.sin(t * 1.2) * 0.5;
      state.headTilt = lerp(state.headTilt, targetTilt, dt * 6);
      state.headNod = lerp(state.headNod, targetNod, dt * 7);
      state.headX = lerp(state.headX, activeSpeak ? Math.sin(t * 0.95) * 1.6 : 0, dt * 4);
      state.hairSway = lerp(state.hairSway, -state.headTilt * 22 + Math.sin(t * 2.1) * 0.35, dt * 5);
      state.browLift = lerp(state.browLift, activeSpeak ? clamp(state.smoothLevel * 1.35, 0, 1) : 0.1, dt * 9);

      // Expressive hand gestures synced to voice
      const targetR = activeSpeak ? (0.35 + state.smoothLevel * 0.65 + Math.sin(t * 2.6) * 0.22) : 0.06 * Math.sin(t * 1.1);
      const targetL = activeSpeak ? (0.2 + state.smoothLevel * 0.55 * (0.5 + 0.5 * Math.cos(t * 1.9))) : 0;
      state.rightArmLift = lerp(state.rightArmLift, clamp(targetR, 0, 1), dt * 6.5);
      state.leftArmLift = lerp(state.leftArmLift, clamp(targetL, 0, 1), dt * 5.5);

      // Render @2x Retina (360x360 backing buffer mapped to 180x180 coordinate space)
      const isMale = state.gender === "male";
      ctx.save();
      ctx.setTransform(canvas.width / 180, 0, 0, canvas.height / 180, 0, 0);
      ctx.clearRect(0, 0, 180, 180);

      // Rounded frame clip
      ctx.beginPath();
      ctx.roundRect(4, 4, 172, 172, 22);
      ctx.clip();

      if (state.style === "duo") {
        drawPortraitPuppet(ctx, t, isMale);
      } else {
        drawBackground(ctx, t, isMale, state.language, state.smoothLevel);
        const breathe = Math.sin(t * 1.9);
        drawTorsoAndArms(ctx, t, isMale, breathe, state.smoothLevel);
        drawHead(ctx, t, isMale);
      }

      // Subtle glowing border synced to speaking voice
      ctx.strokeStyle = isMale
        ? `rgba(56, 189, 248, ${(0.45 + state.smoothLevel * 0.5).toFixed(2)})`
        : `rgba(45, 212, 191, ${(0.45 + state.smoothLevel * 0.5).toFixed(2)})`;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.roundRect(5, 5, 170, 170, 21);
      ctx.stroke();

      ctx.restore();
    }

    return { updateAndDraw, state };
  }

  window.ProfesseurAnimeAvatar = { createEngine };
})();
