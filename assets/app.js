// Каталог коробок: главная (поиск) и страница коробки. Данные — boxes.json в корне сайта.
(function () {
  'use strict';

  var html = document.documentElement;
  var ROOT = html.getAttribute('data-root') || './';
  var PAGE = html.getAttribute('data-page') || 'index';
  var app = document.getElementById('app');

  // ---------- утилиты ----------
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // К-001, k1, к 01, K-0001 -> K-001
  function normId(s) {
    var m = String(s || '').trim().match(/^[кk]\s*-?\s*0*(\d{1,4})$/i);
    if (!m) return null;
    var n = m[1];
    while (n.length < 3) n = '0' + n;
    return 'K-' + n;
  }

  // нормализация для поиска: регистр, ё/е, 4×40 = 4х40 = 4x40 = 4 x 40, 5 м = 5м
  function norm(s) {
    return String(s || '')
      .toLowerCase()
      .replace(/ё/g, 'е')
      .replace(/(\d)\s*[x×х*]\s*(?=\d)/g, '$1x')
      .replace(/(\d),(\d)/g, '$1.$2')
      .replace(/[^0-9a-zа-я.]+/g, ' ')
      .replace(/(^|[^0-9])\./g, '$1 ')
      .replace(/\.(?=[^0-9]|$)/g, ' ')
      .replace(/(\d)\s+(?=[a-zа-я])/g, '$1')
      .replace(/\s+/g, ' ')
      .trim();
  }

  // грубое отсечение окончаний: «дюбеля» найдёт «дюбели», «саморезов» — «саморезы»
  var ENDINGS = /(иями|ями|ами|ого|его|ому|ему|ыми|ими|ов|ев|ей|ам|ям|ах|ях|ой|ый|ий|ая|яя|ое|ее|ые|ие|ую|юю|ом|ем|а|я|ы|и|у|ю|е|о|ь|й)$/;
  function stem(t) {
    if (t.length >= 4 && /[а-я]$/.test(t)) {
      var s = t.replace(ENDINGS, '');
      if (s.length >= 3) return s;
    }
    return t;
  }

  function tokens(q) {
    var n = norm(q);
    return n ? n.split(' ').map(stem) : [];
  }

  function matchAll(hay, toks) {
    for (var i = 0; i < toks.length; i++) if (hay.indexOf(toks[i]) < 0) return false;
    return true;
  }

  // подсветка найденного в исходном тексте
  function highlight(text, toks) {
    var out = esc(text);
    toks.forEach(function (t) {
      if (!t || t.length < 2) return;
      var src = t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        .replace(/е/g, '[её]')
        .replace(/(\d)x(?=\d)/g, '$1\\s*[x×хX*]\\s*');
      try {
        out = out.replace(new RegExp('(' + src + ')', 'gi'), '<mark>$1</mark>');
      } catch (e) { /* ничего */ }
    });
    return out;
  }

  function boxUrl(id) { return ROOT + 'k/' + id + '/'; }

  function loadData() {
    return fetch(ROOT + 'boxes.json', { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('boxes.json: ' + r.status);
      return r.json();
    });
  }

  function itemHay(it) {
    return norm([it.name].concat(it.aka || [], it.note || '').join(' '));
  }

  function plural(n, one, few, many) {
    var m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
    return many;
  }

  // ---------- главная ----------
  function renderIndex(data) {
    var boxes = (data.boxes || []).slice().sort(function (a, b) { return a.id < b.id ? -1 : 1; });
    var nItems = boxes.reduce(function (s, b) { return s + (b.items || []).length; }, 0);
    boxes.forEach(function (b) {
      b._hay = norm([b.id, b.title, b.place, b.note].join(' '));
      (b.items || []).forEach(function (it) { it._hay = itemHay(it); it._name = norm(it.name); });
    });

    app.innerHTML =
      '<h1>Инструменты и материалы</h1>' +
      '<div class="search"><input id="q" type="search" autocomplete="off" enterkeyhint="search" ' +
      'placeholder="Что ищем? Например: дюбели 6×40"></div>' +
      '<div id="res"></div>';

    var input = document.getElementById('q');
    var res = document.getElementById('res');
    var params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';

    function boxCard(b) {
      var n = (b.items || []).length;
      return '<li><a class="card" href="' + boxUrl(b.id) + '">' +
        '<div class="row"><span><span class="boxid">' + esc(b.id) + '</span> ' + esc(b.title) + '</span>' +
        '<span class="muted small">' + n + ' ' + plural(n, 'позиция', 'позиции', 'позиций') + '</span></div>' +
        (b.place ? '<div class="where">📍 ' + esc(b.place) + '</div>' : '') +
        '</a></li>';
    }

    function draw() {
      var q = input.value;
      var toks = tokens(q);
      var url = q.trim() ? '?q=' + encodeURIComponent(q.trim()) : location.pathname;
      history.replaceState(null, '', url);

      if (!toks.length) {
        res.innerHTML =
          '<div class="summary">' + boxes.length + ' ' + plural(boxes.length, 'коробка', 'коробки', 'коробок') +
          ', ' + nItems + ' ' + plural(nItems, 'позиция', 'позиции', 'позиций') + '</div>' +
          (boxes.length ? '<ul class="list">' + boxes.map(boxCard).join('') + '</ul>'
                        : '<div class="empty">Коробок пока нет.</div>');
        return;
      }

      var hits = [];
      boxes.forEach(function (b) {
        (b.items || []).forEach(function (it, idx) {
          if (matchAll(it._hay, toks)) {
            hits.push({ b: b, it: it, idx: idx, score: matchAll(it._name, toks) ? 1 : 0 });
          }
        });
      });
      hits.sort(function (x, y) { return y.score - x.score || (x.b.id < y.b.id ? -1 : 1); });

      var idq = normId(q);
      var boxHits = boxes.filter(function (b) { return b.id === idq || matchAll(b._hay, toks); });

      var h = '';
      if (boxHits.length) {
        h += '<div class="summary">Коробки</div><ul class="list">' + boxHits.map(boxCard).join('') + '</ul>';
      }
      if (hits.length) {
        h += '<div class="summary">Нашлось: ' + hits.length + '</div><ul class="list">' +
          hits.map(function (x) {
            return '<li><a class="card" href="' + boxUrl(x.b.id) + '#i' + x.idx + '">' +
              '<div class="row"><span class="name">' + highlight(x.it.name, toks) + '</span>' +
              (x.it.qty ? '<span class="qty">' + esc(x.it.qty) + '</span>' : '') + '</div>' +
              (x.it.note ? '<div class="note">' + esc(x.it.note) + '</div>' : '') +
              '<div class="where"><span class="boxid">' + esc(x.b.id) + '</span> ' + esc(x.b.title) +
              (x.b.place ? ' · 📍 ' + esc(x.b.place) : '') + '</div>' +
              '</a></li>';
          }).join('') + '</ul>';
      }
      if (!h) {
        h = '<div class="empty">Ничего не нашлось. Если не внесено — значит, скорее всего, нет.</div>';
      }
      res.innerHTML = h;
    }

    input.addEventListener('input', draw);
    draw();
  }

  // ---------- коробка ----------
  function renderBox(data, id) {
    var b = (data.boxes || []).filter(function (x) { return x.id === id; })[0];
    var back = '<div class="top"><a href="' + ROOT + '">← Все коробки и поиск</a></div>';
    if (!b) {
      document.title = 'Не найдено — Инструменты';
      app.innerHTML = back + '<h1>Коробка ' + esc(id || '') + ' не найдена</h1>' +
        '<p class="muted">Возможно, её ещё не внесли в каталог.</p>';
      return;
    }
    document.title = b.id + ' · ' + b.title + ' — Инструменты';
    var items = b.items || [];
    var hlIdx = /^#i(\d+)$/.test(location.hash) ? +location.hash.slice(2) : -1;

    app.innerHTML = back +
      '<div class="bigid">' + esc(b.id) + '</div>' +
      '<h1>' + esc(b.title) + '</h1>' +
      (b.example ? '<div class="banner">⚠️ Это пример — содержимое ненастоящее.</div>' : '') +
      (b.place ? '<div class="place">📍 ' + esc(b.place) + '</div>' : '') +
      '<div class="muted small">Обновлено: ' + esc(b.updated || '—') + ' · ' + items.length + ' ' +
        plural(items.length, 'позиция', 'позиции', 'позиций') + '</div>' +
      (b.note ? '<p class="note">' + esc(b.note) + '</p>' : '') +
      '<ul class="list items" style="margin-top:14px">' +
      items.map(function (it, i) {
        return '<li id="i' + i + '" class="card' + (i === hlIdx ? ' hl' : '') + '">' +
          '<div class="row"><span class="name">' + esc(it.name) + '</span>' +
          (it.qty ? '<span class="qty">' + esc(it.qty) + '</span>' : '') + '</div>' +
          (it.note ? '<div class="note">' + esc(it.note) + '</div>' : '') +
          '</li>';
      }).join('') + '</ul>' +
      (items.length ? '' : '<div class="empty">Коробка пустая.</div>') +
      '<div class="labels">Бирки для печати: ' +
        '<a href="' + ROOT + 'labels/' + b.id + '_100x100.pdf">100×100 мм (PDF)</a>' +
        '<a href="' + ROOT + 'labels/' + b.id + '_58x58.pdf">58×58 мм (PDF)</a>' +
        '<a href="' + ROOT + 'labels/' + b.id + '_50x50.pdf">50×50 мм (PDF)</a></div>';

    if (hlIdx >= 0) {
      var el = document.getElementById('i' + hlIdx);
      if (el) el.scrollIntoView({ block: 'center' });
    }
  }

  // ---------- 404: кривой адрес коробки -> правильный ----------
  function render404(data) {
    var m = decodeURIComponent(location.pathname).match(/\/k\/([^/]+)\/?$/i);
    var id = m && normId(m[1]);
    var exists = id && (data.boxes || []).some(function (b) { return b.id === id; });
    if (exists) { location.replace(boxUrl(id)); return; }
    app.innerHTML = '<div class="top"><a href="' + ROOT + '">← Все коробки и поиск</a></div>' +
      '<h1>' + (m ? 'Коробка не найдена' : 'Страница не найдена') + '</h1>';
  }

  function boxIdFromPage() {
    var id = html.getAttribute('data-box');
    if (id) return id;
    var m = location.pathname.match(/\/k\/([^/]+)\/?$/i);
    return m ? (normId(m[1]) || m[1]) : null;
  }

  loadData().then(function (data) {
    if (PAGE === 'box') renderBox(data, boxIdFromPage());
    else if (PAGE === '404') render404(data);
    else renderIndex(data);
  }).catch(function (e) {
    app.innerHTML = '<h1>Не загрузилось</h1><p class="muted">Проверь интернет и обнови страницу.</p>' +
      '<p class="muted small">' + esc(e.message) + '</p>';
  });
})();
