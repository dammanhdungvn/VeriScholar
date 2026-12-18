(function () {
  "use strict";

  var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
  var statusEl = document.getElementById("deck-status");
  var timerEl = document.getElementById("deck-timer");
  var gridOverlay = document.getElementById("slide-grid-overlay");
  var backupOverlay = document.getElementById("qa-backup-overlay");
  var notesBar = document.getElementById("speaker-notes-bar");
  var notesText = document.getElementById("speaker-notes-text");
  var gridContainer = document.getElementById("grid-cards");
  var currentIndex = 0;
  var remainingSeconds = 15 * 60;
  var timerHandle = null;

  function updateScale() {
    var scaleX = window.innerWidth / 1920;
    var scaleY = window.innerHeight / 1080;
    var scale = Math.min(scaleX, scaleY);
    document.documentElement.style.setProperty("--deck-scale", String(scale));
  }

  function formatClock(totalSeconds) {
    var mins = Math.floor(totalSeconds / 60);
    var secs = totalSeconds % 60;
    return (mins < 10 ? "0" : "") + mins + ":" + (secs < 10 ? "0" : "") + secs;
  }

  function renderTimer() {
    if (!timerEl) return;
    timerEl.textContent = formatClock(remainingSeconds);
    if (remainingSeconds <= 180) {
      timerEl.classList.add("warning");
    } else {
      timerEl.classList.remove("warning");
    }
  }

  function goTo(index) {
    if (!slides.length) return;
    var bounded = Math.max(0, Math.min(slides.length - 1, index));
    currentIndex = bounded;
    for (var i = 0; i < slides.length; i += 1) {
      if (i === bounded) {
        slides[i].classList.add("active");
      } else {
        slides[i].classList.remove("active");
      }
    }
    if (statusEl) {
      statusEl.textContent = bounded + 1 + " / " + slides.length;
    }
    if (notesText) {
      notesText.textContent = slides[bounded].getAttribute("data-notes") || "";
    }
    try {
      window.history.replaceState(null, "", "#slide-" + (bounded + 1));
    } catch (_err) {
      window.location.hash = "slide-" + (bounded + 1);
    }
    syncGridActive();
  }

  function next() {
    goTo(currentIndex + 1);
  }

  function prev() {
    goTo(currentIndex - 1);
  }

  function buildGrid() {
    if (!gridContainer) return;
    gridContainer.innerHTML = "";
    slides.forEach(function (slide, idx) {
      var titleNode = slide.querySelector(".slide-title, .cover-title, .thankyou-big");
      var label = titleNode ? titleNode.textContent.trim() : "Slide " + (idx + 1);
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "grid-card" + (idx === currentIndex ? " current" : "");
      btn.innerHTML =
        '<div class="grid-card-num">Slide ' +
        (idx + 1) +
        " / " +
        slides.length +
        '</div><div class="grid-card-title"></div>';
      btn.querySelector(".grid-card-title").textContent = label;
      btn.addEventListener("click", function () {
        goTo(idx);
        toggleGrid(false);
      });
      gridContainer.appendChild(btn);
    });
  }

  function syncGridActive() {
    if (!gridContainer) return;
    var cards = gridContainer.querySelectorAll(".grid-card");
    for (var i = 0; i < cards.length; i += 1) {
      cards[i].classList.toggle("current", i === currentIndex);
    }
  }

  function toggleGrid(forceState) {
    if (!gridOverlay) return;
    var nextOpen = typeof forceState === "boolean" ? forceState : !gridOverlay.classList.contains("open");
    if (nextOpen && backupOverlay) backupOverlay.classList.remove("open");
    gridOverlay.classList.toggle("open", nextOpen);
  }

  function toggleBackup(forceState) {
    if (!backupOverlay) return;
    var nextOpen = typeof forceState === "boolean" ? forceState : !backupOverlay.classList.contains("open");
    if (nextOpen && gridOverlay) gridOverlay.classList.remove("open");
    backupOverlay.classList.toggle("open", nextOpen);
  }

  function toggleNotes(forceState) {
    if (!notesBar) return;
    var nextOpen = typeof forceState === "boolean" ? forceState : !notesBar.classList.contains("open");
    notesBar.classList.toggle("open", nextOpen);
  }

  function toggleTimer() {
    if (timerHandle) {
      window.clearInterval(timerHandle);
      timerHandle = null;
      return;
    }
    timerHandle = window.setInterval(function () {
      if (remainingSeconds > 0) {
        remainingSeconds -= 1;
        renderTimer();
      } else {
        window.clearInterval(timerHandle);
        timerHandle = null;
      }
    }, 1000);
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      if (document.documentElement.requestFullscreen) {
        document.documentElement.requestFullscreen();
      }
    } else if (document.exitFullscreen) {
      document.exitFullscreen();
    }
  }

  var controlsHideTimer = null;
  function syncFullscreenState() {
    var isFs = Boolean(document.fullscreenElement || document.webkitFullscreenElement);
    document.body.classList.toggle("is-fullscreen", isFs);
    if (!isFs) {
      document.body.classList.remove("show-controls");
    }
  }

  document.addEventListener("fullscreenchange", syncFullscreenState);
  document.addEventListener("webkitfullscreenchange", syncFullscreenState);
  document.addEventListener("mousemove", function (ev) {
    if (!document.body.classList.contains("is-fullscreen")) return;
    if (window.innerHeight - ev.clientY <= 64) {
      document.body.classList.add("show-controls");
      if (controlsHideTimer) window.clearTimeout(controlsHideTimer);
      controlsHideTimer = window.setTimeout(function () {
        document.body.classList.remove("show-controls");
      }, 2200);
    }
  });

  function printDeck() {
    window.print();
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.target && /INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
    var isGridOpen = gridOverlay && gridOverlay.classList.contains("open");
    var isBackupOpen = backupOverlay && backupOverlay.classList.contains("open");
    if (isGridOpen || isBackupOpen) {
      if (ev.key === "Escape") {
        ev.preventDefault();
        toggleGrid(false);
        toggleBackup(false);
      } else if (isGridOpen && (ev.key === "g" || ev.key === "G")) {
        ev.preventDefault();
        toggleGrid(false);
      } else if (isBackupOpen && (ev.key === "b" || ev.key === "B")) {
        ev.preventDefault();
        toggleBackup(false);
      }
      return;
    }
    var onInteractiveCtrl =
      ev.target && ev.target.closest && ev.target.closest("button, a");
    if (onInteractiveCtrl && (ev.key === " " || ev.key === "Enter")) {
      return;
    }
    if (ev.key === "ArrowRight" || ev.key === " " || ev.key === "PageDown") {
      ev.preventDefault();
      next();
    } else if (ev.key === "ArrowLeft" || ev.key === "PageUp") {
      ev.preventDefault();
      prev();
    } else if (ev.key === "Home") {
      ev.preventDefault();
      goTo(0);
    } else if (ev.key === "End") {
      ev.preventDefault();
      goTo(slides.length - 1);
    } else if (ev.key === "g" || ev.key === "G") {
      ev.preventDefault();
      toggleGrid();
    } else if (ev.key === "b" || ev.key === "B") {
      ev.preventDefault();
      toggleBackup();
    } else if (ev.key === "n" || ev.key === "N") {
      ev.preventDefault();
      toggleNotes();
    } else if (ev.key === "t" || ev.key === "T") {
      ev.preventDefault();
      toggleTimer();
    } else if (ev.key === "f" || ev.key === "F") {
      ev.preventDefault();
      toggleFullscreen();
    }
  });

  document.querySelectorAll("[data-deck-action]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var action = btn.getAttribute("data-deck-action");
      if (action === "prev") prev();
      else if (action === "next") next();
      else if (action === "grid") toggleGrid();
      else if (action === "backup") toggleBackup();
      else if (action === "notes") toggleNotes();
      else if (action === "timer") toggleTimer();
      else if (action === "fullscreen") toggleFullscreen();
      else if (action === "print") printDeck();
    });
  });

  window.addEventListener("resize", updateScale);
  updateScale();
  buildGrid();
  renderTimer();

  var hashMatch = window.location.hash.match(/^#slide-(\d+)$/);
  var initialIdx = hashMatch ? parseInt(hashMatch[1], 10) - 1 : 0;
  goTo(isNaN(initialIdx) ? 0 : initialIdx);

  window.SlideDeck = {
    next: next,
    prev: prev,
    goTo: goTo,
    toggleGrid: toggleGrid,
    toggleBackup: toggleBackup,
    toggleTimer: toggleTimer,
    toggleFullscreen: toggleFullscreen,
    printDeck: printDeck,
  };
})();
