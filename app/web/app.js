const $ = (id) => document.getElementById(id);

const PAGE_SIZE = 20;
const SOURCES = {
  postgres: "Live rows from Postgres. Read only, no token needed.",
  "postgres+sample": "Rows from Postgres plus built-in samples. Read only, no token needed.",
  sample: "Built-in sample data. Read only, no token needed.",
};

const params = new URLSearchParams(location.search);
const filters = {
  q: params.get("q") ?? "",
  collection_id: params.get("collection_id") ?? "",
  tag: params.get("tag") ?? "",
  is_favorite: params.get("is_favorite") === "true" ? "true" : "",
};

let collections = [];
let library = [];
let curl = "";
let nextCursor = null;
let listRequest = null;
let inspected = 0;

/* DOM helpers. API values only ever become text, never markup. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child) => child !== null));
  return node;
}

function star() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("width", "13");
  svg.setAttribute("height", "13");
  svg.setAttribute("class", "star");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Favorite");
  path.setAttribute("d", "m8 .9 2.2 4.5 4.9.7-3.6 3.5.9 4.9L8 12.2l-4.4 2.3.9-4.9L.9 6.1l4.9-.7z");
  svg.append(path);
  return svg;
}

function webUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}

/* Requests. Every call the page makes can be shown in the inspector. */
async function call(path, { method = "GET", body, signal, inspect = true } = {}) {
  const ticket = inspect ? ++inspected : 0;
  const started = performance.now();
  const init = { method, signal, headers: { Accept: "application/json" } };
  if (body) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(path, init);
  const text = await response.text();
  const elapsed = performance.now() - started;
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    data = text;
  }
  if (inspect && ticket === inspected) show({ path, method, body, response, text, data, elapsed });
  return { response, data };
}

