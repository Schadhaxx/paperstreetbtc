/* Floating Light/Dark pill beside the Top button.
   Mounts on pages that include this script (index, screener, clock).
   On the homepage it sits beside #backToTop; screener and clock have no
   Top button, so the pill stands alone at bottom-left there. Recap does
   not include this script (its own fabs live there), so it never mounts
   there. Opt-in only: no prefers-color-scheme. Text label only — no
   sun/moon icon. The pill is ALWAYS visible. Top keeps its own scroll
   show/hide (s3.js). Top is shifted right by --ps-theme-pill-slot so
   they sit side by side when Top appears, with no layout jump while
   Top is hidden. */
(function () {
  window.psC = window.psC || function (d, l) {
    return document.documentElement.getAttribute("data-theme") === "light" ? l : d;
  };
  function isLight() {
    return document.documentElement.getAttribute("data-theme") === "light";
  }
  function sync(btn) {
    var on = isLight();
    btn.textContent = on ? "Dark" : "Light";
    btn.setAttribute("aria-label", on ? "Switch to dark mode" : "Switch to light mode");
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  }
  function go() {
    var u = new URL(location.href);
    u.searchParams.set("theme", isLight() ? "dark" : "light");
    location.href = u.toString();
  }
  function sizeSlot(btn) {
    var gap = 0.6 * 16;
    var w = Math.ceil(btn.getBoundingClientRect().width + gap);
    document.documentElement.style.setProperty("--ps-theme-pill-slot", w + "px");
  }
  function mount() {
    if (document.getElementById("psThemePill")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ps-theme-pill";
    btn.id = "psThemePill";
    sync(btn);
    btn.addEventListener("click", go);
    document.body.appendChild(btn);
    sizeSlot(btn);
    /* Polish Dec20: on narrow/short viewports hide while overlapping cards (Home 390, Desk landscape) instead of covering content. Docked Desk pill (absolute) is exempt via offsetParent check on position. */
    var guard=false;
    function upd(){
      var small=window.innerWidth<=760||window.innerHeight<=500;
      var hide=false;
      if(small&&getComputedStyle(btn).position==='fixed'){
        var r=btn.getBoundingClientRect();
        var els=document.querySelectorAll('.card,.cards,.pulse-card,.tile,table,.chart-card,details.more,.ta-panel');
        for(var i=0;i<els.length;i++){var q=els[i].getBoundingClientRect();
          if(q.width&&q.height&&q.left<r.right&&q.right>r.left&&q.top<r.bottom&&q.bottom>r.top){hide=true;break;}}
      }
      btn.classList.toggle('ps-pill-hide',hide);
    }
    function onS(){if(guard)return;guard=true;requestAnimationFrame(function(){guard=false;upd();});}
    addEventListener('scroll',onS,{passive:true});addEventListener('resize',onS);upd();
    if('MutationObserver'in window)new MutationObserver(onS).observe(document.body,{childList:true,subtree:true});
    window.addEventListener("resize", function () { sizeSlot(btn); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
