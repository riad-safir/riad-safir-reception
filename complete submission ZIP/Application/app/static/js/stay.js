(function () {
  var form = document.getElementById("book-form");
  var nightsEl = document.getElementById("book-nights");
  var top = document.getElementById("site-top");
  if (top) {
    var ticking = false;
    var lastY = window.scrollY;
    var hidden = false;
    var setHidden = function (next) {
      if (hidden === next) return;
      hidden = next;
      top.classList.toggle("is-hidden", next);
    };
    var onScroll = function () {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () {
        var y = window.scrollY;
        top.classList.toggle("is-scrolled", y > 10);
        if (y < 48) setHidden(false);
        else if (y > lastY + 6) setHidden(true);
        else if (y < lastY - 6) setHidden(false);
        lastY = y;
        ticking = false;
      });
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener(
      "mousemove",
      function (e) {
        if (e.clientY < 32) setHidden(false);
      },
      { passive: true }
    );
  }
  if (!form || !nightsEl) return;

  var checkIn = form.querySelector('input[name="check_in"]');
  var checkOut = form.querySelector('input[name="check_out"]');

  function sync() {
    if (!checkIn.value || !checkOut.value) {
      nightsEl.textContent = "";
      return;
    }
    var a = new Date(checkIn.value + "T00:00:00");
    var b = new Date(checkOut.value + "T00:00:00");
    var days = Math.round((b - a) / 86400000);
    if (days < 1) {
      nightsEl.textContent = "Pick a later check-out";
      return;
    }
    nightsEl.textContent = days + " night" + (days === 1 ? "" : "s");
    if (checkOut.min !== undefined) checkOut.min = checkIn.value;
  }

  checkIn.addEventListener("change", sync);
  checkOut.addEventListener("change", sync);
  sync();
})();
