/* Relatório do município: desenha as folhas A4 a partir dos números embutidos na página (#rel-dados).
   O mesmo desenho serve para a tela, para "Baixar PDF" (impressão do navegador) e para os PDFs prontos. */
(function () {
  "use strict";
  var R = JSON.parse(document.getElementById("rel-dados").textContent);
  var AZUL = "#2f6fbf", OURO = "#b58900", INK = "#0f1d2b", MUTED = "#566879", LINE = "#d6dee5", GRID = "#e9eef3";
  var MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  var MESES_L = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  var NOME = R.n, UF = R.uf, GERADO = R.ger || "";
  var PREP = { AC: "do Acre", AL: "de Alagoas", AP: "do Amapá", AM: "do Amazonas", BA: "da Bahia", CE: "do Ceará", DF: "do Distrito Federal", ES: "do Espírito Santo", GO: "de Goiás",
    MA: "do Maranhão", MT: "de Mato Grosso", MS: "de Mato Grosso do Sul", MG: "de Minas Gerais", PA: "do Pará", PB: "da Paraíba", PR: "do Paraná", PE: "de Pernambuco", PI: "do Piauí",
    RJ: "do Rio de Janeiro", RN: "do Rio Grande do Norte", RS: "do Rio Grande do Sul", RO: "de Rondônia", RR: "de Roraima", SC: "de Santa Catarina", SP: "de São Paulo", SE: "de Sergipe", TO: "do Tocantins" };
  var DE_UF = PREP[UF] || "do estado";

  // ------------------------------------------------------------ formatos
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function nf(v, d) { d = d || 0; return Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function brl(v, d) { return "R$ " + nf(v, d || 0); }
  function bi(v, d) { return "R$ " + nf(v / 1e9, d === undefined ? 2 : d) + " bi"; }
  function mi(v, d) { return "R$ " + nf(v / 1e6, d === undefined ? 1 : d) + " mi"; }
  function din(v) { var a = Math.abs(v); return a >= 1e9 ? bi(v, 2) : a >= 1e6 ? mi(v, 1) : a >= 1e3 ? "R$ " + nf(v / 1e3, 0) + " mil" : brl(v); }
  function pct(v, d) { return nf(v, d === undefined ? 1 : d) + "%"; }
  function sinal(v) { return (v > 0 ? "+" : v < 0 ? "−" : "") + nf(Math.abs(v)); }
  function ymd(s) { s = String(s).replace("-", ""); return [s.slice(0, 4), +s.slice(4, 6)]; }
  function mesCurto(s) { var x = ymd(s); return MESES[x[1] - 1] + "/" + x[0].slice(2); }
  function mesLongo(s) { var x = ymd(s); return MESES_L[x[1] - 1] + " de " + x[0]; }
  function titulo(s) {
    var p = { de: 1, da: 1, "do": 1, das: 1, dos: 1, e: 1 };
    return String(s).toLowerCase().split(/\s+/).map(function (w, i) { return i && p[w] ? w : w.charAt(0).toUpperCase() + w.slice(1); }).join(" ").replace(/\((\w)/g, function (m, c) { return "(" + c.toUpperCase(); });
  }
  function ult(arr) { return arr[arr.length - 1]; }
  function soma(arr) { return arr.reduce(function (a, b) { return a + (b || 0); }, 0); }

  // ------------------------------------------------------------ gráficos (SVG)
  function ticks(vmax, n) {
    n = n || 4;
    if (vmax <= 0) return [0, 1];
    var raw = vmax / n, p = Math.pow(10, Math.floor(Math.log10(raw))), step = 10 * p;
    [1, 2, 5, 10].some(function (s) { if (s * p >= raw) { step = s * p; return true; } return false; });
    var out = [];
    for (var i = 0; i * step <= vmax + step * 0.999 && out.length < n + 2; i++) out.push(i * step);
    return out;
  }
  function svgAbre(w, h, t) { return '<svg viewBox="0 0 ' + w + " " + h + '" width="100%" role="img" aria-label="' + esc(t || "") + '">'; }

  function barras(rot, vals, fmt, o) {
    o = o || {};
    var w = o.w || 640, h = o.h || 200, ml = 8, mr = 8, mt = 18, mb = 26, n = vals.length;
    var vmax = Math.max.apply(null, vals.concat([1e-9])) * 1.12, pw = w - ml - mr, ph = h - mt - mb, bw = pw / n;
    var cada = o.cada || 1, dest = o.destaque || {}, s = svgAbre(w, h, o.titulo);
    s += '<line x1="' + ml + '" y1="' + (mt + ph) + '" x2="' + (w - mr) + '" y2="' + (mt + ph) + '" stroke="' + LINE + '"/>';
    vals.forEach(function (v, i) {
      var x = ml + i * bw + bw * 0.18, bh = vmax ? ph * v / vmax : 0, y = mt + ph - bh, bww = bw * 0.64, c = dest[i] ? OURO : (o.cor || AZUL);
      var r = Math.min(3, bh / 2, bww / 2);
      s += '<path d="M' + x.toFixed(1) + "," + (mt + ph) + " V" + (y + r).toFixed(1) + " Q" + x.toFixed(1) + "," + y.toFixed(1) + " " + (x + r).toFixed(1) + "," + y.toFixed(1) +
        " H" + (x + bww - r).toFixed(1) + " Q" + (x + bww).toFixed(1) + "," + y.toFixed(1) + " " + (x + bww).toFixed(1) + "," + (y + r).toFixed(1) + " V" + (mt + ph) + ' Z" fill="' + c + '"><title>' + esc(rot[i] + ": " + fmt(v)) + "</title></path>";
      var lab = i % cada === 0 || i === n - 1 || dest[i];
      if (o.valores !== false && lab) s += '<text x="' + (x + bww / 2).toFixed(1) + '" y="' + (y - 5).toFixed(1) + '" text-anchor="middle" class="v">' + esc(fmt(v)) + "</text>";
      if (lab) s += '<text x="' + (x + bww / 2).toFixed(1) + '" y="' + (h - 8) + '" text-anchor="middle" class="ax">' + esc(rot[i]) + "</text>";
    });
    return s + "</svg>";
  }

  function linhas(rot, series, fmt, o) {
    o = o || {};
    var fmtE = o.fmtEixo || fmt, w = o.w || 640, h = o.h || 220, ml = 52, mr = 122, mt = 14, mb = 26, pw = w - ml - mr, ph = h - mt - mb;
    var todos = [];
    series.forEach(function (s) { s[1].forEach(function (v) { if (v !== null && v !== undefined) todos.push(v); }); });
    (o.ref || []).forEach(function (r) { todos.push(r[0]); });
    var vmax = Math.max.apply(null, todos), vmin = o.ymin || 0, n = rot.length;
    var tk = ticks(vmax * 1.05 - vmin).map(function (t) { return t + vmin; }), topo = Math.max(ult(tk), vmax * 1.05);
    function X(i) { return ml + pw * i / (n > 1 ? n - 1 : 1); }
    function Y(v) { return mt + ph - ph * (v - vmin) / (topo - vmin); }
    var s = svgAbre(w, h, o.titulo);
    tk.forEach(function (t) {
      s += '<line x1="' + ml + '" y1="' + Y(t).toFixed(1) + '" x2="' + (ml + pw) + '" y2="' + Y(t).toFixed(1) + '" stroke="' + GRID + '"/>' +
        '<text x="' + (ml - 6) + '" y="' + (Y(t) + 4).toFixed(1) + '" text-anchor="end" class="ax">' + esc(fmtE(t)) + "</text>";
    });
    var ultY = -99;
    (o.ref || []).slice().sort(function (a, b) { return b[0] - a[0]; }).forEach(function (r) {
      var ty = Math.max(Y(r[0]) + 4, ultY + 11); ultY = ty;
      s += '<line x1="' + ml + '" y1="' + Y(r[0]).toFixed(1) + '" x2="' + (ml + pw) + '" y2="' + Y(r[0]).toFixed(1) + '" stroke="' + MUTED + '" stroke-dasharray="4 3"/>' +
        '<text x="' + (ml + pw + 6) + '" y="' + ty.toFixed(1) + '" class="ax">' + esc(r[1]) + "</text>";
    });
    var fins = [];
    series.forEach(function (sr) {
      var nome = sr[0], vs = sr[1], cor = sr[2], seg = [], segs = [];
      vs.forEach(function (v, i) {
        if (v === null || v === undefined) { if (seg.length) segs.push(seg); seg = []; } else seg.push([X(i), Y(v)]);
      });
      if (seg.length) segs.push(seg);
      segs.forEach(function (g) {
        if (g.length === 1) s += '<circle cx="' + g[0][0].toFixed(1) + '" cy="' + g[0][1].toFixed(1) + '" r="2.5" fill="' + cor + '"/>';
        else s += '<polyline points="' + g.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ") + '" fill="none" stroke="' + cor + '" stroke-width="2" stroke-linejoin="round"/>';
      });
      var u = -1;
      vs.forEach(function (v, i) { if (v !== null && v !== undefined) { u = i; s += '<circle cx="' + X(i).toFixed(1) + '" cy="' + Y(v).toFixed(1) + '" r="7" fill="transparent"><title>' + esc(rot[i] + " · " + nome + ": " + fmt(v)) + "</title></circle>"; } });
      if (u >= 0) {
        s += '<circle cx="' + X(u).toFixed(1) + '" cy="' + Y(vs[u]).toFixed(1) + '" r="3.5" fill="' + cor + '" stroke="#fff" stroke-width="2"/>';
        fins.push([Y(vs[u]), nome, fmt(vs[u]), cor]);
      }
    });
    fins.sort(function (a, b) { return a[0] - b[0]; });
    for (var i = 1; i < fins.length; i++) if (fins[i][0] - fins[i - 1][0] < 24) fins[i][0] = fins[i - 1][0] + 24;
    fins.forEach(function (f) {
      s += '<rect x="' + (ml + pw + 8) + '" y="' + (f[0] - 9).toFixed(1) + '" width="8" height="8" rx="2" fill="' + f[3] + '"/>' +
        '<text x="' + (ml + pw + 20) + '" y="' + (f[0] - 1).toFixed(1) + '" class="lab">' + esc(f[1]) + "</text>" +
        '<text x="' + (ml + pw + 20) + '" y="' + (f[0] + 11).toFixed(1) + '" class="v">' + esc(f[2]) + "</text>";
    });
    var lx = o.labelsX || rot.map(function (r, i) { return i; }).filter(function (i) { return i % Math.max(1, Math.floor(n / 8)) === 0 || i === n - 1; });
    lx.forEach(function (i) { s += '<text x="' + X(i).toFixed(1) + '" y="' + (h - 8) + '" text-anchor="middle" class="ax">' + esc(rot[i]) + "</text>"; });
    return s + "</svg>";
  }

  function hbar(itens, fmt, o) {
    o = o || {};
    var w = o.w || 640, rotw = o.rotw || 220, lh = 25, h = lh * itens.length + 6, dest = o.destaque || [];
    var vmax = Math.max.apply(null, itens.map(function (x) { return x[1]; }).concat([1e-9])), pw = w - rotw - 96, s = svgAbre(w, h, o.titulo);
    itens.forEach(function (it, i) {
      var y = 4 + i * lh, bw = Math.max(2, pw * it[1] / vmax), c = dest.indexOf(it[0]) >= 0 ? OURO : AZUL;
      s += '<text x="' + (rotw - 8) + '" y="' + (y + 15) + '" text-anchor="end" class="lab">' + esc(it[0]) + "</text>" +
        '<rect x="' + rotw + '" y="' + (y + 4) + '" width="' + bw.toFixed(1) + '" height="14" rx="3" fill="' + c + '"><title>' + esc(it[0] + ": " + fmt(it[1])) + "</title></rect>" +
        '<text x="' + (rotw + bw + 6).toFixed(1) + '" y="' + (y + 15) + '" class="v">' + esc(fmt(it[1])) + "</text>";
    });
    return s + "</svg>";
  }

  function saldo(rot, vals, fmt, o) {
    o = o || {};
    var w = 640, h = o.h || 190, ml = 8, mr = 8, mt = 18, mb = 26, pw = w - ml - mr, ph = h - mt - mb;
    var a = Math.max.apply(null, vals.map(Math.abs).concat([1])) * 1.25, bw = pw / vals.length;
    function Y(v) { return mt + ph / 2 - (ph / 2) * v / a; }
    var s = svgAbre(w, h, o.titulo) + '<line x1="' + ml + '" y1="' + Y(0).toFixed(1) + '" x2="' + (w - mr) + '" y2="' + Y(0).toFixed(1) + '" stroke="' + MUTED + '"/>';
    vals.forEach(function (v, i) {
      var x = ml + i * bw + bw * 0.2, y0 = Math.min(Y(0), Y(v)), y1 = Math.max(Y(0), Y(v)), c = v >= 0 ? AZUL : OURO;
      s += '<rect x="' + x.toFixed(1) + '" y="' + y0.toFixed(1) + '" width="' + (bw * 0.6).toFixed(1) + '" height="' + Math.max(1, y1 - y0).toFixed(1) + '" rx="3" fill="' + c + '"><title>' + esc(rot[i] + ": " + fmt(v)) + "</title></rect>" +
        '<text x="' + (x + bw * 0.3).toFixed(1) + '" y="' + (v >= 0 ? y0 - 5 : y1 + 12).toFixed(1) + '" text-anchor="middle" class="v">' + esc(fmt(v)) + "</text>" +
        '<text x="' + (x + bw * 0.3).toFixed(1) + '" y="' + (h - 8) + '" text-anchor="middle" class="ax">' + esc(rot[i]) + "</text>";
    });
    return s + "</svg>";
  }

  // mapas: anéis em diferenças inteiras [x0, y0, dx1, dy1, ...] / esc
  function aneis(g, e) {
    return g.map(function (r) {
      var pts = [], x = 0, y = 0;
      for (var i = 0; i < r.length; i += 2) { x += r[i]; y += r[i + 1]; pts.push([x / e, y / e]); }
      return pts;
    });
  }
  function projecao(todos, w, h, pad) {
    var x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    todos.forEach(function (r) { r.forEach(function (p) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }); });
    var lat = (y0 + y1) / 2 * Math.PI / 180, c = Math.cos(lat), sx = (x1 - x0) * c || 1e-6, sy = (y1 - y0) || 1e-6;
    var k = Math.min((w - 2 * pad) / sx, (h - 2 * pad) / sy), ox = (w - sx * k) / 2, oy = (h - sy * k) / 2;
    return function (p) { return [ox + (p[0] - x0) * c * k, oy + (y1 - p[1]) * k]; };
  }
  function caminho(rs, P) { return rs.map(function (r) { return "M" + r.map(function (p) { var q = P(p); return q[0].toFixed(1) + "," + q[1].toFixed(1); }).join(" L") + "Z"; }).join(" "); }
  function mapaMun(w, h) {
    if (!R.geo) return "";
    var rs = aneis(R.geo.g, R.geo.esc), P = projecao(rs, w, h, 10);
    return svgAbre(w, h, "Contorno de " + NOME) + '<path d="' + caminho(rs, P) + '" fill="' + OURO + '" fill-opacity=".9" stroke="' + INK + '" stroke-width="1.2" stroke-linejoin="round" fill-rule="evenodd"/></svg>';
  }
  function mapaUF(m, w, h) {
    var todos = [], alvo = "", out = "";
    var feats = m.m.map(function (f) { var rs = aneis(f[1], m.esc); todos = todos.concat(rs); return [f[0], rs]; });
    var P = projecao(todos, w, h, 6);
    feats.forEach(function (f) {
      var d = caminho(f[1], P);
      if (f[0] === R.c) alvo = d; else out += '<path d="' + d + '" fill="#eef2f6" stroke="#fff" stroke-width=".4"/>';
    });
    if (alvo) out += '<path d="' + alvo + '" fill="' + OURO + '" stroke="' + INK + '" stroke-width=".8"/>';
    return svgAbre(w, h, "Mapa do estado com " + NOME + " em destaque") + out + "</svg>";
  }

  // ------------------------------------------------------------ blocos
  function fonte(t) { return '<p class="fonte">Fonte: ' + t + "</p>"; }
  function kpis(itens) {
    itens = itens.filter(Boolean);
    return '<div class="kpis">' + itens.map(function (k) { return '<div class="kpi"><div class="kv">' + esc(k[0]) + '</div><div class="kr">' + esc(k[1]) + "</div></div>"; }).join("") + "</div>";
  }
  function tabela(cab, lin, alin) {
    alin = alin || ["l"].concat(cab.slice(1).map(function () { return "r"; }));
    return '<table class="tb"><thead><tr>' + cab.map(function (c, i) { return '<th class="' + alin[i] + '">' + esc(c) + "</th>"; }).join("") + "</tr></thead><tbody>" +
      lin.map(function (l) { return "<tr>" + l.map(function (c, i) { return '<td class="' + alin[i] + '">' + c + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>";
  }

  // ------------------------------------------------------------ números de apoio
  var pe = (R.g && R.g.pe) || [];
  var popUlt = pe.length ? ult(pe) : null;
  var pib = R.pib && R.pib.s && R.pib.s.length ? ult(R.pib.s) : null;
  var sic = R.sic && R.sic.rec ? R.sic : null;
  var anosRec = sic ? Object.keys(sic.rec).map(Number).filter(function (a) { return sic.rec[a].co; }).sort() : [];
  var recUlt = anosRec.length ? [ult(anosRec), sic.rec[ult(anosRec)]] : null;
  var cag = R.cag && R.cag.v && R.cag.v.length ? R.cag : null;
  var saldo12 = cag ? soma(cag.v.map(function (x) { return x[0] - x[1]; })) : null;
  var adm12 = cag ? soma(cag.v.map(function (x) { return x[0]; })) : null;
  var perCag = cag ? mesCurto(cag.m[0]) + " a " + mesCurto(ult(cag.m)) : "";
  var bfU = R.bf && R.bf.length ? ult(R.bf) : null;
  var des = sic && sic.des && sic.des.f ? sic.des : null;
  var pesAnuais = sic ? (sic.pes || []).filter(function (p) { return /^\d{4}$/.test(p[0]); }) : [];
  var pesUlt = pesAnuais.length ? ult(pesAnuais) : null;
  var ideb = R.ideb || null;

  // ------------------------------------------------------------ seções (cada uma é uma folha)
  var S = [];
  function secao(id, nomeSum, kick, tit, corpo) { S.push({ id: id, sum: nomeSum, kick: kick, tit: tit, corpo: corpo }); }

  // Território e população
  (function () {
    var g = R.g || {};
    var ident = [["Código IBGE", R.c], ["Estado e região", esc(R.ufn + ", " + R.rg)]];
    if (R.im) ident.push(["Região geográfica imediata", esc(R.im)]);
    if (R.it) ident.push(["Região intermediária", esc(R.it)]);
    if (g.a) ident.push(["Área territorial (2022)", nf(g.a, 3) + " km²"]);
    if (g.d) ident.push(["Densidade (Censo 2022)", nf(g.d, 1) + " hab/km²"]);
    if (g.al) ident.push(["Alfabetização, 15 anos ou mais (2022)", pct(g.al, 1)]);
    var mapa = '<div id="mapa-uf" class="mapa-uf"></div><p class="leg">' + esc(NOME) + " em destaque no mapa " + DE_UF + ".</p>";
    var serie = {};
    pe.forEach(function (x) { serie[x[0]] = x[1]; });
    var barrasPop = [2001, 2005, 2009, 2011, 2015, 2021].filter(function (a) { return serie[a]; }).map(function (a) { return [String(a), serie[a]]; });
    var iC = -1;
    if (g.pc) { iC = barrasPop.length; barrasPop.push(["Censo 2022", g.pc]); }
    [2024, popUlt && popUlt[0]].forEach(function (a) { if (a && serie[a] && !barrasPop.some(function (b) { return b[0] === String(a); })) barrasPop.push([String(a), serie[a]]); });
    var grande = Math.max.apply(null, barrasPop.map(function (b) { return b[1]; }).concat([0])) >= 1e6;
    var maxP = Math.max.apply(null, barrasPop.map(function (b) { return b[1]; }).concat([0]));
    var fmtP = grande ? function (v) { return nf(v / 1e6, 2) + " mi"; } : maxP >= 1e4 ? function (v) { return nf(v / 1e3, v >= 1e5 ? 0 : 1) + " mil"; } : function (v) { return nf(v); };
    var d = {}; if (iC >= 0) d[iC] = 1;
    var graf = barrasPop.length >= 2 ? "<h3>População: estimativas do IBGE e, em dourado, a contagem do Censo 2022</h3>" + barras(barrasPop.map(function (b) { return b[0]; }), barrasPop.map(function (b) { return b[1]; }), fmtP, { h: 185, destaque: d }) : "";
    var txt = "";
    if (g.pc && serie[2021]) {
      var dif = (g.pc / serie[2021] - 1) * 100;
      txt = Math.abs(dif) >= 3
        ? "O Censo 2022 contou " + nf(g.pc) + " moradores, " + pct(Math.abs(dif), 1) + (dif < 0 ? " a menos" : " a mais") + " que a estimativa de 2021. Não é uma mudança de um ano para o outro: as estimativas anuais partem do último censo e vão sendo projetadas; quando um censo novo conta a população, a série é corrigida."
        : "As estimativas anuais do IBGE partem do último censo e são corrigidas quando sai um novo. O Censo 2022 contou " + nf(g.pc) + " moradores, perto do que a estimativa de 2021 indicava.";
      if (popUlt) txt += " A estimativa mais recente, de " + popUlt[0] + ", é de " + nf(popUlt[1]) + " pessoas.";
    } else if (g.pc) txt = "O Censo 2022 contou " + nf(g.pc) + " moradores." + (popUlt ? " A estimativa de " + popUlt[0] + " é de " + nf(popUlt[1]) + "." : "");
    var semClima = R.cl ? "" : '<p class="nota">Não há estação do Inmet com normal climatológica a até 50 km do centro de ' + esc(NOME) + ". A estimativa de clima da cidade ainda está sendo calculada e entra numa das próximas atualizações.</p>";
    var tit = g.pc ? (R.c === "5300108" ? "Capital federal" : NOME) + ", com " + nf(g.pc) + " moradores no Censo 2022" : "Território e população";
    secao("territorio", "Território e população", "Território e população", tit,
      '<div class="cols2 c-mapa"><div>' + mapa + "</div><div>" + tabela(["Item", "Valor"], ident) + "</div></div>" + graf + (txt ? "<p>" + txt + "</p>" : "") + semClima +
      fonte("IBGE: API de Localidades e Malhas; Censo Demográfico 2022 (SIDRA 4714 e 9543); Estimativas da População (SIDRA 6579)."));
  })();

  // Clima
  if (R.cl && R.cl.p) (function () {
    var c = R.cl, ch = c.p.slice(0, 12), ano = c.p[12] || soma(ch), sat = !!c.sat, apx = sat ? "≈ " : "";
    if (ch.some(function (v) { return v === null; })) return;
    var melhor = [0, 0];
    for (var i = 0; i < 12; i++) { var s3 = ch[i] + ch[(i + 1) % 12] + ch[(i + 2) % 12]; if (s3 > melhor[0]) melhor = [s3, i]; }
    var share = melhor[0] / ano * 100, i0 = melhor[1], dest = {}; dest[i0] = dest[(i0 + 1) % 12] = dest[(i0 + 2) % 12] = 1;
    var imx = ch.indexOf(Math.max.apply(null, ch)), imn = ch.indexOf(Math.min.apply(null, ch));
    var tit = (sat ? "Estimativa: " : "") + (share >= 40 ? "Chuva concentrada de " + MESES_L[i0] + " a " + MESES_L[(i0 + 2) % 12] + ": " + pct(share, 0) + " do ano em três meses" : nf(ano, 0) + " mm de chuva por ano, mais espalhados entre os meses");
    var temOk = c.tx && c.tn && c.tx.slice(0, 12).every(function (v) { return v !== null; }) && c.tn.slice(0, 12).every(function (v) { return v !== null; });
    var k = [[apx + nf(ano, 0) + " mm", "de chuva por ano (" + (sat ? "estimativa, " : "normal ") + "1991-2020)"], [apx + nf(ch[imx], 0) + " mm", "em " + MESES_L[imx] + ", o mês mais chuvoso"], [apx + nf(ch[imn], 0) + " mm", "em " + MESES_L[imn] + ", o mais seco"]];
    var corpo = "", txt = "";
    if (temOk) {
      var tx = c.tx.slice(0, 12), tn = c.tn.slice(0, 12), mx = Math.max.apply(null, tx), mn = Math.min.apply(null, tn), txMin = Math.min.apply(null, tx);
      k.push([apx + nf(mn, 1) + " a " + nf(mx, 1) + " °C", "da mínima à máxima média do ano"]);
      corpo = "<h3>Temperatura média por mês</h3>" + linhas(MESES.map(function (m) { return m.charAt(0).toUpperCase() + m.slice(1); }), [["Máxima média", tx, OURO], ["Mínima média", tn, AZUL]], function (v) { return nf(v, 1) + " °C"; }, { h: 185, ymin: Math.max(0, Math.floor((mn - 4) / 5) * 5), labelsX: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], fmtEixo: function (v) { return nf(v, 0); } });
      txt = "A máxima média vai de " + nf(txMin, 1) + " °C em " + MESES_L[tx.indexOf(txMin)] + " a " + nf(mx, 1) + " °C em " + MESES_L[tx.indexOf(mx)] + "; a mínima média mais baixa é de " + nf(mn, 1) + " °C, em " + MESES_L[tn.indexOf(mn)] + ".";
    }
    var onde = sat
      ? "Estimativa: não há estação do Inmet com normal climatológica a até 50 km. A chuva vem do CHIRPS, que combina satélite com pluviômetros, na média de 1991 a 2020 " +
        (c.area === "centro" ? "em volta do centro do município (ele é menor que o quadrado de 5 km da base)" : "no território do município") +
        "; a temperatura vem da NASA POWER, na média de 1991 a 2020 no centro do município. Num teste com 101 estações do Inmet, o erro típico da chuva anual foi de 5%, e passou de 20% em 9% delas, sobretudo no litoral e na serra; o da temperatura ficou em torno de 1 °C."
      : (function () { var est = titulo(c.n) + " (" + c.uf + ")"; return c.km <= 3 ? "Estação " + est + ", no próprio município." : "Estação " + est + ", a " + nf(c.km) + " km do centro de " + NOME + ": o clima da cidade pode ser um pouco diferente."; })();
    secao("clima", sat ? "Clima (estimativa)" : "Clima", "Clima", tit, kpis(k) + "<h3>Chuva média por mês (mm)</h3>" +
      barras(MESES.map(function (m) { return m.charAt(0).toUpperCase() + m.slice(1); }), ch, function (v) { return nf(v, 0); }, { h: 190, destaque: share >= 40 ? dest : {} }) +
      (share >= 40 ? '<p class="leg">Em dourado, os três meses mais chuvosos em sequência.</p>' : "") + corpo + (txt ? "<p>" + txt + "</p>" : "") + '<p class="nota">' + esc(onde) + "</p>" +
      fonte(sat ? "CHIRPS v2 (Climate Hazards Center, Universidade da Califórnia em Santa Barbara), pelo ClimateSERV (NASA e USAID); NASA POWER (temperatura). Médias de 1991 a 2020."
        : "Inmet, Normais Climatológicas do Brasil 1991-2020 (estação " + esc(c.cod) + ")."));
  })();

  // Eleição 2024
  if (R.tse && R.tse.p) (function () {
    var t = R.tse, turnos = Object.keys(t.p).sort(), tu = ult(turnos), lista = t.p[tu], val = t.pv[tu] || soma(lista.map(function (x) { return x[2]; }));
    var el = lista.filter(function (x) { return x[3] === "ELEITO"; })[0];
    var tit = el ? (lista.length === 1 && turnos.length === 1 ? "Candidatura única para a prefeitura em 2024: " + el[0] : el[0] + " venceu no " + tu + "º turno com " + pct(el[2] / val * 100, 2) + " dos votos válidos") : "Eleição para a prefeitura em 2024";
    var corpo = "";
    turnos.forEach(function (k) {
      var l = t.p[k], v = t.pv[k] || soma(l.map(function (x) { return x[2]; }));
      corpo += (turnos.length > 1 ? "<h3>" + k + "º turno</h3>" : "") + tabela(["Candidatura a prefeito", "Partido", "Votos", "% dos válidos", ""],
        l.slice(0, k === "2" ? 2 : 4).map(function (x) { return [esc(x[0]), esc(x[1]), nf(x[2]), v ? pct(x[2] / v * 100, 2) : "—", x[3] === "ELEITO" ? "Eleito" : (x[3] === "2º TURNO" ? "2º turno" : "")]; }), ["l", "l", "r", "r", "l"]);
    });
    corpo += "<p>Eleição de 6 de outubro de 2024" + (turnos.length > 1 ? ", com 2º turno em 27 de outubro" : "") + "; mandato de 2025 a 2028. Votos válidos para prefeito" + (turnos.length > 1 ? " no " + tu + "º turno" : "") + ": " + nf(val) + ".</p>";
    if (t.vc) {
      var cad = t.vc;
      corpo += '<div class="cols2"><div><h3>Câmara Municipal: ' + t.vn + " vereadores, " + cad.length + (cad.length === 1 ? " partido" : " partidos") + "</h3>" +
        hbar(cad.slice(0, 18), function (v) { return String(v); }, { w: 320, rotw: 96 }) + (cad.length > 18 ? '<p class="leg">Mais ' + (cad.length - 18) + " partidos com uma cadeira cada.</p>" : "") + "</div>" +
        "<div><h3>Vereadores mais votados</h3>" + tabela(["Vereador", "Partido", "Votos"], t.v.map(function (x) { return [esc(x[0]), esc(x[1]), nf(x[2])]; }), ["l", "l", "r"]) +
        '<p class="nota">Resultado oficial da eleição. Quem assumiu depois (suplente, troca de partido, afastamento) e eleições suplementares não aparecem aqui. Secretários e Mesa da Câmara não têm cadastro nacional.</p></div></div>';
    }
    secao("eleicao", "Eleição municipal de 2024", "Eleição municipal de 2024", tit, corpo + fonte("TSE, dados abertos eleitorais: votação por candidato e município, eleições municipais de 2024 (eleição ordinária)."));
  })();

  // Economia
  if (pib) (function () {
    var ps = R.pib.s, d = {}; d[ps.length - 1] = 1;
    var grande = pib[1] >= 1e9, div = grande ? 1e9 : 1e6;
    var corpo = "<h3>PIB a preços correntes, R$ " + (grande ? "bilhões" : "milhões") + "</h3>" +
      barras(ps.map(function (x) { return String(x[0]); }), ps.map(function (x) { return x[1] / div; }), function (v) { return nf(v, v >= 100 ? 0 : 1); }, { h: 200, destaque: d, cada: 3 });
    var p2019 = ps.filter(function (x) { return x[0] === 2019; })[0], p2020 = ps.filter(function (x) { return x[0] === 2020; })[0];
    var txt = "Valores nominais: parte do crescimento é inflação." + (p2019 && p2020 && p2020[1] < p2019[1] ? " O PIB recuou em 2020, ano da pandemia." : "");
    if (R.g && R.g.pc) txt += " Por habitante, foram " + brl(pib[1] / R.g.pc) + " em " + pib[0] + " (PIB dividido pela população do Censo 2022).";
    if (R.pib.pbr) txt += " A cidade responde por " + pct(R.pib.pbr, R.pib.pbr < 0.01 ? 3 : 2) + " do PIB do Brasil.";
    corpo += "<p>" + txt + "</p>";
    if (R.pib.vab) {
      var v = R.pib.vab, tot = v[1] + v[2] + v[3] + v[4];
      var it = [["Serviços (comércio, transporte, finanças etc.)", v[3]], ["Administração pública, saúde e educação públicas", v[4]], ["Indústria", v[2]], ["Agropecuária", v[1]]].sort(function (a, b) { return b[1] - a[1]; });
      corpo += "<h3>De onde vem o valor adicionado (" + v[0] + ", último ano aberto por setor)</h3>" + hbar(it.map(function (x) { return [x[0], x[1] / tot * 100]; }), function (x) { return pct(x, 1); }, { rotw: 300 });
    }
    if (R.cem && R.cem.anos.length) {
      var c = R.cem, f = function (arr, rs) { return arr.map(function (x) { return x === null || x === undefined ? "—" : rs ? brl(x) : nf(x); }); };
      corpo += "<h3>Empresas e emprego formal (Cadastro Central de Empresas)</h3>" + tabela([""].concat(c.anos.map(String)),
        [["Empresas e outras organizações"].concat(f(c.emp)), ["Pessoas ocupadas"].concat(f(c.po)), ["Assalariados"].concat(f(c.as)), ["Salário médio mensal"].concat(f(c.sal, 1))]);
    }
    var tit = "PIB de " + (grande ? bi(pib[1], 1) : mi(pib[1], 1)) + " em " + pib[0] + (R.pib.puf ? ", " + pct(R.pib.puf, R.pib.puf < 0.1 ? 2 : 1) + " da economia " + ufDe() : "");
    secao("economia", "Economia: PIB e empresas", "Economia", tit, corpo + fonte("IBGE: PIB dos Municípios (SIDRA 5938); Cadastro Central de Empresas (SIDRA 9509)."));
  })();
  function ufDe() {
    var art = { "AC": "acriana", "AL": "alagoana", "AM": "amazonense", "AP": "amapaense", "BA": "baiana", "CE": "cearense", "DF": "do Distrito Federal", "ES": "capixaba", "GO": "goiana", "MA": "maranhense", "MG": "mineira", "MS": "sul-mato-grossense", "MT": "mato-grossense", "PA": "paraense", "PB": "paraibana", "PE": "pernambucana", "PI": "piauiense", "PR": "paranaense", "RJ": "fluminense", "RN": "potiguar", "RO": "rondoniense", "RR": "roraimense", "RS": "gaúcha", "SC": "catarinense", "SE": "sergipana", "SP": "paulista", "TO": "tocantinense" };
    return art[UF] || "do estado";
  }

  // Emprego e salários
  if (cag) (function () {
    var corpo = "<h3>Saldo de empregos formais por mês (admissões menos desligamentos)</h3>" +
      saldo(cag.m.map(mesCurto), cag.v.map(function (x) { return x[0] - x[1]; }), sinal) + '<p class="leg">Azul: mais admissões que desligamentos; dourado: o contrário.</p>';
    var set = (cag.set || []).filter(function (x) { return x[1] || x[2]; });
    var top = R.sal && R.sal.top && R.sal.top.length ? R.sal.top : null;
    var tSet = set.length ? "<h3>Setores, do maior para o menor saldo</h3>" + tabela(["Setor", "Admis.", "Deslig.", "Saldo"], set.map(function (x) { return [esc(x[0]), nf(x[1]), nf(x[2]), sinal(x[1] - x[2])]; })) : "";
    var tSal = top ? "<h3>Profissões que mais contrataram</h3>" + tabela(["Ocupação", "Contratados", "Salário mediano"], top.map(function (x) { return [esc(x[0]), nf(x[1]), brl(x[2])]; })) : "";
    corpo += tSet && tSal ? '<div class="cols2"><div>' + tSet + "</div><div>" + tSal + "</div></div>" : tSet + tSal;
    var txt = "Foram " + nf(adm12) + " admissões com carteira assinada de " + perCag + ".";
    if (R.sal) txt += " Para o salário, contam só as " + nf(R.sal.t) + " contratações com salário mensal e jornada de 30 horas ou mais, sem trabalho intermitente, parcial ou de aprendiz: metade começou ganhando até " + brl(R.sal.med) + " por mês.";
    else txt += " Há poucas contratações em tempo integral na cidade para calcular o salário de contratação com segurança.";
    corpo += "<p>" + txt + " O Caged cobre só o emprego com carteira; servidores estatutários, autônomos e informais ficam de fora.</p>";
    var tit = saldo12 >= 0 ? sinal(saldo12) + (saldo12 === 1 ? " emprego" : " empregos") + " com carteira em 12 meses" : "Saldo negativo de " + nf(-saldo12) + (saldo12 === -1 ? " emprego" : " empregos") + " com carteira em 12 meses";
    secao("emprego", "Emprego e salários", "Emprego e salários", tit, corpo + fonte("Ministério do Trabalho e Emprego, Novo Caged (microdados), " + perCag + "; salário de contratação = mediana do salário de admissão."));
  })();

  // Bolsa Família e comércio exterior
  (function () {
    var corpo = "", tit = "Bolsa Família e comércio exterior";
    if (bfU) {
      var d = {}; d[R.bf.length - 1] = 1;
      var milhar = Math.max.apply(null, R.bf.map(function (x) { return x[1]; })) >= 10000;
      corpo += "<h3>Famílias atendidas por mês" + (milhar ? ", em milhares" : "") + "</h3>" + barras(R.bf.map(function (x) { return mesCurto(x[0]); }), R.bf.map(function (x) { return milhar ? x[1] / 1e3 : x[1]; }), function (v) { return milhar ? nf(v, v >= 100 ? 0 : 1) + " mil" : nf(v); }, { h: 170, cada: 3, destaque: d }) +
        "<p>O valor médio pago em " + mesCurto(bfU[0]) + " foi de " + brl(bfU[2] / bfU[1]) + " por família. Os números são de famílias, não de pessoas.</p>";
      tit = nf(bfU[1]) + " famílias no Bolsa Família e " + din(bfU[2]) + " pagos em " + mesLongo(bfU[0]);
    }
    var cx = R.cx || {}, anos = [];
    if (!cx.ate) cx = null;
    for (var a = 2015; cx && a <= new Date().getFullYear(); a++) if ((cx.x && cx.x[a] !== undefined) || (cx.m && cx.m[a] !== undefined)) anos.push(a);
    var total = soma(anos.map(function (a) { return ((cx.x || {})[a] || 0) + ((cx.m || {})[a] || 0); }));
    var ateMes = cx ? MESES_L[ymd(cx.ate)[1] - 1] : "";
    var anoAte = cx ? +ymd(cx.ate)[0] : null;
    if (anos.length && total > 0) {
      var todosAnos = []; for (var y = anos[0]; y <= ult(anos); y++) todosAnos.push(y);
      var mx = Math.max.apply(null, todosAnos.map(function (a) { return Math.max((cx.x || {})[a] || 0, (cx.m || {})[a] || 0); }));
      var div = mx >= 1e8 ? 1e6 : 1e3, un = div === 1e6 ? "milhões" : "mil";
      corpo += "<h3>Exportação e importação das empresas com sede na cidade, US$ " + un + " FOB</h3>" +
        linhas(todosAnos.map(function (a) { return a === anoAte && ateMes !== "dezembro" ? a + "*" : String(a); }),
          [["Importação", todosAnos.map(function (a) { return ((cx.m || {})[a] || 0) / div; }), OURO], ["Exportação", todosAnos.map(function (a) { return ((cx.x || {})[a] || 0) / div; }), AZUL]],
          function (v) { return "US$ " + nf(v, v >= 100 ? 0 : 1) + (div === 1e6 ? " mi" : " mil"); }, { h: 200, fmtEixo: function (v) { return nf(v, 0); } });
      var ref = todosAnos.indexOf(anoAte - 1) >= 0 ? anoAte - 1 : ult(todosAnos);
      corpo += "<p>Em " + ref + ", as empresas com domicílio fiscal em " + esc(NOME) + " exportaram US$ " + nf(((cx.x || {})[ref] || 0) / 1e6, 1) + " milhões e importaram US$ " + nf(((cx.m || {})[ref] || 0) / 1e6, 1) + " milhões." +
        (ateMes && ateMes !== "dezembro" ? " *" + anoAte + " vai de janeiro a " + ateMes + "." : "") + " O município é o do domicílio fiscal da empresa, não onde a mercadoria foi produzida; poucas empresas grandes podem mudar muito o total.</p>";
    } else if (cx) {
      corpo += "<h3>Comércio exterior</h3><p>Nenhuma empresa com domicílio fiscal em " + esc(NOME) + " aparece nas estatísticas de exportação ou importação desde 2015.</p>";
    }
    secao("bfcx", "Bolsa Família e comércio exterior", "Bolsa Família e comércio exterior", tit, corpo +
      fonte("MDS e CGU, Portal da Transparência (Bolsa Família por município); MDIC/Secex, Comex Stat (exportação e importação por município)."));
  })();

  // Educação (Ideb)
  function idebUlt(et, rede) {
    var s_ = ideb && ideb[et] && ideb[et].r && ideb[et].r[rede], as_ = (ideb && ideb.anos && ideb.anos[et]) || [];
    if (!s_) return null;
    for (var i = s_.length - 1; i >= 0; i--) if (s_[i] !== null && s_[i] !== undefined) return [as_[i], s_[i]];
    return null;
  }
  if (ideb) (function () {
    var ETAPAS = [["ai", "Anos iniciais (1º ao 5º ano)", "anos iniciais"], ["af", "Anos finais (6º ao 9º ano)", "anos finais"], ["em", "Ensino médio", "ensino médio"]];
    function anos(et) { return (ideb.anos && ideb.anos[et]) || []; }
    var redeG = idebUlt("ai", "Municipal") || idebUlt("af", "Municipal") ? "Municipal" : "Pública", redeT = redeG === "Municipal" ? "municipal" : "pública";
    var vai = idebUlt("ai", redeG), vaf = idebUlt("af", redeG), vem = idebUlt("em", "Pública");
    if (!vai && !vaf && !vem) return;
    var anoU = Math.max.apply(null, ETAPAS.map(function (e) { var a = anos(e[0]); return a.length ? ult(a) : 0; }));
    var partes = [];
    if (vai) partes.push(nf(vai[1], 1) + " nos anos iniciais" + (vai[0] !== anoU ? " (" + vai[0] + ")" : ""));
    if (vaf) partes.push(nf(vaf[1], 1) + " nos anos finais" + (vaf[0] !== anoU ? " (" + vaf[0] + ")" : ""));
    var todosAtuais = (!vai || vai[0] === anoU) && (!vaf || vaf[0] === anoU);
    var tit = partes.length ? (todosAtuais ? "Ideb da rede " + redeT + " em " + anoU + ": " : "Último Ideb da rede " + redeT + ": ") + partes.join(" e ") : "Ideb do ensino médio na rede pública: " + nf(vem[1], 1) + " em " + vem[0];
    var k = [];
    if (vai) k.push([nf(vai[1], 1), "anos iniciais (1º ao 5º ano), rede " + redeT + ", " + vai[0]]);
    if (vaf) k.push([nf(vaf[1], 1), "anos finais (6º ao 9º ano), rede " + redeT + ", " + vaf[0]]);
    if (vem) k.push([nf(vem[1], 1), "ensino médio, rede pública, " + vem[0]]);
    if (ideb.ai && ideb.ai.uf) k.push([nf(ideb.ai.uf[3], 1), "mediana das redes municipais " + DE_UF + " nos anos iniciais, " + anoU]);
    var corpo = kpis(k.slice(0, 4));
    var rot = anos("ai").length ? anos("ai") : anos("af"), series = [];
    [["ai", "Anos iniciais", AZUL], ["af", "Anos finais", OURO]].forEach(function (x) {
      var s_ = ideb[x[0]] && ideb[x[0]].r && ideb[x[0]].r[redeG], as_ = anos(x[0]);
      if (s_ && s_.filter(function (v) { return v !== null && v !== undefined; }).length >= 3) series.push([x[1], rot.map(function (a) { var i = as_.indexOf(a); return i >= 0 ? s_[i] : null; }), x[2]]);
    });
    if (series.length) corpo += "<h3>Ideb da rede " + redeT + ", " + rot[0] + " a " + ult(rot) + " (escala de 0 a 10)</h3>" +
      linhas(rot.map(String), series, function (v) { return nf(v, 1); }, { h: 200, labelsX: rot.map(function (a, i) { return i; }), fmtEixo: function (v) { return nf(v, 0); } });
    var mun = ideb.ai && ideb.ai.s && vai && vai[0] === anoU ? ["anos iniciais", ideb.ai] : (ideb.af && ideb.af.s && vaf && vaf[0] === anoU ? ["anos finais", ideb.af] : null);
    corpo += "<p>O Ideb junta a nota dos alunos no Saeb, a prova nacional de português e matemática, e a taxa de aprovação." +
      (mun ? " Em " + anoU + ", a rede municipal teve nota padronizada de " + nf(mun[1].s, 2) + " e indicador de aprovação de " + nf(mun[1].p, 2) + " nos " + mun[0] + "." : "") +
      (todosAtuais ? "" : " O Inep só divulga o Ideb quando há alunos suficientes fazendo o Saeb; por isso redes pequenas ficam alguns anos sem nota.") +
      (rot.indexOf(2021) >= 0 ? " 2021 foi ano de pandemia, com regras de aprovação flexibilizadas; o Inep recomenda cautela ao comparar esse ano." : "") + "</p>";
    var REDES = ["Municipal", "Estadual", "Federal", "Pública"];
    var lin = ETAPAS.filter(function (e) { return ideb[e[0]]; }).map(function (e) {
      return [e[1]].concat(REDES.map(function (r) { var u = idebUlt(e[0], r); return !u ? "—" : nf(u[1], 1) + (u[0] !== anoU ? " (" + u[0] + ")" : ""); }));
    });
    corpo += "<h3>Último Ideb por etapa e rede de ensino" + (todosAtuais ? " (" + anoU + ")" : "") + "</h3>" + tabela(["Etapa", "Municipal", "Estadual", "Federal", "Rede pública"], lin) +
      (todosAtuais ? "" : '<p class="leg">Entre parênteses, o ano do último resultado quando não é ' + anoU + ".</p>");
    var comp = [];
    [["ai", "anos iniciais"], ["af", "anos finais"]].forEach(function (x) {
      var u = ideb[x[0]] && ideb[x[0]].uf;
      if (u) comp.push("nos " + x[1] + ", " + nf(u[0]) + " das " + nf(u[2]) + " redes municipais com nota tiveram Ideb maior e " + nf(u[1]) + " menor");
    });
    corpo += "<p>" + (comp.length ? "No estado, em " + anoU + ", " + comp.join("; ") + ". " : "") + "O primeiro ciclo de metas do Ideb terminou em 2021 e o Inep ainda estuda as metas novas, por isso o relatório não compara com meta. A rede municipal cuida principalmente do ensino fundamental; o ensino médio é quase todo estadual.</p>";
    secao("educacao", "Educação: Ideb", "Educação", tit, corpo + fonte("Inep, Ideb " + anoU + ": resultados por município e rede de ensino. Rede pública soma as redes municipal, estadual e federal."));
  })();

  // Contas da prefeitura
  if (!sic || !anosRec.length) {
    var msg = R.c === "5300108" ? "Brasília não tem prefeitura nem Câmara Municipal: o Governo do Distrito Federal acumula as funções de estado e de município, e o DF elege governador e deputados distritais. As contas do GDF ficam fora deste relatório municipal."
      : R.c === "2605459" ? "Fernando de Noronha é um distrito estadual, administrado pelo governo de Pernambuco: não tem prefeitura, Câmara nem eleição municipal."
      : R.sic === null
      ? "As contas da prefeitura ainda estão sendo baixadas do Tesouro Nacional para este relatório. Elas entram sozinhas numa das próximas atualizações."
      : "A prefeitura não tem, no Tesouro Nacional (Siconfi), declaração de contas anuais utilizável entre 2015 e " + new Date().getFullYear() + ". Quando entregar, o relatório mostra receitas, despesas e gasto com pessoal.";
    var titC = R.c === "5300108" ? "Brasília não tem prefeitura" : R.c === "2605459" ? "Distrito estadual, sem prefeitura" : "Receitas e despesas da prefeitura";
    secao("contas", "Contas da prefeitura", "Contas públicas", titC, '<p class="vazio">' + msg + "</p>" + fonte("Tesouro Nacional, Siconfi."));
  } else {
    (function () {
      var ru = recUlt[1], a0 = anosRec[0];
      var serieA = []; for (var y = a0; y <= recUlt[0]; y++) serieA.push(y);
      function v(a, k) { return sic.rec[a] && sic.rec[a][k] ? sic.rec[a][k] / 1e9 : null; }
      var grande = ru.co >= 1e9, div = grande ? 1 : 1e-3;
      var corpo = "<h3>Receitas correntes brutas, R$ " + (grande ? "bilhões" : "milhões") + "</h3>" +
        linhas(serieA.map(String), [["Receita corrente", serieA.map(function (a) { var x = v(a, "co"); return x === null ? null : x / div; }), INK],
          ["Transferências", serieA.map(function (a) { var x = v(a, "tf"); return x === null ? null : x / div; }), OURO],
          ["Tributos próprios", serieA.map(function (a) { var x = v(a, "tr"); return x === null ? null : x / div; }), AZUL]],
          function (x) { return grande ? "R$ " + nf(x, 2) + " bi" : "R$ " + nf(x, 1) + " mi"; }, { h: 215, fmtEixo: function (x) { return nf(x, 0); } });
      var txt = "Em " + recUlt[0] + ", " + pct((ru.tr || 0) / ru.co * 100, 0) + " da receita corrente veio de tributos próprios e " + pct((ru.tf || 0) / ru.co * 100, 0) + " de transferências da União e do estado.";
      // salto atípico num imposto: muito acima do ano anterior e do seguinte
      [["iptu", "IPTU"], ["iss", "ISS"], ["itbi", "ITBI"]].forEach(function (x) {
        for (var i = 1; i < serieA.length - 1; i++) {
          var a = serieA[i], p = sic.rec[a - 1] && sic.rec[a - 1][x[0]], c = sic.rec[a] && sic.rec[a][x[0]], n = sic.rec[a + 1] && sic.rec[a + 1][x[0]];
          if (p && c && n && c > 1.6 * p && c > 1.6 * n && c > 0.02 * ru.co) {
            txt += " " + a + " teve um pico atípico: o " + x[1] + " declarado foi de " + din(c) + ", contra " + din(p) + " em " + (a - 1) + " e " + din(n) + " em " + (a + 1) + ". O número é o que a prefeitura declarou ao Tesouro; a causa precisa ser conferida com a própria prefeitura antes de qualquer conclusão.";
          }
        }
      });
      if (anosRec.length < serieA.length) txt += " Anos sem ponto: a prefeitura não entregou a declaração ou entregou fora do padrão.";
      corpo += "<p>" + txt + "</p>";
      var comp = [["ISS (serviços)", ru.iss], ["Cota do FPM", ru.fpm], ["IPTU (imóveis)", ru.iptu], ["Cota do ICMS", ru.icms], ["IR retido dos servidores", ru.irrf], ["Cota do IPVA", ru.ipva], ["ITBI (venda de imóveis)", ru.itbi]]
        .filter(function (x) { return x[1]; }).sort(function (a, b) { return b[1] - a[1]; });
      if (comp.length) corpo += "<h3>Principais fontes de receita em " + recUlt[0] + "</h3>" + hbar(comp, din, { rotw: 200, destaque: ["Cota do FPM", "Cota do ICMS", "Cota do IPVA"] }) + '<p class="leg">Azul: arrecadação própria; dourado: cotas repassadas pela União e pelo estado.</p>';
      var tit = "Receita corrente de " + din(ru.co) + " em " + recUlt[0];
      if (sic.rec[2015] && sic.rec[2015].co && recUlt[0] > 2015) tit += ", " + nf(ru.co / sic.rec[2015].co, 1) + " vezes a de 2015 em valores nominais";
      secao("receitas", "Receitas da prefeitura", "Receitas da prefeitura", tit, corpo + fonte("Tesouro Nacional, Siconfi, Declaração de Contas Anuais (DCA), Anexo I-C, receitas brutas realizadas."));

      var c2 = "", t2 = "Despesas e gasto com pessoal";
      if (des) {
        var f = Object.keys(des.f).map(function (k) { return [k, des.f[k]]; }).sort(function (a, b) { return b[1] - a[1]; });
        var top = f.slice(0, 9), outros = (des.t || soma(f.map(function (x) { return x[1]; }))) - soma(top.map(function (x) { return x[1]; }));
        if (outros > 0) top.push(["Demais funções", outros]);
        var tot = des.t || soma(f.map(function (x) { return x[1]; })), se = (des.f["Saúde"] || 0) + (des.f["Educação"] || 0);
        c2 += "<h3>Despesa liquidada por função em " + des.ano + " (total de " + din(tot) + ")</h3>" + hbar(top, din, { rotw: 170, destaque: ["Saúde", "Educação"] }) +
          '<p class="leg">"Encargos especiais" reúne dívida, precatórios e transferências; "Urbanismo" inclui obras, iluminação e limpeza urbana.</p>';
        if (se) t2 = "Saúde e educação levam " + pct(se / tot * 100, 0) + " do gasto da prefeitura";
      }
      var pes = sic.pes || [];
      if (pes.length >= 2) {
        var lim = sic.lim || [54, 51.3, 48.6];
        var rotP = pes.map(function (p) { return /^\d{4}$/.test(p[0]) ? p[0] : p[0].replace(/^(\d{4})-Q1$/, "abr/$1").replace(/^(\d{4})-Q2$/, "ago/$1").replace(/^(\d{4})-S1$/, "jun/$1").replace(/\/20(\d\d)$/, "/$1"); });
        c2 += "<h3>Despesa total com pessoal, em % da receita corrente líquida</h3>" +
          linhas(rotP, [["Gasto com pessoal", pes.map(function (p) { return p[1]; }), AZUL]], function (x) { return pct(x, 1); },
            { h: 200, ref: [[lim[0], "limite: " + nf(lim[0], 0) + "%"], [lim[1], "prudencial: " + nf(lim[1], 1) + "%"]], fmtEixo: function (x) { return nf(x, 0) + "%"; },
              labelsX: rotP.map(function (r, i) { return i; }).filter(function (i) { return rotP.length <= 8 || i % 2 === 0 || i === rotP.length - 1; }) });
        if (pesUlt) {
          var p = pesUlt[1], nivel = p >= lim[0] ? "acima do limite de " + nf(lim[0], 0) + "% da Lei de Responsabilidade Fiscal" : p >= lim[1] ? "acima do limite prudencial (" + nf(lim[1], 1) + "%) e abaixo do máximo de " + nf(lim[0], 0) + "%" : p >= (lim[2] || 48.6) ? "acima do limite de alerta (" + nf(lim[2] || 48.6, 1) + "%), abaixo do prudencial" : "abaixo do limite de alerta (" + nf(lim[2] || 48.6, 1) + "%) da Lei de Responsabilidade Fiscal";
          var parc = ult(pes);
          c2 += "<p>Fechou " + pesUlt[0] + " em " + pct(p, 2) + ", " + nivel + " para o Executivo municipal." + (parc !== pesUlt ? " O dado mais recente, " + (parc[0].indexOf("S") > 0 ? "do 1º semestre" : parc[0].slice(-1) === "1" ? "do 1º quadrimestre" : "do 2º quadrimestre") + " de " + parc[0].slice(0, 4) + ", é de " + pct(parc[1], 2) + "." : "") + " Os números são os declarados pela prefeitura no Relatório de Gestão Fiscal.</p>";
        }
      }
      if (c2) secao("despesas", "Despesas e gasto com pessoal", "Despesas e gasto com pessoal", t2, c2 + fonte("Tesouro Nacional, Siconfi: DCA Anexo I-E (despesa por função) e Relatório de Gestão Fiscal, Anexo 1 (despesa com pessoal do Executivo)."));
    })();
  }

  // Repasses da União e emendas
  if ((R.tr && R.tr.i.length) || (R.em && R.em.a.length)) (function () {
    var corpo = "", tit = "Repasses da União e emendas";
    var col1 = "", col2 = "";
    if (R.tr && R.tr.i.length) {
      var per = mesCurto(R.tr.per[0]) + " a " + mesCurto(R.tr.per[1]), tot = soma(R.tr.i.map(function (x) { return x[1]; }));
      col1 = "<h3>Repasses constitucionais, " + per + "</h3>" + tabela(["Repasse", "12 meses"], R.tr.i.map(function (x) { return [esc(x[0]), din(x[1])]; })) +
        '<p class="nota">Valores creditados pelo Tesouro, já sem a parte do FPM que vai para o Fundeb. Royalties do petróleo somam os pagos pela ANP e a cota do Fundo Especial do Petróleo, que todo município recebe.</p>';
      tit = din(tot) + " em repasses constitucionais da União em 12 meses";
    }
    if (R.em && R.em.f && R.em.f.length) col2 = "<h3>Emendas parlamentares federais, por área (" + R.em.fa[0] + " a " + R.em.fa[1] + ")</h3>" + tabela(["Área", "Pago"], R.em.f.map(function (x) { return [esc(x[0]), din(x[1])]; }));
    corpo += col1 && col2 ? '<div class="cols2"><div>' + col1 + "</div><div>" + col2 + "</div></div>" : col1 + col2;
    if (R.em && R.em.a.length) {
      var porAno = {}; R.em.a.forEach(function (x) { porAno[x[0]] = x; });
      var a = []; for (var y = 2016; y <= (R.em.ate || ult(R.em.a)[0]); y++) a.push(porAno[y] || [y, 0, 0]);
      var mx = Math.max.apply(null, a.map(function (x) { return x[1]; }));
      var div = mx >= 1e6 ? 1e6 : 1e3;
      if (mx > 0) corpo += "<h3>Emendas parlamentares federais aplicadas na cidade, valor pago por ano da emenda (R$ " + (div === 1e6 ? "milhões" : "mil") + ")</h3>" +
        barras(a.map(function (x) { return String(x[0]); }), a.map(function (x) { return x[1] / div; }), function (v) { return nf(v, v >= 100 ? 0 : 1); }, { h: 165 });
      corpo += "<p>Inclui o que foi pago no ano e em restos a pagar depois, para emendas cujo local de aplicação é o município. Emendas para o estado ou para entidades com gasto na cidade, mas registradas em outro local, não entram; por isso o total pode ser menor que o recebido por favorecidos da cidade.</p>";
    } else corpo += "<p>Nenhuma emenda parlamentar federal tem o município como local de aplicação nos dados da CGU.</p>";
    secao("repasses", "Repasses da União e emendas", "Repasses da União e emendas", tit, corpo + fonte("Tesouro Nacional, transferências constitucionais aos municípios (FPM, ITR, royalties, Lei Kandir); CGU, Portal da Transparência, emendas parlamentares."));
  })();

  // Agropecuária e o que ainda falta
  (function () {
    var corpo = "", ag = R.agro || {}, v = R.pib && R.pib.vab, part = v ? v[1] / (v[1] + v[2] + v[3] + v[4]) * 100 : null;
    var tit = part !== null ? (part < 2 ? "Agropecuária com peso pequeno na economia da cidade" : "Agropecuária: " + pct(part, 0) + " do valor adicionado em " + v[0]) : "Agropecuária e o que ainda falta";
    if (ag.pam && ag.pam[2] && ag.pam[2].length) {
      corpo += "<h3>Valor da produção agrícola em " + ag.pam[0] + (ag.pam[1] ? " (total de " + din(ag.pam[1] * 1000) + ")" : "") + "</h3>" +
        hbar(ag.pam[2].map(function (x) { return [x[0], x[1] * 1000]; }), din, { rotw: 200 });
    }
    if (ag.ppm && ag.ppm[1].length) {
      corpo += "<p>Rebanhos em " + ag.ppm[0] + ": " + ag.ppm[1].map(function (x) { return nf(x[1]) + " " + x[0].toLowerCase(); }).join(", ") + ".</p>";
    }
    if (!corpo) corpo = "<p>Sem produção agrícola ou rebanhos registrados nas pesquisas do IBGE para o município.</p>";
    corpo += fonte("IBGE, Produção Agrícola Municipal (SIDRA 5457) e Pesquisa da Pecuária Municipal (SIDRA 3939).");
    var pend = [["Censo Escolar (escolas, matrículas, professores)", "Inep: próxima versão"], ["Saúde (leitos, atenção básica, gasto mínimo)", "CNES e Siops: próxima versão"],
      ["Água, esgoto e perdas", "Sinisa e Censo 2022: próxima versão"], ["Frota, internet e energia solar", "Senatran, Anatel e Aneel: próxima versão"],
      ["Secretários e Mesa da Câmara", "não há cadastro nacional; só com conferência manual e data"], ["Preço de imóveis", "não há base oficial nacional de preços por cidade"]];
    corpo += "<h3>Ainda não entrou nesta versão</h3>" + tabela(["Tema", "Situação"], pend.map(function (x) { return [esc(x[0]), esc(x[1])]; }), ["l", "l"]) +
      '<p class="nota">Nenhum desses itens foi estimado ou preenchido à mão: fica fora até haver dado oficial baixado pelo robô.</p>';
    secao("agro", "Agropecuária e o que ainda falta", "Agropecuária e o que ainda falta", tit, corpo);
  })();

  // Fontes
  secao("fontes", "Fontes e método", "Fontes e método", "De onde vem cada número",
    tabela(["Tema", "Órgão e base"], [["Território, população, PIB, empresas, agropecuária", "IBGE: API de Localidades e Malhas; SIDRA 4714, 9543, 6579, 5938, 9509, 5457, 3939"],
      ["Clima", "Inmet: Normais Climatológicas 1991-2020; sem estação a até 50 km, CHIRPS (chuva) e NASA POWER (temperatura)"], ["Educação", "Inep: Ideb por município e rede de ensino"], ["Eleição 2024", "TSE: votação por candidato e município"],
      ["Emprego e salários", "MTE: microdados do Novo Caged"], ["Bolsa Família e emendas", "CGU: Portal da Transparência"], ["Comércio exterior", "MDIC/Secex: Comex Stat"],
      ["Contas da prefeitura", "Tesouro Nacional: Siconfi (DCA e RGF)"], ["Repasses da União", "Tesouro Nacional: transferências constitucionais"]].map(function (x) { return [esc(x[0]), esc(x[1])]; }), ["l", "l"]) +
    '<ul class="bul"><li>Um robô baixa os dados direto das bases oficiais pelo código IBGE do município (' + R.c + "). Nenhum número foi digitado à mão.</li>" +
    "<li>Cada base tem o seu calendário: PIB sai com dois anos de atraso; Caged, Bolsa Família e repasses todo mês; contas da prefeitura uma vez por ano.</li>" +
    "<li>Valores em reais são nominais. Para comparar anos distantes, desconte a inflação.</li>" +
    "<li>Comparações no tempo mostram o que aconteceu, não provam causa. O relatório não avalia gestões nem pessoas.</li>" +
    "<li>Erro ou dado desatualizado? Avise pelo contato do Economia em Números (economiaemnumeros.com.br/contato/).</li></ul>" +
    '<p class="nota">Relatório da Família em Números, portais independentes que organizam dados públicos do Brasil. Gerado em ' + GERADO + ".</p>");

  // ------------------------------------------------------------ capa e resumo (vêm antes, mas precisam das outras seções)
  var capaK = [popUlt ? [nf(popUlt[1]), "habitantes, estimativa " + popUlt[0] + " (IBGE)"] : (R.g && R.g.pc ? [nf(R.g.pc), "habitantes no Censo 2022"] : null),
    pib ? [pib[1] >= 1e9 ? bi(pib[1], 1) : mi(pib[1], 1), "PIB em " + pib[0] + " (IBGE)"] : null,
    recUlt ? [din(recUlt[1].co), "receita corrente da prefeitura em " + recUlt[0] + " (Tesouro)"] : null,
    cag ? [sinal(saldo12), "empregos com carteira, saldo de " + perCag + " (Caged)"] : null];
  var capa = '<section class="pg capa"><div class="capa-top"><b>Família em Números</b><span>·</span><span>Economia em Números</span></div>' +
    '<p class="capa-k">Relatório do município</p><h1>' + esc(NOME) + " <span>(" + UF + ")</span></h1>" +
    '<p class="capa-sub">Território, clima, população, eleição, economia, emprego, educação, contas da prefeitura e repasses da União, com a fonte oficial de cada número.</p>' +
    '<div class="capa-mapa">' + mapaMun(420, 330) + "</div>" + kpis(capaK) +
    '<div class="capa-pe"><p><strong>Gerado em ' + GERADO + "</strong> · código IBGE " + R.c + "</p><p>Só dados públicos e oficiais. Quando um dado não existe ou não foi conferido, o relatório diz isso em vez de estimar. Valores em reais são nominais, sem correção pela inflação.</p></div>";

  var rk = [R.g && R.g.pc ? [nf(R.g.pc), "habitantes no Censo 2022"] : null, R.g && R.g.a ? [nf(R.g.a, 1) + " km²", "de área (IBGE, 2022)"] : null,
    pib && R.g && R.g.pc ? [brl(pib[1] / R.g.pc), "de PIB por habitante em " + pib[0]] : null,
    R.cem && R.cem.emp && ult(R.cem.emp) ? [nf(ult(R.cem.emp)), "empresas e organizações em " + ult(R.cem.anos)] : null,
    R.sal ? [brl(R.sal.med), "salário mediano de contratação com carteira, 12 meses"] : null,
    bfU ? [nf(bfU[1]), "famílias no Bolsa Família em " + mesCurto(bfU[0])] : null,
    des ? [din(des.t || 0), "de despesa liquidada da prefeitura em " + des.ano] : null,
    pesUlt ? [pct(pesUlt[1], 1), "da receita corrente líquida com pessoal em " + pesUlt[0]] : null].filter(Boolean);
  var bul = [];
  if (R.g && R.g.pc) bul.push("<b>População:</b> " + nf(R.g.pc) + " moradores no Censo 2022" + (popUlt ? "; estimativa de " + nf(popUlt[1]) + " em " + popUlt[0] : "") + ".");
  if (pib) {
    var vb = R.pib.vab, ttt = vb ? vb[1] + vb[2] + vb[3] + vb[4] : 0, maior = vb ? [["serviços", vb[3]], ["administração pública", vb[4]], ["indústria", vb[2]], ["agropecuária", vb[1]]].sort(function (a, b) { return b[1] - a[1]; })[0] : null;
    bul.push("<b>Economia:</b> PIB de " + (pib[1] >= 1e9 ? bi(pib[1], 1) : mi(pib[1], 1)) + " em " + pib[0] + (R.pib.puf ? ", " + pct(R.pib.puf, R.pib.puf < 0.1 ? 2 : 1) + " do PIB " + DE_UF : "") + "." +
      (maior ? " O setor que mais pesa é " + maior[0] + ", com " + pct(maior[1] / ttt * 100, 0) + " do valor adicionado (" + vb[0] + ")." : ""));
  }
  if (cag) bul.push("<b>Emprego:</b> de " + perCag + ", " + nf(adm12) + " admissões com carteira e saldo de " + sinal(saldo12) + " vagas." + (R.sal ? " Metade dos contratados em tempo integral começou ganhando até " + brl(R.sal.med) + "." : ""));
  if (recUlt) bul.push("<b>Prefeitura:</b> receita corrente de " + din(recUlt[1].co) + " em " + recUlt[0] + ", " + pct((recUlt[1].tr || 0) / recUlt[1].co * 100, 0) + " de tributos próprios e " + pct((recUlt[1].tf || 0) / recUlt[1].co * 100, 0) + " de transferências.");
  var iu = idebUlt("ai", "Municipal");
  if (iu) bul.push("<b>Educação:</b> Ideb de " + nf(iu[1], 1) + " na rede municipal nos anos iniciais em " + iu[0] + (ideb.ai.uf && ideb.ai.uf[3] ? "; a mediana das redes municipais " + DE_UF + " foi " + nf(ideb.ai.uf[3], 1) : "") + ".");
  if (R.cl && R.cl.p && R.cl.p[12]) bul.push("<b>Clima:</b> " + (R.cl.sat ? "cerca de " + nf(R.cl.p[12], 0) + " mm de chuva por ano (estimativa por satélite e pluviômetros, 1991-2020)." : nf(R.cl.p[12], 0) + " mm de chuva por ano na normal 1991-2020 (estação " + titulo(R.cl.n) + ")."));

  // páginas: capa, resumo, depois as seções
  var total = S.length + 2;
  var sum = S.map(function (s, i) { return '<li><span>' + esc(s.sum) + "</span><b>" + (i + 3) + "</b></li>"; }).join("");
  var resumo = '<section class="pg"><p class="kick">Resumo</p><h2>' + esc(NOME) + " em " + (rk.length === 8 ? "oito" : rk.length === 7 ? "sete" : rk.length === 6 ? "seis" : "alguns") + " números</h2>" + kpis(rk) +
    '<div class="cols2"><div><h3>Em poucas linhas</h3><ul class="bul">' + bul.map(function (b) { return "<li>" + b + "</li>"; }).join("") + "</ul></div>" +
    '<div><h3>Neste relatório</h3><ol class="sum">' + sum + "</ol>" +
    '<p class="nota">Como ler: cada página traz a fonte de cada número. Comparações no tempo mostram o que aconteceu, não quem causou: emprego, PIB e arrecadação dependem também do estado, do país e da economia.</p></div></div>';
  function rodape(n) { return '<div class="rodape"><span>Relatório do município · ' + esc(NOME) + " (" + UF + ")</span><span>Família em Números · " + n + "/" + total + "</span></div></section>"; }
  var htmlPg = capa + rodape(1) + resumo + rodape(2) + S.map(function (s, i) {
    return '<section class="pg" id="s-' + s.id + '"><p class="kick">' + esc(s.kick) + "</p><h2>" + esc(s.tit) + "</h2>" + s.corpo + rodape(i + 3);
  }).join("");
  var main = document.getElementById("rel");
  main.innerHTML = htmlPg;
  document.title = "Relatório de " + NOME + " (" + UF + ") - Família em Números";

  // mapa do estado (arquivo único por UF)
  var alvoMapa = document.getElementById("mapa-uf");
  var mapaPronto = !alvoMapa ? Promise.resolve() : fetch("/assets/malhas/" + UF + ".json").then(function (r) { return r.json(); }).then(function (m) {
    alvoMapa.innerHTML = mapaUF(m, 300, 280);
  }).catch(function () { alvoMapa.innerHTML = ""; });

  function ajusta() { main.style.zoom = window.innerWidth < 830 ? String(window.innerWidth / 830) : ""; }
  ajusta();
  window.addEventListener("resize", ajusta);
  window.addEventListener("beforeprint", function () { main.style.zoom = ""; });
  window.addEventListener("afterprint", ajusta);
  var bt = document.getElementById("rel-imprimir");
  if (bt) bt.addEventListener("click", function () {
    var t = document.title; document.title = "relatorio-" + (R.url.split("/").filter(Boolean).pop()) + "-" + UF.toLowerCase();
    window.print(); setTimeout(function () { document.title = t; }, 1000);
  });
  Promise.all([mapaPronto, document.fonts ? document.fonts.ready : Promise.resolve()]).then(function () { document.body.setAttribute("data-pronto", "1"); });
})();
