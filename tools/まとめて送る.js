// 「まとめて送る」ボタン(候補をためたフリマのサイトで押す)
// ためた品を GitHub の「新しい Issue」の画面に入れて開く。
// あなたが eBay の値段(最安$・2番目$ か Sold$)と重さを書いて「Submit」を押すと、GitHub が判定する。
// 鍵(トークン)は使わない。送信ボタンを押すのはあなた。
(function () {
  var KEY = 'jm7_cands', REPO = '__REPO__', LIMIT = 7000;
  var list = []; try { list = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) {}
  if (!list.length) { alert('候補がありません。商品ページで「候補に追加」を押してください。'); return; }
  var head = '候補をまとめて送ります。eBayで見た値段を「eBay最安$」「2番目$」(無ければ「Sold$」)に、梱包後の重さを「重さkg」に書いてください(空なら1kgで計算)。\n\n';
  var body = head, sent = 0, n = 0;
  for (var i = 0; i < list.length; i++) {
    var x = list[i];
    var b = '### ' + (i + 1) + '\nURL: ' + x.url + '\n商品名: ' + (x.title || '') + '\n仕入値: ' + (x.price || '') +
      '\n説明: ' + (x.desc || '').replace(/\n/g, ' ') + '\neBay最安$: \n2番目$: \nSold$: \n重さkg: \n\n';
    if (encodeURIComponent(body + b).length > LIMIT && n > 0) break;
    body += b; n++;
  }
  var title = '候補 ' + n + '品(' + location.hostname.replace(/^www\./, '') + ' ' + new Date().toLocaleString('ja-JP') + ')';
  var url = 'https://github.com/' + REPO + '/issues/new?title=' + encodeURIComponent(title) + '&body=' + encodeURIComponent(body);
  var w = window.open(url, '_blank');
  if (!w) { alert('新しいタブが開けませんでした。ポップアップを許可してから、もう一度押してください。'); return; }
  localStorage.setItem(KEY, JSON.stringify(list.slice(n)));
  if (list.length > n) alert(n + '品を送る画面を開きました。残り ' + (list.length - n) + '品は、もう一度押すと送れます。');
})();
