// 「候補に追加」ボタン(ブックマークに入れて、フリマの商品ページで押す)
// その商品の URL・商品名・値段・説明(先頭300文字)を、このサイトのブラウザの中にためる。
// ページを読むだけで、何も送らない・何も押さない。
(function () {
  var KEY = 'jm7_cands';
  function meta(sel) { var m = document.querySelector(sel); return m ? (m.getAttribute('content') || '').trim() : ''; }
  function clean(t) { return (t || '').replace(/\s*(by メルカリ|- メルカリ|\| メルカリ|- Yahoo!フリマ.*|- Yahoo!オークション|\| ラクマ.*|- ラクマ)\s*$/, '').trim(); }
  var title = clean(meta('meta[property="og:title"]') || (document.querySelector('h1') || {}).innerText || document.title);
  var price = '';
  try {
    document.querySelectorAll('script[type="application/ld+json"]').forEach(function (s) {
      if (price) return;
      var j = JSON.parse(s.textContent); (Array.isArray(j) ? j : [j]).forEach(function (o) {
        var of = o && o.offers; if (of) { of = Array.isArray(of) ? of[0] : of; if (of.price) price = String(of.price); }
      });
    });
  } catch (e) {}
  if (!price) price = meta('meta[property="product:price:amount"]') || meta('meta[itemprop="price"]');
  if (!price) {
    var el = document.querySelector('[data-testid="price"]');
    var txt = el ? el.innerText : (document.querySelector('main') || document.body).innerText;
    var m = txt.match(/[¥￥]\s?([\d,]{3,})/) || txt.match(/([\d,]{3,})\s?円/);
    if (m) price = m[1];
  }
  price = (price || '').replace(/[^\d]/g, '');
  var desc = (meta('meta[property="og:description"]') || meta('meta[name="description"]')).replace(/\s+/g, ' ').slice(0, 300);
  var url = location.href.split('?')[0];
  var list = []; try { list = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) {}
  var dup = list.some(function (x) { return x.url === url; });
  if (!dup) { list.push({ url: url, title: title, price: price, desc: desc }); localStorage.setItem(KEY, JSON.stringify(list)); }
  var d = document.createElement('div');
  d.style.cssText = 'position:fixed;top:16px;right:16px;z-index:2147483647;background:#13294b;color:#fff;padding:12px 16px;border-radius:8px;font:14px sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.3);max-width:320px';
  d.textContent = (dup ? 'もう入っています' : '候補に追加しました') + '(' + list.length + '品) ' + (price ? '¥' + Number(price).toLocaleString() : '値段が読めません(送った後に直してください)');
  document.body.appendChild(d); setTimeout(function () { d.remove(); }, 3500);
})();