function show({ path, method, body, response, text, data, elapsed }) {
  $("method").textContent = method;
  $("path").textContent = decodeURIComponent(path.replaceAll("+", " "));
  $("status").textContent = `${response.status} ${response.statusText}`.trim();
  $("status").classList.toggle("bad", !response.ok);
  $("timing").textContent = `${Math.max(1, Math.round(elapsed))} ms`;
  const bytes = new TextEncoder().encode(text).length;
  $("size").textContent = bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} kB`;
  $("json").replaceChildren(...highlight(data));
  $("json").scrollTop = 0;

  const parts = ["curl", ...(method === "GET" ? [] : ["-X", method]), quote(location.origin + path)];
  if (body) parts.push("-H", quote("Content-Type: application/json"), "-d", quote(JSON.stringify(body)));
  curl = parts.join(" ");
}

function showFailure(path) {
  $("method").textContent = "GET";
  $("path").textContent = path;
  $("status").textContent = "No response";
  $("status").classList.add("bad");
  $("timing").textContent = "";
  $("size").textContent = "";
  $("json").replaceChildren();
}

/* On narrow screens the inspector sits below the list instead of beside it. */
function revealInspector() {
  if (matchMedia("(max-width: 1080px)").matches) $("inspector").scrollIntoView();
}

const quote = (value) => `'${value.replaceAll("'", "'\\''")}'`;

function highlight(data) {
  const source = typeof data === "string" ? data : JSON.stringify(data, null, 2);
  const token = /("(?:\\.|[^"\\])*")(\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?/g;
  const nodes = [];
  let last = 0;
  for (const match of source.matchAll(token)) {
    nodes.push(source.slice(last, match.index));
    const [whole, string, colon] = match;
    const className = colon ? "k" : string ? "s" : "n";
    nodes.push(el("span", { className, textContent: string ?? whole }), colon ?? "");
    last = match.index + whole.length;
  }
  nodes.push(source.slice(last));
  return nodes;
}

/* Filters */
function query(extra = {}) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...filters, ...extra })) {
    if (value) search.set(key, value);
  }
  return search;
}

function setFilters(next) {
  Object.assign(filters, next);
  if (document.activeElement !== $("search")) $("search").value = filters.q;
  const search = query().toString();
  history.replaceState(null, "", search ? `?${search}` : location.pathname);
  renderFilters();
  loadBookmarks();
}

function filterButton(label, count, pressed, onclick) {
  const button = el("button", { type: "button", onclick }, label);
  if (count !== null) button.append(el("span", { className: "count", textContent: count }));
  button.setAttribute("aria-pressed", String(pressed));
  return button;
}

function tagButton(name) {
  const pressed = filters.tag === name;
  const button = el("button", {
    type: "button",
    className: "tag",
    textContent: name,
    onclick: () => setFilters({ tag: pressed ? "" : name }),
  });
  button.setAttribute("aria-pressed", String(pressed));
  return button;
}

function renderFilters() {
  const favorites = library.filter((row) => row.is_favorite).length;
  const everything = !filters.collection_id && !filters.is_favorite;
  $("views").replaceChildren(
    el("li", {}, filterButton("All bookmarks", library.length, everything, () =>
      setFilters({ collection_id: "", is_favorite: "" }))),
    el("li", {}, filterButton("Favorites", favorites, Boolean(filters.is_favorite), () =>
      setFilters({ collection_id: "", is_favorite: "true" }))),
  );
  $("collections").replaceChildren(
    ...collections.map((row) =>
      el("li", {}, filterButton(row.name, row.bookmark_count, filters.collection_id === row.id, () =>
        setFilters({ collection_id: row.id, is_favorite: "" })))),
  );

  const uses = new Map();
  for (const name of library.flatMap((row) => row.tags)) uses.set(name, (uses.get(name) ?? 0) + 1);
  const names = [...uses.keys()].sort((a, b) => uses.get(b) - uses.get(a) || a.localeCompare(b));
  $("tags").replaceChildren(...names.map(tagButton));

  const collection = collections.find((row) => row.id === filters.collection_id);
  let title = "All bookmarks";
  let description = "Everything in the library, newest first.";
  if (filters.is_favorite) {
    title = "Favorites";
    description = "Bookmarks marked as favorites.";
  } else if (collection) {
    title = collection.name;
    description = collection.description ?? "";
  }
  if (filters.tag) title += ` tagged ${filters.tag}`;
  $("view-title").textContent = title;
  $("view-description").textContent = description;
  $("clear").hidden = query().size === 0;
}

/* Bookmarks */
function bookmarkRow(row) {
  const url = webUrl(row.url);
  const host = url ? url.hostname.replace(/^www\./, "") : row.url;
  const tone = [...host].reduce((sum, char) => sum + char.charCodeAt(0), 0) % 6;
  const collection = collections.find((item) => item.id === row.collection_id);
  const link = url
    ? el("a", { href: url.href, target: "_blank", rel: "noopener noreferrer", textContent: row.title })
    : row.title;
  const inspect = el("button", { type: "button", className: "quiet inspect", textContent: "JSON" });
  inspect.setAttribute("aria-label", `Show JSON for ${row.title}`);
  const added = new Date(row.created_at);
  const date = added.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
  const monogram = el("span", { className: `monogram tone-${tone}`, textContent: host[0].toUpperCase() });
  monogram.setAttribute("aria-hidden", "true");

  const item = el(
    "li",
    { className: "bookmark" },
    monogram,
    el(
      "div",
      {},
      el("h3", {}, link, row.is_favorite ? star() : null),
      el("p", { className: "where", textContent: collection ? `${host} in ${collection.name}` : host }),
      row.description ? el("p", { className: "about", textContent: row.description }) : null,
      row.notes
        ? el("p", { className: "note" }, el("span", { textContent: "Note: " }), row.notes)
        : null,
      row.tags.length ? el("div", { className: "tags" }, ...row.tags.map(tagButton)) : null,
    ),
    el("div", { className: "aside" }, el("time", { dateTime: row.created_at, textContent: date }), inspect),
  );
  item.addEventListener("click", (event) => {
    if (event.target.closest("a, .tag")) return;
    for (const other of document.querySelectorAll(".bookmark.selected")) other.classList.remove("selected");
    item.classList.add("selected");
    const path = `/demo/bookmarks/${row.id}`;
    call(path).catch(() => showFailure(path));
    revealInspector();
  });
  return item;
}

function setMessage(title, detail = "") {
  $("message").hidden = !title;
  $("message").replaceChildren(el("strong", { textContent: title }), detail);
}

async function loadBookmarks(cursor = "") {
  listRequest?.abort();
  const request = new AbortController();
  listRequest = request;
  const path = `/demo/bookmarks?${query({ limit: PAGE_SIZE, cursor })}`;
  $("results").classList.add("stale");
  try {
    const { response, data } = await call(path, { signal: request.signal });
    if (request !== listRequest) return;
    if (!response.ok) {
      $("bookmarks").replaceChildren();
      $("more").hidden = true;
      setMessage("That request was rejected", data.detail ?? "Clear the filters and try again.");
      return;
    }
    const rows = data.items.map(bookmarkRow);
    if (cursor) {
      $("bookmarks").append(...rows);
    } else {
      $("bookmarks").replaceChildren(...rows);
      $("results").scrollTop = 0;
    }
    nextCursor = data.next_cursor;
    $("more").hidden = !data.has_more;
    if ($("bookmarks").children.length) setMessage("");
    else setMessage("No bookmarks match", "Try another search, or clear the filters.");
  } catch (error) {
    if (error.name === "AbortError" || request !== listRequest) return;
    showFailure(path);
    $("bookmarks").replaceChildren();
    $("more").hidden = true;
    setMessage("The API did not respond", "Check your connection, then reload the page.");
  } finally {
    if (request === listRequest) $("results").classList.remove("stale");
  }
}

async function loadLibrary() {
  const [groups, rows] = await Promise.all([
    call("/demo/collections", { inspect: false }),
    call("/demo/bookmarks?limit=100", { inspect: false }),
  ]);
  if (!groups.response.ok || !rows.response.ok) return;
  collections = groups.data.items;
  library = rows.data.items;
  $("source").textContent = SOURCES[rows.response.headers.get("X-Demo-Source")] ?? SOURCES.sample;
  $("source").hidden = false;
}

/* Events */
let typing;
$("search").addEventListener("input", () => {
  clearTimeout(typing);
  typing = setTimeout(() => setFilters({ q: $("search").value.trim() }), 150);
});
$("search").addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  clearTimeout(typing);
  $("search").value = "";
  setFilters({ q: "" });
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.target.closest("input")) return;
  event.preventDefault();
  $("search").focus();
});
$("clear").addEventListener("click", () => {
  $("search").value = "";
  setFilters({ q: "", collection_id: "", tag: "", is_favorite: "" });
});
$("more").addEventListener("click", () => loadBookmarks(nextCursor));
$("copy").addEventListener("click", async () => {
  let label = "Copied";
  try {
    await navigator.clipboard.writeText(curl);
  } catch {
    label = "Copy failed";
  }
  $("copy").textContent = label;
  setTimeout(() => ($("copy").textContent = "Copy as cURL"), 1500);
});
$("try-write").addEventListener("click", () => {
  const body = {
    url: "https://example.com/",
    title: "Example",
    collection_id: collections[0]?.id ?? "00000000-0000-0000-0000-000000000000",
  };
  call("/v1/bookmarks", { method: "POST", body }).catch(() => showFailure("/v1/bookmarks"));
});

$("search").value = filters.q;
start();

async function start() {
  try {
    await loadLibrary();
  } catch {
    // loadBookmarks reports the failure.
  }
  renderFilters();
  await loadBookmarks();
}
