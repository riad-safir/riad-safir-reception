(function () {
  var dialog = document.getElementById("gallery-dialog");
  var image = document.getElementById("gallery-image");
  var caption = document.getElementById("gallery-caption");
  var count = document.getElementById("gallery-count");
  var thumbs = document.getElementById("gallery-thumbs");
  var closeBtn = document.getElementById("gallery-close");
  var prevBtn = document.getElementById("gallery-prev");
  var nextBtn = document.getElementById("gallery-next");
  if (!dialog || !image) return;

  var items = [];
  var index = 0;

  function addItem(item) {
    if (!item) return;
    var src = typeof item === "string" ? item : item.src;
    if (!src) return;
    for (var i = 0; i < items.length; i++) {
      if (items[i].src === src) return;
    }
    items.push({
      src: src,
      label: (item && item.label) || (item && item.alt) || "Photo",
    });
  }

  var seed = document.getElementById("gallery-sources");
  if (seed) {
    try {
      JSON.parse(seed.textContent).forEach(addItem);
    } catch (e) {}
  }

  document.querySelectorAll("[data-gallery-open]").forEach(function (el) {
    var src = el.getAttribute("data-gallery-src");
    if (!src) {
      var nested = el.querySelector("img");
      src = nested ? nested.getAttribute("src") : null;
    }
    addItem({
      src: src,
      label: el.getAttribute("data-gallery-label") || el.getAttribute("aria-label") || "Photo",
    });
    el.addEventListener("click", function () {
      var chosen = el.getAttribute("data-gallery-src");
      if (!chosen) {
        var nested = el.querySelector("img");
        chosen = nested ? nested.getAttribute("src") : null;
      }
      index = 0;
      for (var i = 0; i < items.length; i++) {
        if (items[i].src === chosen) {
          index = i;
          break;
        }
      }
      show(index);
      if (typeof dialog.showModal === "function") dialog.showModal();
    });
  });

  function renderThumbs() {
    if (!thumbs) return;
    thumbs.innerHTML = "";
    items.forEach(function (item, i) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "gallery-thumb" + (i === index ? " is-active" : "");
      btn.setAttribute("aria-label", item.label);
      var img = document.createElement("img");
      img.src = item.src;
      img.alt = "";
      btn.appendChild(img);
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        show(i);
      });
      thumbs.appendChild(btn);
    });
  }

  function show(i) {
    if (!items.length) return;
    index = (i + items.length) % items.length;
    var item = items[index];
    image.src = item.src;
    image.alt = item.label;
    if (caption) caption.textContent = item.label;
    if (count) count.textContent = index + 1 + " / " + items.length;
    renderThumbs();
  }

  if (closeBtn) {
    closeBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      dialog.close();
    });
  }
  if (prevBtn) {
    prevBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      show(index - 1);
    });
  }
  if (nextBtn) {
    nextBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      show(index + 1);
    });
  }

  dialog.addEventListener("click", function (e) {
    if (e.target === dialog) dialog.close();
  });

  document.addEventListener("keydown", function (e) {
    if (!dialog.open) return;
    if (e.key === "ArrowLeft") show(index - 1);
    if (e.key === "ArrowRight") show(index + 1);
    if (e.key === "Escape") dialog.close();
  });
})();
