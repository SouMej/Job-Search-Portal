/* Radar Emploi — interface (JavaScript sans dépendance) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = new Intl.NumberFormat("fr-FR");
const SEUIL_INCERTAIN = 0.4;

const state = {
  q: "", tri: "recent", page: 1,
  domaine: new Set(), gouvernorat: "", contrat: new Set(), seniorite: new Set(),
  salaire: false, teletravail: false,
};
let filtersData = null;
let ctrl = null;           // AbortController de la requête en cours
let marketLoaded = false;

/* ---------------------------------------------------------------- utilitaires */
async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(body.detail || `Erreur ${r.status}`);
  }
  return r.json();
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 3500);
}
function relDate(iso) {
  if (!iso) return "";
  const days = Math.round((Date.now() - new Date(iso + "T12:00:00")) / 864e5);
  if (days <= 0) return "Aujourd'hui";
  if (days === 1) return "Hier";
  if (days < 30) return `Il y a ${days} jours`;
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}
function salaire(o) {
  if (o.salaire_statut !== "affiché") return "";
  const a = o.salaire_min, b = o.salaire_max;
  if (a && b && a !== b) return `${fmt.format(a)} – ${fmt.format(b)} TND`;
  return `${fmt.format(a || b)} TND`;
}
function shortSeniorite(s) { return (s || "").split(" [")[0]; }

