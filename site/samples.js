// Rotates the homepage's sample summaries. Without this script the first one shows on its own.
(() => {
  const root = document.getElementById("sample");
  if (!root) return;
  document.documentElement.classList.add("js");
  const slides = [...root.querySelectorAll(".slide")];
  const dots = [...root.querySelectorAll(".dot")];
  const dotsBox = root.querySelector(".dots");
  if (slides.length < 2 || dots.length !== slides.length) return;
  dotsBox.hidden = false;

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const STEP = 8000;
  let i = 0;
  let timer = 0;
  let paused = false;

  function show(n) {
    i = (n + slides.length) % slides.length;
    slides.forEach((s, k) => {
      const on = k === i;
      s.classList.toggle("is-active", on);
      s.toggleAttribute("aria-hidden", !on);
      s.inert = !on;
    });
    dots.forEach((d, k) => {
      if (k === i) {
        d.setAttribute("aria-current", "true");
        // Restart the progress bar.
        const bar = d.querySelector("span");
        bar.style.animation = "none";
        void bar.offsetWidth;
        bar.style.animation = "";
      } else {
        d.removeAttribute("aria-current");
      }
    });
    schedule();
  }

  function schedule() {
    clearTimeout(timer);
    if (still.matches || paused) return;
    timer = setTimeout(() => show(i + 1), remaining ?? STEP);
    started = Date.now();
    remaining = null;
  }

  let started = Date.now();
  let remaining = null;
  function pause() {
    if (paused) return;
    paused = true;
    root.classList.add("paused");
    clearTimeout(timer);
    remaining = Math.max(0, STEP - (Date.now() - started));
  }
  function resume() {
    if (!paused) return;
    paused = false;
    root.classList.remove("paused");
    schedule();
  }

  root.style.setProperty("--rotate", STEP + "ms");
  dots.forEach((d, k) => d.addEventListener("click", () => { remaining = null; show(k); }));
  root.addEventListener("mouseenter", pause);
  root.addEventListener("mouseleave", resume);
  root.addEventListener("focusin", pause);
  root.addEventListener("focusout", (e) => { if (!root.contains(e.relatedTarget)) resume(); });
  document.addEventListener("visibilitychange", () => (document.hidden ? pause() : resume()));
  still.addEventListener?.("change", schedule);
  show(0);
})();
