/* Keynote-Grade 60fps Energized Circuit + Fiber-Optic Comet + Phase Spotlight (100% Offline file://)
 * - Supports <rect>, <circle> (GraphRAG entity nodes), and <polygon> (Flowchart Decision Diamonds)!
 * - Dynamic per-step duration proportional to actual wire length (consistent natural physical speed!)
 * - Energized Circuit Trail: visited wires stay softly illuminated during the cycle until clean reset
 * - Continuous luminous comet head + tapered multi-particle tail + soft arrival ripple
 * - ZERO premature wrap-around glow on the final step
 * - Always cancels rAF and resets strictly to Node 1 on every Next / Prev slide entry
 */
(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var TAIL_COUNT = 7;
  var TAIL_SPACING = 6.0;
  var controllers = [];

  function parseSteps(attr) {
    if (!attr) return [];
    return attr
      .split(",")
      .map(function (s) {
        return parseInt(s.trim(), 10);
      })
      .filter(function (n) {
        return !isNaN(n);
      });
  }

  function smoothstep(x) {
    var t = Math.max(0, Math.min(1, x));
    return t * t * (3 - 2 * t);
  }

  function easeInOutSine(x) {
    var t = Math.max(0, Math.min(1, x));
    return -(Math.cos(Math.PI * t) - 1) / 2;
  }

  function accentPalette(strokeHex) {
    var s = (strokeHex || "").toUpperCase();
    if (s === "#34D399" || s === "#0D9488" || s === "#10B981") {
      return { stroke: "#10B981", glow: "#10B981", tint: "#ECFDF5" };
    }
    if (s === "#A78BFA" || s === "#7C3AED" || s === "#8B5CF6") {
      return { stroke: "#8B5CF6", glow: "#8B5CF6", tint: "#F5F3FF" };
    }
    if (s === "#F59E0B" || s === "#D97706") {
      return { stroke: "#F59E0B", glow: "#F59E0B", tint: "#FFFBEB" };
    }
    if (s === "#DC2626" || s === "#F87171") {
      return { stroke: "#EF4444", glow: "#EF4444", tint: "#FEF2F2" };
    }
    return { stroke: "#3B82F6", glow: "#3B82F6", tint: "#EFF6FF" };
  }

  function edgeColorForClass(cls) {
    if (cls.indexOf("purp") !== -1) return "#8B5CF6";
    if (cls.indexOf("teal") !== -1) return "#10B981";
    if (cls.indexOf("amb") !== -1) return "#F59E0B";
    if (cls.indexOf("red") !== -1) return "#EF4444";
    return "#3B82F6";
  }

  function addSoftBlurFilter(defs, id, stdDev) {
    if (!defs || defs.querySelector("#" + id)) return;
    var f = document.createElementNS(SVG_NS, "filter");
    f.setAttribute("id", id);
    f.setAttribute("x", "-80%");
    f.setAttribute("y", "-80%");
    f.setAttribute("width", "260%");
    f.setAttribute("height", "260%");
    var blur = document.createElementNS(SVG_NS, "feGaussianBlur");
    blur.setAttribute("stdDeviation", String(stdDev));
    blur.setAttribute("result", "b");
    var merge = document.createElementNS(SVG_NS, "feMerge");
    var m1 = document.createElementNS(SVG_NS, "feMergeNode");
    m1.setAttribute("in", "b");
    var m2 = document.createElementNS(SVG_NS, "feMergeNode");
    m2.setAttribute("in", "SourceGraphic");
    merge.appendChild(m1);
    merge.appendChild(m2);
    f.appendChild(blur);
    f.appendChild(merge);
    defs.appendChild(f);
  }

  function cloneShape(card) {
    var tag = card.tagName.toLowerCase();
    var el = document.createElementNS(SVG_NS, tag);
    ["x", "y", "width", "height", "rx", "cx", "cy", "r", "points", "stroke-linejoin"].forEach(function (a) {
      if (card.hasAttribute(a)) el.setAttribute(a, card.getAttribute(a));
    });
    el.setAttribute("pointer-events", "none");
    return el;
  }

  function createFlowController(host) {
    var archKey = host.getAttribute("data-arch-host");
    var svgMarkup = window.ARCH_SVG_DATA && window.ARCH_SVG_DATA[archKey];
    if (!svgMarkup) return null;

    host.innerHTML = svgMarkup;
    var svgEl = host.querySelector("svg");
    if (!svgEl) return null;

    var defs = svgEl.querySelector("defs");
    var orbFilterId = "cometGlow-" + archKey;
    var ringFilterId = "nodeBloom-" + archKey;
    addSoftBlurFilter(defs, orbFilterId, 3.2);
    addSoftBlurFilter(defs, ringFilterId, 5.5);

    var totalSteps = parseInt(svgEl.getAttribute("data-total-steps"), 10) || 1;
    var slideEl = host.closest(".slide");

    var zones = Array.prototype.slice.call(svgEl.querySelectorAll(".arch-zone")).map(function (el) {
      el.style.transition = "opacity 0.5s ease";
      return {
        el: el,
        steps: parseSteps(el.getAttribute("data-phase-steps")),
      };
    });

    var nodes = Array.prototype.slice.call(svgEl.querySelectorAll(".arch-node")).map(function (el) {
      var card = el.querySelector(".node-card");
      var outerHalo = null;
      var crispBorder = null;
      var ripple = null;
      var shapeKind = card ? card.tagName.toLowerCase() : "";
      var meta = {};
      if (card) {
        var pal = accentPalette(card.getAttribute("stroke"));

        if (shapeKind === "rect") {
          meta = {
            x: parseFloat(card.getAttribute("x")) || 0,
            y: parseFloat(card.getAttribute("y")) || 0,
            w: parseFloat(card.getAttribute("width")) || 0,
            h: parseFloat(card.getAttribute("height")) || 0,
            rx: parseFloat(card.getAttribute("rx")) || 14,
          };
        } else if (shapeKind === "circle") {
          meta = {
            cx: parseFloat(card.getAttribute("cx")) || 0,
            cy: parseFloat(card.getAttribute("cy")) || 0,
            r: parseFloat(card.getAttribute("r")) || 24,
          };
        }

        if (shapeKind === "rect" || shapeKind === "circle") {
          ripple = cloneShape(card);
          ripple.setAttribute("fill", "none");
          ripple.setAttribute("stroke", pal.glow);
          ripple.setAttribute("stroke-width", "2.6");
          ripple.style.opacity = "0";
          card.parentNode.insertBefore(ripple, card);
        }

        outerHalo = cloneShape(card);
        outerHalo.setAttribute("fill", pal.tint);
        outerHalo.setAttribute("fill-opacity", "0.36");
        outerHalo.setAttribute("stroke", pal.glow);
        outerHalo.setAttribute("stroke-width", "3.4");
        outerHalo.setAttribute("filter", "url(#" + ringFilterId + ")");
        outerHalo.style.opacity = "0";
        card.parentNode.insertBefore(outerHalo, card.nextSibling);

        crispBorder = cloneShape(card);
        crispBorder.setAttribute("fill", "none");
        crispBorder.setAttribute("stroke", pal.stroke);
        crispBorder.setAttribute("stroke-width", "2.9");
        crispBorder.style.opacity = "0";
        card.parentNode.insertBefore(crispBorder, outerHalo.nextSibling);
      }
      var stepList = parseSteps(el.getAttribute("data-steps"));
      return {
        steps: stepList,
        firstStep: stepList.length ? Math.min.apply(null, stepList) : 999,
        outerHalo: outerHalo,
        crispBorder: crispBorder,
        ripple: ripple,
        shapeKind: shapeKind,
        meta: meta,
      };
    });

    var edges = Array.prototype.slice
      .call(svgEl.querySelectorAll(".arch-edge"))
      .map(function (el) {
        var paths = el.querySelectorAll("path");
        var srcPath = paths.length > 1 ? paths[1] : paths[0];
        if (!srcPath) return null;

        if (paths.length > 1) {
          paths[0].style.opacity = "0.45";
          paths[0].style.strokeWidth = "2";
          paths[1].style.animation = "none";
          paths[1].style.strokeDasharray = "none";
          paths[1].style.strokeWidth = "1.8";
          paths[1].style.opacity = "0.26";
        } else {
          paths[0].style.opacity = "0.35";
        }

        var len = 0;
        try {
          len = srcPath.getTotalLength();
        } catch (_e) {
          len = 100;
        }
        var color = edgeColorForClass(srcPath.getAttribute("class") || "");

        var wireGlow = document.createElementNS(SVG_NS, "path");
        wireGlow.setAttribute("d", srcPath.getAttribute("d"));
        wireGlow.setAttribute("fill", "none");
        wireGlow.setAttribute("stroke", color);
        wireGlow.setAttribute("stroke-width", "2.6");
        wireGlow.setAttribute("stroke-linecap", "round");
        wireGlow.setAttribute("stroke-linejoin", "round");
        wireGlow.style.opacity = "0";
        wireGlow.style.pointerEvents = "none";
        el.appendChild(wireGlow);

        var cometGroup = document.createElementNS(SVG_NS, "g");
        cometGroup.setAttribute("pointer-events", "none");
        cometGroup.style.opacity = "0";

        var tailDots = [];
        for (var k = TAIL_COUNT; k >= 1; k -= 1) {
          var ratio = 1 - k / (TAIL_COUNT + 1);
          var dot = document.createElementNS(SVG_NS, "circle");
          dot.setAttribute("r", (1.3 + ratio * 3.1).toFixed(2));
          dot.setAttribute("fill", color);
          dot.setAttribute("fill-opacity", (0.14 + ratio * 0.56).toFixed(2));
          cometGroup.appendChild(dot);
          tailDots.push({ el: dot, lag: k * TAIL_SPACING });
        }

        var headGroup = document.createElementNS(SVG_NS, "g");
        var aura = document.createElementNS(SVG_NS, "circle");
        aura.setAttribute("r", "11.5");
        aura.setAttribute("fill", color);
        aura.setAttribute("fill-opacity", "0.32");
        aura.setAttribute("filter", "url(#" + orbFilterId + ")");
        var core = document.createElementNS(SVG_NS, "circle");
        core.setAttribute("r", "5.0");
        core.setAttribute("fill", color);
        var hot = document.createElementNS(SVG_NS, "circle");
        hot.setAttribute("r", "2.2");
        hot.setAttribute("fill", "#FFFFFF");
        headGroup.appendChild(aura);
        headGroup.appendChild(core);
        headGroup.appendChild(hot);
        cometGroup.appendChild(headGroup);
        el.appendChild(cometGroup);

        var fwdSteps = parseSteps(el.getAttribute("data-steps"));
        var revSteps = parseSteps(el.getAttribute("data-reverse-steps"));
        var allEdgeSteps = fwdSteps.concat(revSteps);
        return {
          steps: fwdSteps,
          reverseSteps: revSteps,
          firstStep: allEdgeSteps.length ? Math.min.apply(null, allEdgeSteps) : 999,
          srcPath: srcPath,
          wireGlow: wireGlow,
          cometGroup: cometGroup,
          headGroup: headGroup,
          tailDots: tailDots,
          len: len,
        };
      })
      .filter(Boolean);

    var stepTimings = [];
    var totalCycleMs = 0;
    for (var s = 1; s <= totalSteps; s += 1) {
      var maxLen = 0;
      for (var ei = 0; ei < edges.length; ei += 1) {
        if (edges[ei].steps.indexOf(s) !== -1 || edges[ei].reverseSteps.indexOf(s) !== -1) {
          if (edges[ei].len > maxLen) maxLen = edges[ei].len;
        }
      }
      var dur = maxLen === 0 ? 780 : Math.round(Math.max(840, Math.min(1750, 680 + maxLen * 0.78)));
      stepTimings.push({ step: s, start: totalCycleMs, dur: dur });
      totalCycleMs += dur;
    }

    var rafId = null;
    var startTime = null;
    var pausedElapsed = null;
    var isPaused = false;
    var wasActive = false;

    function locateStep(elapsedMs) {
      var mod = ((elapsedMs % totalCycleMs) + totalCycleMs) % totalCycleMs;
      for (var i = 0; i < stepTimings.length; i += 1) {
        var st = stepTimings[i];
        if (mod < st.start + st.dur) {
          return { stepNum: st.step, t: (mod - st.start) / st.dur };
        }
      }
      var last = stepTimings[stepTimings.length - 1];
      return { stepNum: last.step, t: 0.99 };
    }

    function renderAt(elapsedMs) {
      var loc = locateStep(elapsedMs);
      var stepNum = loc.stepNum;
      var t = loc.t;
      var isLastStep = stepNum === totalSteps;
      var nextStepNum = isLastStep ? -1 : stepNum + 1;

      for (var z = 0; z < zones.length; z += 1) {
        var zn = zones[z];
        var inPhase = zn.steps.indexOf(stepNum) !== -1;
        zn.el.style.opacity = inPhase ? "1" : "0.86";
      }

      var currAlpha = t < 0.2 ? smoothstep(t / 0.2) : t < 0.68 ? 1 : 1 - smoothstep((t - 0.68) / 0.32);
      var nextAlpha = !isLastStep && t > 0.72 ? smoothstep((t - 0.72) / 0.28) : 0;

      for (var i = 0; i < nodes.length; i += 1) {
        var n = nodes[i];
        if (!n.outerHalo) continue;
        var isCurr = n.steps.indexOf(stepNum) !== -1;
        var isNext = nextStepNum !== -1 && n.steps.indexOf(nextStepNum) !== -1;
        var visited = n.firstStep < stepNum;

        var a = 0;
        if (isCurr) a = Math.max(a, currAlpha);
        if (isNext) a = Math.max(a, nextAlpha);

        var borderAlpha = Math.max(a, visited ? 0.24 : 0);
        n.outerHalo.style.opacity = (a * 0.88).toFixed(3);
        n.crispBorder.style.opacity = borderAlpha.toFixed(3);

        if (n.ripple && isCurr && t < 0.5) {
          var rp = t / 0.5;
          var pad = rp * 10;
          if (n.shapeKind === "rect") {
            n.ripple.setAttribute("x", (n.meta.x - pad).toFixed(1));
            n.ripple.setAttribute("y", (n.meta.y - pad).toFixed(1));
            n.ripple.setAttribute("width", (n.meta.w + pad * 2).toFixed(1));
            n.ripple.setAttribute("height", (n.meta.h + pad * 2).toFixed(1));
            n.ripple.setAttribute("rx", (n.meta.rx + pad * 0.5).toFixed(1));
          } else if (n.shapeKind === "circle") {
            n.ripple.setAttribute("r", (n.meta.r + pad).toFixed(1));
          }
          n.ripple.style.opacity = ((1 - smoothstep(rp)) * 0.58).toFixed(3);
        } else if (n.ripple) {
          n.ripple.style.opacity = "0";
        }
      }

      for (var j = 0; j < edges.length; j += 1) {
        var e = edges[j];
        var isFwd = e.steps.indexOf(stepNum) !== -1;
        var isRev = e.reverseSteps.indexOf(stepNum) !== -1;
        var edgeVisited = e.firstStep < stepNum;

        if ((isFwd || isRev) && t >= 0.05 && t <= 0.96) {
          var u = (t - 0.05) / 0.91;
          var p = easeInOutSine(u);
          var headDist = isRev ? (1 - p) * e.len : p * e.len;
          var alpha =
            u < 0.12 ? smoothstep(u / 0.12) : u > 0.88 ? 1 - smoothstep((u - 0.88) / 0.12) : 1;

          var headPt = e.srcPath.getPointAtLength(headDist);
          e.headGroup.setAttribute(
            "transform",
            "translate(" + headPt.x.toFixed(2) + "," + headPt.y.toFixed(2) + ")"
          );

          for (var d = 0; d < e.tailDots.length; d += 1) {
            var td = e.tailDots[d];
            var tdDist = isRev ? headDist + td.lag : headDist - td.lag;
            if (tdDist >= 0 && tdDist <= e.len) {
              var pt = e.srcPath.getPointAtLength(tdDist);
              td.el.setAttribute("cx", pt.x.toFixed(2));
              td.el.setAttribute("cy", pt.y.toFixed(2));
              td.el.style.display = "";
            } else {
              td.el.style.display = "none";
            }
          }

          e.cometGroup.style.opacity = alpha.toFixed(3);
          e.wireGlow.style.opacity = Math.max(alpha * 0.65, edgeVisited ? 0.34 : 0).toFixed(3);
        } else {
          e.cometGroup.style.opacity = "0";
          e.wireGlow.style.opacity = edgeVisited ? "0.32" : "0";
        }
      }
    }

    function stopAndReset() {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      startTime = null;
      pausedElapsed = null;
      isPaused = false;
      renderAt(stepTimings[0].dur * 0.25);
    }

    function tick(now) {
      if (!slideEl || !slideEl.classList.contains("active")) {
        stopAndReset();
        return;
      }
      if (isPaused) {
        rafId = null;
        return;
      }
      if (startTime === null) {
        startTime = pausedElapsed !== null ? now - pausedElapsed : now;
        pausedElapsed = null;
      }
      renderAt(now - startTime);
      rafId = window.requestAnimationFrame(tick);
    }

    function togglePause() {
      if (!slideEl || !slideEl.classList.contains("active")) return false;
      if (!isPaused) {
        isPaused = true;
        if (startTime !== null) {
          pausedElapsed = window.performance.now() - startTime;
        }
        if (rafId !== null) {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
      } else {
        isPaused = false;
        startTime = null;
        rafId = window.requestAnimationFrame(tick);
      }
      return isPaused;
    }

    function startFromBeginning() {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      startTime = null;
      pausedElapsed = null;
      isPaused = false;
      renderAt(stepTimings[0].dur * 0.1);
      rafId = window.requestAnimationFrame(tick);
    }

    function sync() {
      var isNowActive = !!(slideEl && slideEl.classList.contains("active"));
      if (isNowActive && !wasActive) {
        wasActive = true;
        startFromBeginning();
      } else if (!isNowActive && wasActive) {
        wasActive = false;
        stopAndReset();
      }
    }

    renderAt(stepTimings[0].dur * 0.25);

    return { sync: sync, togglePause: togglePause };
  }

  function init() {
    var hosts = Array.prototype.slice.call(document.querySelectorAll("[data-arch-host]"));
    hosts.forEach(function (host) {
      var ctrl = createFlowController(host);
      if (ctrl) controllers.push(ctrl);
    });

    function syncAll() {
      controllers.forEach(function (c) {
        c.sync();
      });
    }

    document.addEventListener("keydown", function (ev) {
      if (ev.target && /INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
      if (ev.key === "p" || ev.key === "P") {
        controllers.forEach(function (c) {
          c.togglePause();
        });
      }
    });

    window.ArchFlow = {
      togglePause: function () {
        controllers.forEach(function (c) {
          c.togglePause();
        });
      },
    };

    var observer = new MutationObserver(syncAll);
    Array.prototype.slice.call(document.querySelectorAll(".slide")).forEach(function (sl) {
      observer.observe(sl, { attributes: true, attributeFilter: ["class"] });
    });

    syncAll();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