/* ---------------------------------------------------------------- onglets */
function showTab() {
  const tab = (location.hash || "#offres").slice(1);
  const name = ["offres", "marche", "tester"].includes(tab) ? tab : "offres";
  for (const v of ["offres", "marche", "tester"]) $(`#view-${v}`).hidden = v !== name;
    document.querySelectorAll(".tabs a").forEach((a) => a.dataset.tab === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (name === "marche" && !marketLoaded) loadMarket();
  window.scrollTo({ top: 0 });
}
window.addEventListener("hashchange", showTab);

/* ---------------------------------------------------------------- filtres */
async function loadFilters() {
  filtersData = await api("/api/filtres");
  renderFilters();
}
function renderFilters() {
  const max = Math.max(...filtersData.domaines.map((d) => d.n));
  $("#f-domaine").innerHTML = filtersData.domaines.map((d) => `
    <li><button class="domain-btn" type="button" data-val="${esc(d.valeur)}" aria-pressed="${state.domaine.has(d.valeur)}">
      <span>${esc(d.valeur)}</span><span class="n">${fmt.format(d.n)}</span>
      <span class="bar" aria-hidden="true"><i style="width:${(d.n / max) * 100}%"></i></span>
    </button></li>`).join("");

  const sel = $("#f-gouvernorat");
  sel.innerHTML = `<option value="">Toute la Tunisie</option>` +
    filtersData.gouvernorats.map((g) => `<option value="${esc(g.valeur)}">${esc(g.valeur)} (${g.n})</option>`).join("");
  sel.value = state.gouvernorat;

  const chips = (arr, set, label = (x) => x) => arr.filter((c) => c.n > 0).map((c) => `
    <button class="chip" type="button" data-val="${esc(c.valeur)}" aria-pressed="${set.has(c.valeur)}">${esc(label(c.valeur))}<span class="n">${c.n}</span></button>`).join("");
  $("#f-contrat").innerHTML = chips(filtersData.contrats, state.contrat);
  $("#f-seniorite").innerHTML = chips(filtersData.seniorite, state.seniorite, shortSeniorite);
}
function toggleIn(set, val) { set.has(val) ? set.delete(val) : set.add(val); }

$("#f-domaine").addEventListener("click", (e) => {
  const b = e.target.closest(".domain-btn"); if (!b) return;
  toggleIn(state.domaine, b.dataset.val); b.setAttribute("aria-pressed", state.domaine.has(b.dataset.val)); refresh();
});
$("#f-contrat").addEventListener("click", (e) => {
  const b = e.target.closest(".chip"); if (!b) return;
  toggleIn(state.contrat, b.dataset.val); b.setAttribute("aria-pressed", state.contrat.has(b.dataset.val)); refresh();
});
$("#f-seniorite").addEventListener("click", (e) => {
  const b = e.target.closest(".chip"); if (!b) return;
  toggleIn(state.seniorite, b.dataset.val); b.setAttribute("aria-pressed", state.seniorite.has(b.dataset.val)); refresh();
});
$("#f-gouvernorat").addEventListener("change", (e) => { state.gouvernorat = e.target.value; refresh(); });
$("#f-salaire").addEventListener("change", (e) => { state.salaire = e.target.checked; refresh(); });
$("#f-teletravail").addEventListener("change", (e) => { state.teletravail = e.target.checked; refresh(); });
$("#tri").addEventListener("change", (e) => { state.tri = e.target.value; refresh(); });
$("#q").addEventListener("input", debounce((e) => { state.q = e.target.value.trim(); refresh(); }, 250));
$("#filters-toggle").addEventListener("click", (e) => {
  const open = $("#filters").classList.toggle("open"); e.currentTarget.setAttribute("aria-expanded", open);
});

function resetAll() {
  Object.assign(state, { q: "", gouvernorat: "", salaire: false, teletravail: false });
  state.domaine.clear(); state.contrat.clear(); state.seniorite.clear();
  $("#q").value = ""; $("#f-salaire").checked = false; $("#f-teletravail").checked = false;
  renderFilters(); refresh();
}
$("#reset-all").addEventListener("click", resetAll);
$("#empty-reset").addEventListener("click", resetAll);
document.querySelector('[data-reset="domaine"]').addEventListener("click", () => { state.domaine.clear(); renderFilters(); refresh(); });

function renderActiveTags() {
  const tags = [];
  state.domaine.forEach((v) => tags.push(["domaine", v, v]));
  if (state.gouvernorat) tags.push(["gouvernorat", state.gouvernorat, state.gouvernorat]);
  state.contrat.forEach((v) => tags.push(["contrat", v, v]));
  state.seniorite.forEach((v) => tags.push(["seniorite", v, shortSeniorite(v)]));
  if (state.salaire) tags.push(["salaire", "", "Salaire affiché"]);
  if (state.teletravail) tags.push(["teletravail", "", "Télétravail"]);
  $("#active-filters").innerHTML = tags.map(([k, v, l]) =>
    `<button class="tag-remove" type="button" data-k="${k}" data-v="${esc(v)}" aria-label="Retirer le filtre ${esc(l)}">${esc(l)}</button>`).join("");
}
$("#active-filters").addEventListener("click", (e) => {
  const b = e.target.closest(".tag-remove"); if (!b) return;
  const { k, v } = b.dataset;
  if (k === "gouvernorat") state.gouvernorat = "";
  else if (k === "salaire") { state.salaire = false; $("#f-salaire").checked = false; }
  else if (k === "teletravail") { state.teletravail = false; $("#f-teletravail").checked = false; }
  else state[k].delete(v);
  renderFilters(); refresh();
});

/* ---------------------------------------------------------------- liste */
function params() {
  const p = new URLSearchParams({ q: state.q, tri: state.tri, page: state.page, taille: 20 });
  if (state.domaine.size) p.set("domaine", [...state.domaine].join("|"));
  if (state.gouvernorat) p.set("gouvernorat", state.gouvernorat);
  if (state.contrat.size) p.set("contrat", [...state.contrat].join("|"));
  if (state.seniorite.size) p.set("seniorite", [...state.seniorite].join("|"));
  if (state.salaire) p.set("salaire", "true");
  if (state.teletravail) p.set("teletravail", "true");
  return p;
}
function offerHTML(o) {
  const unsure = (o.confiance ?? 0) < SEUIL_INCERTAIN;
  const sal = salaire(o);
  const tags = [
    sal && `<span class="tag salary">${sal}</span>`,
    ...(o.contrats || []).map((c) => `<span class="tag">${esc(c)}</span>`),
    o.seniorite && `<span class="tag">${esc(shortSeniorite(o.seniorite))}</span>`,
    o.teletravail_texte ? `<span class="tag">Télétravail</span>` : "",
  ].filter(Boolean).join("");
  return `<li class="offer"><button class="offer-btn" type="button" data-id="${o.id}">
    <span class="offer-title">${esc(o.titre)}</span>
    <span class="offer-side">
      <span class="domain-badge ${unsure ? "uncertain" : ""}" title="${unsure ? "Le modèle hésite entre plusieurs domaines" : ""}">${unsure ? "Domaine incertain" : esc(o.domaine)}</span>
      <span class="confidence" aria-label="Confiance du modèle ${Math.round(o.confiance * 100)} %">
        <span class="meter"><i style="width:${Math.round(o.confiance * 100)}%"></i></span>${Math.round(o.confiance * 100)} %
      </span>
      <span class="date">${relDate(o.date_publication)}</span>
    </span>
    <span class="offer-meta">
      ${o.entreprise ? `<span class="company">${esc(o.entreprise)}</span>` : `<span>Entreprise non communiquée</span>`}
      <span>${esc(o.gouvernorat || o.lieu || "Lieu non précisé")}</span>
      <span>via ${esc(o.source.charAt(0).toUpperCase() + o.source.slice(1))}</span>
    </span>
    ${tags ? `<span class="offer-tags">${tags}</span>` : ""}
  </button></li>`;
}
function skeleton(n = 6) {
  return Array.from({ length: n }, () => `<li class="offer skeleton"><div class="offer-btn">
    <span class="sk" style="width:55%;height:18px"></span><span class="offer-side"><span class="sk" style="width:120px"></span></span>
    <span class="sk" style="width:35%"></span></div></li>`).join("");
}

async function loadOffers({ append = false } = {}) {
  ctrl?.abort(); ctrl = new AbortController();
  const list = $("#list");
  if (!append && !list.children.length) list.innerHTML = skeleton();
  list.classList.toggle("loading", !append);
  try {
    const data = await api(`/api/offres?${params()}`, { signal: ctrl.signal });
    const html = data.offres.map(offerHTML).join("");
    if (append) list.insertAdjacentHTML("beforeend", html); else list.innerHTML = html;
    $("#count").innerHTML = data.total
      ? `<strong>${fmt.format(data.total)}</strong> offre${data.total > 1 ? "s" : ""} ouverte${data.total > 1 ? "s" : ""}`
      : "";
    $("#empty").hidden = data.total > 0;
    list.hidden = data.total === 0;
    $("#more").hidden = data.page >= data.pages;
    renderActiveTags();
  } catch (err) {
    if (err.name !== "AbortError") toast(`Impossible de charger les offres : ${err.message}`);
  } finally {
    list.classList.remove("loading");
  }
}
function refresh() { state.page = 1; loadOffers(); }
$("#more").addEventListener("click", () => { state.page += 1; loadOffers({ append: true }); });

/* ---------------------------------------------------------------- détail */
$("#list").addEventListener("click", (e) => {
  const b = e.target.closest(".offer-btn[data-id]"); if (b) openDrawer(b.dataset.id, b);
});
let lastFocus = null;
async function openDrawer(id, trigger) {
  lastFocus = trigger;
  const drawer = $("#drawer"), back = $("#drawer-backdrop");
  $("#drawer-body").innerHTML = `<span class="sk" style="width:60%;height:26px;margin-top:2rem"></span>`;
  drawer.hidden = back.hidden = false;
  requestAnimationFrame(() => { drawer.classList.add("open"); back.classList.add("open"); });
  document.body.style.overflow = "hidden";
  try {
    const o = await api(`/api/offres/${id}`);
    const sal = salaire(o);
    const facts = [
      ["Lieu", o.gouvernorat || o.lieu], ["Contrat", (o.contrats || []).join(", ") || o.type_contrat],
      ["Expérience", shortSeniorite(o.seniorite)], ["Études", o.niveau_etudes],
      ["Salaire", sal || (o.salaire_statut === "confidentiel" ? "Confidentiel" : "Non affiché")],
      ["Publiée", relDate(o.date_publication)],
    ].filter(([, v]) => v);
    $("#drawer-body").innerHTML = `
      <div class="d-domain"><span class="domain-badge">${esc(o.domaine)}</span></div>
      <h2 class="d-title" id="d-title">${esc(o.titre)}</h2>
      <p class="d-company">${esc(o.entreprise || "Entreprise non communiquée")}</p>
      <dl class="d-facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>
      <div class="why">
        <p>Pourquoi ce domaine&nbsp;? Probabilités calculées par le modèle à partir du titre et de la description.</p>
        ${o.top_domaines.map((t) => `<div class="prob"><span>${esc(t.domaine)}</span><span class="v">${Math.round(t.proba * 100)} %</span>
          <span class="track"><i style="width:${t.proba * 100}%"></i></span></div>`).join("")}
      </div>
      <div class="d-section"><h3>Description</h3><p class="d-text">${esc(o.description)}</p></div>
      ${o.exigences ? `<div class="d-section"><h3>Profil recherché</h3><p class="d-text">${esc(o.exigences)}</p></div>` : ""}
      <div class="d-actions">
        <a class="btn btn-primary link" href="${esc(o.url)}" target="_blank" rel="noopener">Voir l'annonce sur ${esc(o.source)}</a>
      </div>`;
    $("#drawer-close").focus();
  } catch (err) {
    $("#drawer-body").innerHTML = `<p>Impossible d'ouvrir cette offre : ${esc(err.message)}</p>`;
  }
}
function closeDrawer() {
  const drawer = $("#drawer"), back = $("#drawer-backdrop");
  drawer.classList.remove("open"); back.classList.remove("open");
  document.body.style.overflow = "";
  setTimeout(() => { drawer.hidden = back.hidden = true; }, 300);
  lastFocus?.focus();
}
$("#drawer-close").addEventListener("click", closeDrawer);
$("#drawer-backdrop").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#drawer").hidden) closeDrawer(); });

/* ---------------------------------------------------------------- marché */
function hbars(el, rows, { label, value, text }) {
  const max = Math.max(...rows.map(value), 1);
  el.innerHTML = rows.map((r) => `<div class="hbar" title="${esc(label(r))} : ${esc(text(r))}">
    <span class="label">${esc(label(r))}</span>
    <span class="track"><span class="fill" style="width:0" data-w="${(value(r) / max) * 82}%"></span><span class="val">${esc(text(r))}</span></span>
  </div>`).join("");
  requestAnimationFrame(() => el.querySelectorAll(".fill").forEach((f) => (f.style.width = f.dataset.w)));
}
async function loadMarket() {
  try {
    const s = await api("/api/stats");
    marketLoaded = true;
    $("#kpis").innerHTML = [
      [fmt.format(s.actives), "offres ouvertes"],
      [fmt.format(s.entreprises), "entreprises qui recrutent"],
      [`${Math.round(s.part_salaire * 100)} %`, "affichent un salaire"],
      [`${Math.round(s.teletravail * 100)} %`, "mentionnent le télétravail"],
    ].map(([v, l]) => `<div><dd>${v}</dd><dt>${l}</dt></div>`).join("");
    hbars($("#chart-domaines"), s.par_domaine, { label: (r) => r.domaine, value: (r) => r.n, text: (r) => fmt.format(r.n) });
    hbars($("#chart-salaires"), s.salaire_median, { label: (r) => r.domaine, value: (r) => r.median, text: (r) => `${fmt.format(r.median)} TND` });
    hbars($("#chart-gouv"), s.par_gouvernorat, { label: (r) => r.gouvernorat, value: (r) => r.n, text: (r) => fmt.format(r.n) });
    const m = s.modele || {};
    const g = m.evaluation_gold || {};
    $("#model-card").innerHTML = `<dl>
      <dt>Algorithme</dt><dd>${esc(m.modele || "")}</dd>
      <dt>Entraîné sur</dt><dd>${fmt.format(m.entraine_sur || 0)} offres</dd>
      <dt>Bonnes réponses</dt><dd>${Math.round((g.accuracy || 0) * 100)} % sur ${g.n || 0} offres vérifiées</dd>
      <dt>F1-macro</dt><dd>${(g.f1_macro || 0).toFixed(3).replace(".", ",")}</dd>
      <dt>Règles de mots-clés</dt><dd>${Math.round(((m.reference_regles_gold || {}).accuracy || 0) * 100)} % sur les mêmes offres</dd>
      <dt>Sources</dt><dd>${s.par_source.map((x) => `${esc(x.source)} (${fmt.format(x.n)})`).join(", ")}</dd>
    </dl>
    <p class="note">Les offres pour lesquelles le modèle est sûr à moins de ${SEUIL_INCERTAIN * 100} % sont marquées « Domaine incertain ».</p>`;
  } catch (err) { toast(`Statistiques indisponibles : ${err.message}`); }
}

/* ---------------------------------------------------------------- tester */
const EXEMPLES = [
  ["Téléconseiller francophone", "Réception d'appels clients pour un opérateur télécom, traitement des réclamations, objectifs de qualité. Excellent niveau de français exigé."],
  ["Data analyst junior", "Préparer et analyser les données de ventes avec SQL et Python, construire des tableaux de bord Power BI, présenter les résultats aux équipes métier."],
  ["Délégué médical", "Promotion d'une gamme de produits dermatologiques auprès des médecins et pharmaciens de la région de Sfax. Permis de conduire exigé."],
];
document.querySelectorAll("[data-ex]").forEach((b) => b.addEventListener("click", () => {
  const [t, d] = EXEMPLES[b.dataset.ex]; $("#t-titre").value = t; $("#t-desc").value = d; $("#t-titre").focus();
}));
$("#classify-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.submitter; btn.disabled = true;
  try {
    const r = await api("/api/classer", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ titre: $("#t-titre").value, description: $("#t-desc").value }) });
    const [best, ...rest] = r.resultats;
    $("#classify-result").className = "classify-card pop";
    $("#classify-result").innerHTML = `
      <p class="label-small">Domaine prédit</p>
      <p class="winner">${esc(best.domaine)}</p>
      ${[best, ...rest].map((t) => `<div class="prob"><span>${esc(t.domaine)}</span><span class="v">${Math.round(t.proba * 100)} %</span>
        <span class="track"><i style="width:${t.proba * 100}%"></i></span></div>`).join("")}
      ${best.proba < SEUIL_INCERTAIN ? `<p class="panel-note" style="margin-top:1rem">Le modèle hésite : ajoutez une description pour un résultat plus fiable.</p>` : ""}
      <details><summary>Voir le texte tel que le modèle le lit</summary><code>${esc(r.texte_pretraite)}</code></details>`;
  } catch (err) {
    toast(err.message);
  } finally { btn.disabled = false; }
});

