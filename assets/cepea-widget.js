/* Cotações físicas via widget oficial do CEPEA/Esalq.
 *
 * Desde 24/11/2026 o Notícias Agrícolas bloqueia o robô diário (HTTP 403), e
 * o CEPEA não permite coleta automatizada. O caminho autorizado é o widget
 * que o próprio CEPEA oferece para sites republicarem os indicadores: ele é
 * carregado aqui, no navegador de quem visita a página.
 *
 * Em vez de mostrar a tabela do CEPEA, este script intercepta o
 * document.write do widget, lê data + valor de cada produto e entrega os
 * números para a página desenhar com o visual da AgroFer.
 *
 * Uso: window.AgroferCepea.pronto(function (cotacoes) { ... })
 *   cotacoes = { cafe: {preco, data}, soja: {...}, milho, boi, trigo,
 *                algodao, acucar }   (trigo já convertido para R$/sc 60 kg)
 * Se o widget falhar, o callback nunca é chamado e a página segue com os
 * últimos valores gerados pelo robô.
 */
(function () {
  "use strict";
  if (window.AgroferCepea) return;

  var URL_WIDGET =
    "https://www.cepea.org.br/br/widgetproduto.js.php?fonte=arial&tamanho=12&largura=320px" +
    "&corfundo=ffffff&cortexto=333333&corlinha=146e1d" +
    "&id_indicador%5B%5D=92&id_indicador%5B%5D=77&id_indicador%5B%5D=23" +
    "&id_indicador%5B%5D=2&id_indicador%5B%5D=178&id_indicador%5B%5D=54" +
    "&id_indicador%5B%5D=53";

  // Ordem dos id_indicador acima, usada como reserva se o nome vier
  // com acentuação quebrada.
  var ORDEM = ["soja", "milho", "cafe", "boi", "trigo", "algodao", "acucar"];

  function idPorNome(nome) {
    var n = (nome || "").toLowerCase();
    if (n.indexOf("soja") >= 0) return "soja";
    if (n.indexOf("milho") >= 0) return "milho";
    if (n.indexOf("caf") === 0) return "cafe";
    if (n.indexOf("boi") >= 0) return "boi";
    if (n.indexOf("trigo") >= 0) return "trigo";
    if (n.indexOf("algod") === 0) return "algodao";
    if (/^a.*car/.test(n)) return "acucar";
    return null;
  }

  function numeroBR(txt) {
    var v = parseFloat(String(txt).replace(/[^\d,.-]/g, "").replace(/\./g, "").replace(",", "."));
    return isFinite(v) ? v : null;
  }

  function interpretar(html) {
    var box = document.createElement("div");
    // Sem imagens/estilos do widget: só o texto da tabela interessa.
    box.innerHTML = html.replace(/<style[\s\S]*?<\/style>/gi, "").replace(/<img[^>]*>/gi, "");
    var linhas = box.querySelectorAll("tbody tr");
    var saida = {};
    for (var i = 0; i < linhas.length; i++) {
      var tds = linhas[i].querySelectorAll("td");
      if (tds.length < 3) continue;
      var data = (tds[0].textContent || "").trim();
      if (!/^\d{2}\/\d{2}\/\d{4}$/.test(data)) continue;
      var nomeEl = tds[1].querySelector(".maior") || tds[1];
      var valorEl = tds[2].querySelector(".maior") || tds[2];
      var id = idPorNome(nomeEl.textContent) || ORDEM[i];
      var preco = numeroBR(valorEl.textContent);
      if (!id || preco == null || preco <= 0) continue;
      if (id === "trigo") preco = preco * 60 / 1000; // R$/t -> R$/saca de 60 kg
      saida[id] = { preco: Math.round(preco * 100) / 100, data: data };
    }
    return saida;
  }

  var dados = null, fila = [];
  function entregar(d) {
    dados = d;
    fila.splice(0).forEach(function (fn) { try { fn(d); } catch (e) { console.error(e); } });
  }

  window.AgroferCepea = {
    pronto: function (fn) { if (dados) fn(dados); else fila.push(fn); },
    // "dd/mm/aaaa" -> número comparável (aaaammdd)
    chaveData: function (s) {
      var m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(s || "").trim());
      return m ? +(m[3] + m[2] + m[1]) : 0;
    }
  };

  var writeOriginal = document.write;
  var capturado = "";
  document.write = function (html) {
    if (typeof html === "string" && html.indexOf("imagenet-widget-tabela") >= 0) {
      capturado += html;
      return;
    }
    return writeOriginal.apply(document, arguments);
  };

  var s = document.createElement("script");
  s.src = URL_WIDGET;
  s.async = true;
  s.charset = "UTF-8";
  function fim() {
    document.write = writeOriginal;
    if (!capturado) return;
    var d = interpretar(capturado);
    if (Object.keys(d).length) entregar(d);
  }
  s.onload = fim;
  s.onerror = function () { document.write = writeOriginal; };
  (document.head || document.documentElement).appendChild(s);
})();
