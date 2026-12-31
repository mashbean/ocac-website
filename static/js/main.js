/* ==========================================================================
   OCAC — Main JavaScript
   Features: mobile menu, scroll header, back-to-top, fade-in,
             year filter, image lightbox
   ========================================================================== */
(function() {
  'use strict';

  // ---------- Mobile Menu ----------
  var toggle = document.querySelector('.menu-toggle');
  var nav = document.getElementById('site-nav');
  var overlay = document.querySelector('.nav-overlay');

  function closeDrawer() {
    if (!toggle || !nav) return;
    toggle.setAttribute('aria-expanded', 'false');
    nav.classList.remove('is-open');
    if (overlay) overlay.classList.remove('is-active');
    document.body.classList.remove('drawer-open');
  }

  function openDrawer() {
    if (!toggle || !nav) return;
    toggle.setAttribute('aria-expanded', 'true');
    nav.classList.add('is-open');
    if (overlay) overlay.classList.add('is-active');
    document.body.classList.add('drawer-open');
  }

  if (toggle && nav) {
    toggle.addEventListener('click', function() {
      var expanded = this.getAttribute('aria-expanded') === 'true';
      if (expanded) closeDrawer(); else openDrawer();
    });
  }
  if (overlay) overlay.addEventListener('click', closeDrawer);
  // Close on link tap inside drawer
  nav && nav.querySelectorAll('a').forEach(function(a) {
    a.addEventListener('click', function() {
      if (window.matchMedia('(max-width: 640px)').matches) closeDrawer();
    });
  });
  // Close on Escape
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' && nav && nav.classList.contains('is-open')) closeDrawer();
  });

  // ---------- Scroll: header shadow ----------
  var header = document.getElementById('site-header');
  var lastScroll = 0;
  if (header) {
    window.addEventListener('scroll', function() {
      if (window.scrollY > 10) {
        header.classList.add('scrolled');
      } else {
        header.classList.remove('scrolled');
      }
      lastScroll = window.scrollY;
    }, { passive: true });
  }

  // ---------- Back to Top ----------
  var btn = document.createElement('button');
  btn.className = 'back-to-top';
  btn.innerHTML = '↑';
  btn.setAttribute('aria-label', 'Back to top');
  document.body.appendChild(btn);

  window.addEventListener('scroll', function() {
    btn.classList.toggle('is-visible', window.scrollY > 500);
  }, { passive: true });

  btn.addEventListener('click', function() {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  // ---------- Fade-in Animation ----------
  var observer = new IntersectionObserver(function(entries) {
    entries.forEach(function(entry) {
      if (entry.isIntersecting) {
        entry.target.style.opacity = '1';
        entry.target.style.transform = 'translateY(0)';
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });

  document.querySelectorAll('.item-card').forEach(function(card, i) {
    card.style.opacity = '0';
    card.style.transform = 'translateY(16px)';
    card.style.transition = 'opacity 0.5s cubic-bezier(0.25,0.1,0.25,1) ' + (i % 4) * 0.06 + 's, transform 0.5s cubic-bezier(0.25,0.1,0.25,1) ' + (i % 4) * 0.06 + 's';
    observer.observe(card);
  });

  // ---------- Archive Year Switcher ----------
  // 年份記在網址的 #2016，因此可分享、可用新分頁開啟，返回時也會回到同一年
  var switcher = document.getElementById('year-switcher');
  var swLinks = switcher ? Array.prototype.slice.call(switcher.querySelectorAll('.year-link')) : [];
  if (swLinks.length) {
    var swStage = document.getElementById('year-stage');
    var swIdx   = -1;

    var indexFromHash = function() {
      var year = window.location.hash.slice(1);
      for (var i = 0; i < swLinks.length; i++) {
        if (swLinks[i].dataset.year === year) return i;
      }
      return -1;
    };

    // Keep the selected year visible inside the scrollable list
    var revealYear = function() {
      var link = swLinks[swIdx];
      var box  = switcher.getBoundingClientRect();
      var rect = link.getBoundingClientRect();
      switcher.scrollLeft += rect.left - box.left - (box.width - rect.width) / 2;
    };

    var swShow = function(idx) {
      if (idx === swIdx) return;
      var outgoing = swStage.querySelector('.year-section.is-active');
      var incoming = document.getElementById('year-' + swLinks[idx].dataset.year);
      if (!incoming) return;

      if (outgoing) {
        outgoing.classList.remove('is-active');
        outgoing.classList.add('is-leaving');
        setTimeout(function() { outgoing.classList.remove('is-leaving'); }, 220);
      }
      incoming.classList.remove('is-leaving');
      incoming.classList.add('is-active');

      swLinks.forEach(function(link, i) {
        link.classList.toggle('is-active', i === idx);
        if (i === idx) link.setAttribute('aria-current', 'true');
        else link.removeAttribute('aria-current');
      });
      swIdx = idx;
      revealYear();
      fitCardSmTitles();
    };

    // After a deliberate change, return to the top of the grid if scrolled past it
    var scrollToStage = function() {
      var target = swStage.getBoundingClientRect().top + window.scrollY
        - switcher.getBoundingClientRect().bottom - 20;
      if (window.scrollY > target) window.scrollTo({ top: Math.max(0, target), behavior: 'smooth' });
    };

    swLinks.forEach(function(link, i) {
      link.addEventListener('click', function(e) {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // let the browser open a new tab
        e.preventDefault();
        if (i === swIdx) return;
        history.pushState(null, '', link.getAttribute('href'));
        swShow(i);
        scrollToStage();
      });
    });

    // Back / forward, or a hand-edited address
    var syncFromHash = function() {
      var i = indexFromHash();
      swShow(i === -1 ? 0 : i);
    };
    window.addEventListener('popstate', syncFromHash);
    window.addEventListener('hashchange', syncFromHash);

    // Keyboard left/right navigation (replaces the entry so Back is not flooded)
    document.addEventListener('keydown', function(e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var step = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
      var next = swIdx + step;
      if (!step || next < 0 || next >= swLinks.length) return;
      e.preventDefault();
      history.replaceState(null, '', swLinks[next].getAttribute('href'));
      if (switcher.contains(document.activeElement)) swLinks[next].focus({ preventScroll: true });
      swShow(next);
      scrollToStage();
    });

    window.addEventListener('resize', revealYear);
    syncFromHash();
  }

  // ---------- Image Lightbox ----------
  function createLightbox() {
    var overlay = document.createElement('div');
    overlay.className = 'lightbox-overlay';
    overlay.innerHTML = '<button class="lightbox-close" aria-label="Close">×</button>' +
      '<button class="lightbox-nav lightbox-prev" aria-label="Previous">‹</button>' +
      '<img src="" alt="">' +
      '<button class="lightbox-nav lightbox-next" aria-label="Next">›</button>';
    document.body.appendChild(overlay);

    var img = overlay.querySelector('img');
    var closeBtn = overlay.querySelector('.lightbox-close');
    var prevBtn = overlay.querySelector('.lightbox-prev');
    var nextBtn = overlay.querySelector('.lightbox-next');
    var images = [];
    var currentIndex = 0;

    function open(src, gallery) {
      images = gallery || [src];
      currentIndex = images.indexOf(src);
      if (currentIndex === -1) currentIndex = 0;
      img.src = images[currentIndex];
      overlay.classList.add('is-active');
      document.body.style.overflow = 'hidden';
      updateNav();
    }

    function close() {
      overlay.classList.remove('is-active');
      document.body.style.overflow = '';
    }

    function navigate(dir) {
      currentIndex = (currentIndex + dir + images.length) % images.length;
      img.src = images[currentIndex];
      updateNav();
    }

    function updateNav() {
      var showNav = images.length > 1;
      prevBtn.style.display = showNav ? '' : 'none';
      nextBtn.style.display = showNav ? '' : 'none';
    }

    closeBtn.addEventListener('click', close);
    overlay.addEventListener('click', function(e) {
      if (e.target === overlay) close();
    });
    prevBtn.addEventListener('click', function(e) { e.stopPropagation(); navigate(-1); });
    nextBtn.addEventListener('click', function(e) { e.stopPropagation(); navigate(1); });

    document.addEventListener('keydown', function(e) {
      if (!overlay.classList.contains('is-active')) return;
      if (e.key === 'Escape') close();
      if (e.key === 'ArrowLeft') navigate(-1);
      if (e.key === 'ArrowRight') navigate(1);
    });

    return { open: open };
  }

  var lightbox = createLightbox();

  // Attach to gallery images
  document.querySelectorAll('.article-gallery').forEach(function(gallery) {
    var imgs = gallery.querySelectorAll('img');
    var srcs = Array.prototype.map.call(imgs, function(i) { return i.src; });
    imgs.forEach(function(img) {
      img.addEventListener('click', function() {
        lightbox.open(this.src, srcs);
      });
    });
  });

  // Also attach to article body images (not featured image)
  document.querySelectorAll('.article-body img:not(.article-featured-img)').forEach(function(img) {
    if (img.closest('.article-gallery')) return; // skip gallery images, already handled
    img.style.cursor = 'pointer';
    img.addEventListener('click', function() {
      lightbox.open(this.src);
    });
  });

  // ---------- card-sm: shrink title until info height fits 3:4 image ratio ----------
  function fitCardSmTitles() {
    document.querySelectorAll('.item-card.card-sm').forEach(function(card) {
      var thumb = card.querySelector('.item-thumb');
      var info  = card.querySelector('.item-info');
      var title = card.querySelector('.item-title');
      if (!thumb || !info || !title) return;
      title.style.fontSize = '';
      // Tablet (641–1100px): vertical layout, no height constraint needed
      if (window.matchMedia('(max-width: 1100px)').matches) return;
      // Desktop: horizontal 1:1 layout — info height must not exceed thumb height
      var maxH  = thumb.offsetWidth; // 1:1 ratio
      var fs    = parseFloat(getComputedStyle(title).fontSize);
      var minFs = 12;
      while (info.offsetHeight > maxH && fs > minFs) {
        fs -= 0.5;
        title.style.fontSize = fs + 'px';
      }
    });
  }

  window.addEventListener('load', fitCardSmTitles);
  var fitTimer;
  window.addEventListener('resize', function() {
    clearTimeout(fitTimer);
    fitTimer = setTimeout(fitCardSmTitles, 150);
  });

})();
