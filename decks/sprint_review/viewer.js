// Viewer for the bundled sprint review deck. Arrow keys, space and Page Up/Down move between slides,
// N shows the speaker notes, the address keeps the slide number (#slide-3). Printing gives one slide per page.
(function () {
  var slides = Array.prototype.slice.call(document.querySelectorAll('#deck > section'));
  var notes = document.getElementById('notes');
  var counter = document.getElementById('counter');
  var current = 0;
  slides.forEach(function (s, i) {
    var pg = s.querySelector('.pg');
    if (pg) pg.textContent = String(i + 1);
  });
  function fit() {
    var scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    slides.forEach(function (s) { s.style.transform = 'translate(-50%, -50%) scale(' + scale + ')'; });
  }
  function show(n) {
    current = Math.max(0, Math.min(slides.length - 1, n));
    slides.forEach(function (s, i) { s.classList.toggle('on', i === current); });
    var aside = slides[current].querySelector('aside');
    notes.textContent = aside ? aside.textContent : '';
    counter.textContent = (current + 1) + ' / ' + slides.length;
    if (location.hash !== '#slide-' + (current + 1)) history.replaceState(null, '', '#slide-' + (current + 1));
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') { show(current + 1); e.preventDefault(); }
    else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { show(current - 1); e.preventDefault(); }
    else if (e.key === 'Home') show(0);
    else if (e.key === 'End') show(slides.length - 1);
    else if (e.key === 'n' || e.key === 'N') notes.classList.toggle('on');
  });
  document.addEventListener('click', function (e) {
    if (e.target.closest('#notes')) return;
    show(current + (e.clientX > window.innerWidth / 3 ? 1 : -1));
  });
  window.addEventListener('resize', fit);
  var m = /^#slide-(\d+)$/.exec(location.hash);
  fit();
  show(m ? parseInt(m[1], 10) - 1 : 0);
})();