/* ---------------------------------------------------------------- mise à jour */
const refreshBtn = $("#refresh-btn");
function majLabel(iso) {
  const d = iso ? new Date(iso) : null;
  return d && !isNaN(d) ? `Offres collectées le ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}` : "";
}
async function pollRefresh() {
  const s = await api("/api/actualiser");
  if (s.etat === "en_cours") {
    $("#refresh-status").textContent = s.message;
    setTimeout(pollRefresh, 1500);
    return;
  }
  refreshBtn.disabled = false; refreshBtn.classList.remove("spinning");
  $("#refresh-status").textContent = majLabel(s.mise_a_jour);
  if (s.etat === "termine") {
    toast(s.message);
    if (s.nouvelles) { await loadFilters(); refresh(); marketLoaded = false; }
  } else if (s.etat === "erreur") toast(s.message);
}
refreshBtn.addEventListener("click", async () => {
  refreshBtn.disabled = true; refreshBtn.classList.add("spinning");
  $("#refresh-status").textContent = "Recherche de nouvelles offres…";
  try { await api("/api/actualiser", { method: "POST" }); pollRefresh(); }
  catch (err) { toast(err.message); refreshBtn.disabled = false; refreshBtn.classList.remove("spinning"); }
});

/* ---------------------------------------------------------------- démarrage */
(async function init() {
  showTab();
  $("#list").innerHTML = skeleton();
  try {
    await loadFilters();
    await loadOffers();
    const s = await api("/api/actualiser");
    $("#refresh-status").textContent = majLabel(s.mise_a_jour);
    if (s.etat === "en_cours") { refreshBtn.disabled = true; refreshBtn.classList.add("spinning"); pollRefresh(); }
  } catch (err) { toast(`Le serveur ne répond pas : ${err.message}`); }
})();
