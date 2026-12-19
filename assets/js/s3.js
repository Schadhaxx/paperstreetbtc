
// Back to top
const topBtn = document.getElementById('backToTop');
const topOwl = document.getElementById('topOwl');
function sizeTopOwl() {
  if (!topBtn || !topOwl) return;
  topOwl.style.setProperty('--top-btn-w', topBtn.offsetWidth + 'px');
  topOwl.style.setProperty('--top-btn-h', topBtn.offsetHeight + 'px');
}
sizeTopOwl();
window.addEventListener('resize', sizeTopOwl);
window.addEventListener('load', sizeTopOwl);
// Passive + rAF-coalesced + cached state: style writes only when the
// shown/hidden state actually flips, never on every scroll event.
let topShown = null, topRaf = 0;
function syncTopBtn() {
  topRaf = 0;
  if (!topBtn) return;
  const on = window.scrollY > 400;
  if (on === topShown) return;
  topShown = on;
  topBtn.style.opacity = on ? '1' : '0';
  topBtn.style.pointerEvents = on ? 'auto' : 'none';
  if (topOwl) { topOwl.style.opacity = on ? '1' : '0'; topOwl.style.pointerEvents = on ? 'auto' : 'none'; }
}
window.addEventListener('scroll', () => {
  if (!topRaf) topRaf = requestAnimationFrame(syncTopBtn);
}, { passive: true });
syncTopBtn();
topOwl?.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
topBtn?.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
