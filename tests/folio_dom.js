// SPDX-License-Identifier: MIT
// A small DOM for tests/folio_harness.js: enough of a browser to run templates/folio with no package.
//
// It parses the page and every innerHTML, keeps a real tree, and has: querySelector(All) (tag, #id, .class,
// attributes, :not :is :where :has :checked :disabled :enabled :empty :focus :first-child :last-child
// :nth-child(n) :scope, and the four combinators), events that capture and bubble, the default action of a
// click (links, checkboxes, radios, labels, summaries, submit buttons), focus that only something on the
// screen can hold and that is lost when it is hidden or removed, dialogs, details, forms, selections, the
// address and its history. It has no layout: sizes are 0, and "on the screen" means attached, with no
// `hidden` on it or above it and no closed <details> or <dialog> around it. CSS is not read.
//
// installDom(window, html, hooks): hooks.task(fn) runs fn soon; hooks.error(e) hears of an error in a
// listener; hooks.open(url) of a link that leaves the page; hooks.hiddenBy(element), if given, says what the
// page's CSS hides.
function installDom(window, html, hooks) {
  "use strict";
  const VOID = new Set("area base br col embed hr img input link meta source track wbr".split(" "));
  const RAW = new Set(["script", "style"]);
  const NAMED = {amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0", hellip: "…", ndash: "–", mdash: "—", lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”",
    middot: "·", times: "×", minus: "−", deg: "°", micro: "µ", le: "≤", ge: "≥", larr: "←", rarr: "→", copy: "©", check: "✓"};
  const decode = (s) => s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => e[0] === "#" ? String.fromCodePoint(/^#x/i.test(e) ? parseInt(e.slice(2), 16) : +e.slice(1)) : e in NAMED ? NAMED[e] : m);
  const encText = (s) => s.replace(/&/g, "&amp;").replace(/\u00a0/g, "&nbsp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const encAttr = (s) => s.replace(/&/g, "&amp;").replace(/\u00a0/g, "&nbsp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const camel = (s) => s.replace(/-([a-z])/g, (m, c) => c.toUpperCase()), kebab = (s) => s.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase());

  // ---- events ------------------------------------------------------------------------------------------
  class Event {
    constructor(type, o) {
      o = o || {};
      this.type = type; this.bubbles = !!o.bubbles; this.cancelable = !!o.cancelable; this.defaultPrevented = false;
      this.target = null; this.currentTarget = null; this.eventPhase = 0; this.isTrusted = false; this.timeStamp = 0; this._stop = false; this._now = false;
    }
    preventDefault() { if (this.cancelable && !this._passive) this.defaultPrevented = true; }
    stopPropagation() { this._stop = true; }
    stopImmediatePropagation() { this._stop = this._now = true; }
    composedPath() { return this._path || []; }
  }
  const eventKind = (...names) => class extends Event { constructor(type, o) { super(type, o); for (const n of names) this[n[0]] = o && n[0] in o ? o[n[0]] : n[1]; } };
  const MODS = [["ctrlKey", false], ["metaKey", false], ["altKey", false], ["shiftKey", false]];
  const CustomEvent = eventKind(["detail", null]);
  const UIEvent = eventKind();
  const MouseEvent = eventKind(["button", 0], ["clientX", 0], ["clientY", 0], ["detail", 0], ...MODS);
  const KeyboardEvent = eventKind(["key", ""], ["code", ""], ["repeat", false], ["isComposing", false], ...MODS);
  const InputEvent = eventKind(["data", null], ["inputType", ""]);
  const FocusEvent = eventKind(["relatedTarget", null]);
  const ClipboardEvent = eventKind(["clipboardData", null]);
  const HashChangeEvent = eventKind(["oldURL", ""], ["newURL", ""]);
  const PopStateEvent = eventKind(["state", null]);
  class EventTarget {
    addEventListener(type, fn, o) {
      if (!fn) return;
      const c = !!(o && (o === true || o.capture)), all = (this._on = this._on || {}), list = (all[type] = all[type] || []);
      if (list.some((x) => x.fn === fn && x.c === c)) return;
      const entry = {fn, c, once: !!(o && o.once), passive: !!(o && o.passive)};
      list.push(entry);
      if (o && o.signal) o.signal.addEventListener("abort", () => this.removeEventListener(type, fn, o));
    }
    removeEventListener(type, fn, o) {
      const c = !!(o && (o === true || o.capture));
      if (this._on && this._on[type]) this._on[type] = this._on[type].filter((x) => !(x.fn === fn && x.c === c));
    }
    _run(e, capture) {
      e.currentTarget = this;
      for (const x of ((this._on && this._on[e.type]) || []).slice()) {
        if (e._now) break;
        if (capture !== null && x.c !== capture) continue;
        if (x.once) this.removeEventListener(e.type, x.fn, x.c);
        e._passive = x.passive;
        try { if (typeof x.fn === "function") x.fn.call(this, e); else x.fn.handleEvent(e); } catch (err) { hooks.error(err); }
        e._passive = false;
      }
      const own = this["on" + e.type];
      if (capture !== true && !e._now && typeof own === "function") { try { if (own.call(this, e) === false) e.preventDefault(); } catch (err) { hooks.error(err); } }
    }
    dispatchEvent(e) {
      const path = [];
      e.target = this; e._stop = e._now = false;
      for (let n = this; n; n = n.parentNode || (n === document ? window : null)) path.push(n);
      e._path = path;
      for (let i = path.length - 1; i > 0 && !e._stop; i--) path[i]._run(e, true);
      if (!e._stop) path[0]._run(e, null);
      if (e.bubbles) for (let i = 1; i < path.length && !e._stop; i++) path[i]._run(e, false);
      e.currentTarget = null;
      return !e.defaultPrevented;
    }
  }

  // ---- nodes ----------------------------------------------------------------------------------------------
  const observers = [];
  function changed(target, record) {
    for (const o of observers) for (const w of o.watch) {
      if (!(w.node === target || (w.o.subtree && w.node.contains(target)))) continue;
      if (record.type === "attributes" ? !(w.o.attributes || w.o.attributeFilter) || (w.o.attributeFilter && !w.o.attributeFilter.includes(record.attributeName)) : !w.o[record.type]) continue;
      o.records.push(Object.assign({target}, record));
      if (!o.due) { o.due = true; Promise.resolve().then(() => { o.due = false; const r = o.records.splice(0); if (r.length) try { o.fn(r, o.self); } catch (e) { hooks.error(e); } }); }
    }
  }
  class MutationObserver {
    constructor(fn) { this._o = {fn, watch: [], records: [], self: this}; }
    observe(node, o) { this._o.watch.push({node, o: o || {}}); if (!observers.includes(this._o)) observers.push(this._o); }
    disconnect() { this._o.watch = []; const i = observers.indexOf(this._o); if (i >= 0) observers.splice(i, 1); }
    takeRecords() { return this._o.records.splice(0); }
  }
  class Node extends EventTarget {
    constructor() { super(); this.childNodes = []; this.parentNode = null; }
    get ownerDocument() { return document; }
    get parentElement() { return this.parentNode instanceof Element ? this.parentNode : null; }
    get firstChild() { return this.childNodes[0] || null; }
    get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
    _beside(d) { const s = this.parentNode ? this.parentNode.childNodes : []; return s[s.indexOf(this) + d] || null; }
    get nextSibling() { return this.parentNode ? this._beside(1) : null; }
    get previousSibling() { return this.parentNode && this.parentNode.childNodes[0] !== this ? this._beside(-1) : null; }
    get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === document; }
    get nodeValue() { return null; }
    hasChildNodes() { return this.childNodes.length > 0; }
    contains(o) { for (let n = o; n; n = n.parentNode) if (n === this) return true; return false; }
    getRootNode() { let n = this; while (n.parentNode) n = n.parentNode; return n; }
    insertBefore(node, ref) {
      if (node instanceof DocumentFragment) { for (const c of node.childNodes.slice()) this.insertBefore(c, ref); return node; }
      if (!(node instanceof Node)) throw new TypeError("insertBefore: not a node");
      if (node.contains(this)) throw new DOMException("the new child contains the parent", "HierarchyRequestError");
      if (ref && ref.parentNode !== this) throw new DOMException("the reference is no child of this node", "NotFoundError");
      if (node === ref) return node;
      if (node.parentNode) node.parentNode.removeChild(node);
      const at = ref ? this.childNodes.indexOf(ref) : this.childNodes.length;
      this.childNodes.splice(at, 0, node); node.parentNode = this;
      changed(this, {type: "childList", addedNodes: [node], removedNodes: []});
      return node;
    }
    appendChild(node) { return this.insertBefore(node, null); }
    removeChild(node) {
      const at = this.childNodes.indexOf(node);
      if (at < 0) throw new DOMException("the node is no child of this node", "NotFoundError");
      this.childNodes.splice(at, 1); node.parentNode = null;
      changed(this, {type: "childList", addedNodes: [], removedNodes: [node]});
      return node;
    }
    replaceChild(node, old) { this.insertBefore(node, old); this.removeChild(old); return old; }
    cloneNode(deep) {
      const c = this._copy();
      if (deep) for (const k of this.childNodes) c.appendChild(k.cloneNode(true));
      return c;
    }
    compareDocumentPosition(o) {
      if (o === this) return 0;
      if (this.contains(o)) return 20;
      if (o.contains(this)) return 10;
      const order = []; walk(this.getRootNode(), (n) => { order.push(n); });
      return order.indexOf(o) > order.indexOf(this) ? 4 : 2;
    }
  }
  const toNodes = (list) => list.map((x) => x instanceof Node ? x : new Text(String(x)));
  function walk(node, fn) { for (const c of node.childNodes) { if (fn(c) === false) return false; if (walk(c, fn) === false) return false; } return true; }
  class CharacterData extends Node {
    constructor(data) { super(); this.data = String(data ?? ""); }
    get nodeValue() { return this.data; }
    set nodeValue(v) { this.data = String(v); }
    get textContent() { return this.data; }
    set textContent(v) { this.data = String(v); changed(this, {type: "characterData"}); }
    get length() { return this.data.length; }
    remove() { if (this.parentNode) this.parentNode.removeChild(this); }
    _copy() { return new this.constructor(this.data); }
  }
  class Text extends CharacterData { get nodeType() { return 3; } get nodeName() { return "#text"; } }
  class Comment extends CharacterData { get nodeType() { return 8; } get nodeName() { return "#comment"; } }
  class ParentNode_ extends Node {
    get children() { return this.childNodes.filter((n) => n instanceof Element); }
    get firstElementChild() { return this.children[0] || null; }
    get lastElementChild() { const c = this.children; return c[c.length - 1] || null; }
    get childElementCount() { return this.children.length; }
    get textContent() { let t = ""; walk(this, (n) => { if (n.nodeType === 3) t += n.data; }); return t; }
    set textContent(v) { this.replaceChildren(...(v === null || v === undefined || v === "" ? [] : [new Text(String(v))])); }
    append(...n) { for (const x of toNodes(n)) this.appendChild(x); }
    prepend(...n) { const at = this.firstChild; for (const x of toNodes(n)) this.insertBefore(x, at); }
    replaceChildren(...n) { for (const c of this.childNodes.slice()) this.removeChild(c); this.append(...n); }
    querySelectorAll(sel) { const out = [], test = compile(sel); walk(this, (n) => { if (n instanceof Element && test(n, this)) out.push(n); }); return out; }
    querySelector(sel) { let hit = null; const test = compile(sel); walk(this, (n) => { if (n instanceof Element && test(n, this)) { hit = n; return false; } }); return hit; }
    getElementsByTagName(t) { return this.querySelectorAll(t); }
    getElementsByClassName(c) { return this.querySelectorAll(c.trim().split(/\s+/).map((x) => "." + x).join("")); }
  }
  class DocumentFragment extends ParentNode_ {
    get nodeType() { return 11; } get nodeName() { return "#document-fragment"; }
    getElementById(id) { return this.querySelector(`[id="${id}"]`); }
    _copy() { return new DocumentFragment(); }
  }

  // ---- elements ------------------------------------------------------------------------------------------------
  const TEXT_ATTRS = {id: "id", className: "class", title: "title", name: "name", placeholder: "placeholder", alt: "alt", rel: "rel", target: "target", htmlFor: "for", lang: "lang",
    min: "min", max: "max", step: "step", autocomplete: "autocomplete", inputMode: "inputmode", accept: "accept", role: "role", src: "src", content: "content", download: "download", label: "label", pattern: "pattern", scope: "scope", width: "width", height: "height"};
  const BOOL_ATTRS = {hidden: "hidden", disabled: "disabled", required: "required", readOnly: "readonly", multiple: "multiple", autofocus: "autofocus", open: "open", inert: "inert", noValidate: "novalidate"};
  const FIELD = new Set(["input", "textarea", "select", "button", "output"]), CLICKED = new Set(["checkbox", "radio"]);
  class Element extends ParentNode_ {
    constructor(name, svg) { super(); this.localName = name; this._svg = !!svg; this._attr = new Map(); this.scrollTop = 0; this.scrollLeft = 0; }
    get nodeType() { return 1; }
    get tagName() { return this._svg ? this.localName : this.localName.toUpperCase(); }
    get nodeName() { return this.tagName; }
    get namespaceURI() { return this._svg ? "http://www.w3.org/2000/svg" : "http://www.w3.org/1999/xhtml"; }
    get attributes() { return [...this._attr].map(([name, value]) => ({name, value})); }
    getAttribute(k) { k = this._svg ? k : k.toLowerCase(); return this._attr.has(k) ? this._attr.get(k) : null; }
    getAttributeNames() { return [...this._attr.keys()]; }
    hasAttribute(k) { return this._attr.has(this._svg ? k : k.toLowerCase()); }
    setAttribute(k, v) { k = this._svg ? k : String(k).toLowerCase(); this._attr.set(k, String(v)); changed(this, {type: "attributes", attributeName: k}); }
    setAttributeNS(ns, k, v) { this.setAttribute(k, v); }
    removeAttribute(k) { k = this._svg ? k : k.toLowerCase(); if (this._attr.delete(k)) changed(this, {type: "attributes", attributeName: k}); }
    toggleAttribute(k, on) { const want = on === undefined ? !this.hasAttribute(k) : !!on; if (want) { if (!this.hasAttribute(k)) this.setAttribute(k, ""); } else this.removeAttribute(k); return want; }
    get classList() {
      const e = this, get = () => (e.getAttribute("class") || "").split(/\s+/).filter(Boolean), put = (l) => e.setAttribute("class", l.join(" "));
      return {add: (...c) => put([...new Set(get().concat(c))]), remove: (...c) => put(get().filter((x) => !c.includes(x))), contains: (c) => get().includes(c),
        toggle: (c, on) => { const want = on === undefined ? !get().includes(c) : !!on; put(want ? [...new Set(get().concat(c))] : get().filter((x) => x !== c)); return want; },
        replace: (a, b) => { const l = get(); if (!l.includes(a)) return false; put(l.map((x) => x === a ? b : x)); return true; },
        get length() { return get().length; }, get value() { return get().join(" "); }, toString: () => get().join(" "), [Symbol.iterator]: () => get()[Symbol.iterator]()};
    }
    get dataset() {
      const e = this;
      return new Proxy({}, {get: (t, k) => typeof k === "string" && e.hasAttribute("data-" + kebab(k)) ? e.getAttribute("data-" + kebab(k)) : undefined, has: (t, k) => e.hasAttribute("data-" + kebab(k)),
        set: (t, k, v) => { e.setAttribute("data-" + kebab(k), v); return true; }, deleteProperty: (t, k) => { e.removeAttribute("data-" + kebab(k)); return true; },
        ownKeys: () => e.getAttributeNames().filter((n) => n.startsWith("data-")).map((n) => camel(n.slice(5))), getOwnPropertyDescriptor: () => ({enumerable: true, configurable: true})});
    }
    get style() {
      const e = this, get = () => Object.fromEntries((e.getAttribute("style") || "").split(/;(?![^(]*\))/).map((x) => x.split(/:(.*)/s).slice(0, 2).map((y) => y.trim())).filter((x) => x[0] && x[1])),
        put = (o) => { const t = Object.keys(o).filter((k) => o[k] !== "").map((k) => `${k}: ${o[k]}`).join("; "); if (t) e.setAttribute("style", t); else e.removeAttribute("style"); };
      return this._style || (this._style = new Proxy({}, {
        get: (t, k) => k === "setProperty" ? (n, v) => put(Object.assign(get(), {[n]: String(v ?? "")})) : k === "removeProperty" ? (n) => put(Object.assign(get(), {[n]: ""})) : k === "getPropertyValue" ? (n) => get()[n] || ""
          : k === "cssText" ? e.getAttribute("style") || "" : typeof k === "string" ? get()[kebab(k)] || "" : undefined,
        set: (t, k, v) => { if (k === "cssText") e.setAttribute("style", v); else put(Object.assign(get(), {[kebab(k)]: String(v ?? "")})); return true; },
        ownKeys: () => Object.keys(get()).map(camel), getOwnPropertyDescriptor: () => ({enumerable: true, configurable: true})}));
    }
    set style(v) { this.setAttribute("style", v); }
    get innerHTML() { return this.localName === "template" ? inner(this.content) : inner(this); }
    set innerHTML(v) { const to = this.localName === "template" ? this.content : this; to.replaceChildren(); parse(String(v ?? ""), to, this._svg); }
    get outerHTML() { return outer(this); }
    set outerHTML(v) { const f = new DocumentFragment(); parse(String(v), f); this.replaceWith(f); }
    get innerText() { return seenText(this); }
    set innerText(v) { this.textContent = v; }
    insertAdjacentElement(where, n) {
      if (where === "beforebegin") this.parentNode.insertBefore(n, this); else if (where === "afterend") this.parentNode.insertBefore(n, this.nextSibling);
      else if (where === "afterbegin") this.insertBefore(n, this.firstChild); else this.appendChild(n);
      return n;
    }
    insertAdjacentHTML(where, v) { const f = new DocumentFragment(); parse(String(v), f); this.insertAdjacentElement(where, f); }
    insertAdjacentText(where, v) { this.insertAdjacentElement(where, new Text(v)); }
    get nextElementSibling() { let n = this.nextSibling; while (n && !(n instanceof Element)) n = n.nextSibling; return n; }
    get previousElementSibling() { let n = this.previousSibling; while (n && !(n instanceof Element)) n = n.previousSibling; return n; }
    before(...n) { for (const x of toNodes(n)) this.parentNode.insertBefore(x, this); }
    after(...n) { const at = this.nextSibling; for (const x of toNodes(n)) this.parentNode.insertBefore(x, at); }
    replaceWith(...n) { const p = this.parentNode, at = this.nextSibling; if (!p) return; p.removeChild(this); for (const x of toNodes(n)) p.insertBefore(x, at); }
    remove() { if (this.parentNode) this.parentNode.removeChild(this); }
    matches(sel) { return compile(sel)(this, this.getRootNode()); }
    closest(sel) { const t = compile(sel); for (let n = this; n instanceof Element; n = n.parentNode) if (t(n, this)) return n; return null; }
    _copy() { const c = make(this.localName, this._svg); for (const [k, v] of this._attr) c._attr.set(k, v); if ("_value" in this) c._value = this._value; if ("_checked" in this) c._checked = this._checked; return c; }
    getBoundingClientRect() { return {x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0}; }
    getClientRects() { return this.checkVisibility() ? [this.getBoundingClientRect()] : []; }
    get offsetParent() { return this.checkVisibility() ? this.parentElement : null; }
    get offsetWidth() { return 0; } get offsetHeight() { return 0; } get offsetTop() { return 0; } get offsetLeft() { return 0; } get clientWidth() { return 0; } get clientHeight() { return 0; } get scrollHeight() { return 0; } get scrollWidth() { return 0; }
    checkVisibility() { return visible(this); }
    scrollIntoView() { window._scrolledTo = this.id || this.localName; }
    scrollTo() {} scrollBy() {}
    animate() { return {finished: Promise.resolve(), cancel() {}, finish() {}, play() {}, pause() {}, addEventListener() {}}; }
    getAnimations() { return []; }
    setPointerCapture() {} releasePointerCapture() {}
    getTotalLength() { return 1; }
    // focus and clicks
    get tabIndex() { const v = this.getAttribute("tabindex"); return v !== null && !isNaN(parseInt(v, 10)) ? parseInt(v, 10) : focusable(this) ? 0 : -1; }
    set tabIndex(v) { this.setAttribute("tabindex", v); }
    focus() {
      if (!focusable(this) || !visible(this) || this.closest("[inert]")) return;
      const was = document.activeElement;
      if (was === this) return;
      active = this;
      if (was && was !== document.body) { was.dispatchEvent(new FocusEvent("blur", {relatedTarget: this})); was.dispatchEvent(new FocusEvent("focusout", {bubbles: true, relatedTarget: this})); }
      this.dispatchEvent(new FocusEvent("focus", {relatedTarget: was})); this.dispatchEvent(new FocusEvent("focusin", {bubbles: true, relatedTarget: was}));
    }
    blur() { if (document.activeElement !== this) return; active = null; this.dispatchEvent(new FocusEvent("blur")); this.dispatchEvent(new FocusEvent("focusout", {bubbles: true})); }
    click(o) { click(this, o); }
  }
  for (const [p, a] of Object.entries(TEXT_ATTRS)) Object.defineProperty(Element.prototype, p, {configurable: true, get() { return this.getAttribute(a) || ""; }, set(v) { this.setAttribute(a, v); }});
  for (const [p, a] of Object.entries(BOOL_ATTRS)) Object.defineProperty(Element.prototype, p, {configurable: true, get() { return this.hasAttribute(a); }, set(v) {
    const was = this.hasAttribute(a); this.toggleAttribute(a, !!v);
    if (p === "open" && this.localName === "details" && was !== !!v) hooks.task(() => this.dispatchEvent(new Event("toggle")));
  }});
  for (const p of ["Expanded", "Pressed", "Selected", "Checked", "Label", "Hidden", "Current", "Controls", "Disabled", "Live", "Busy"])
    Object.defineProperty(Element.prototype, "aria" + p, {configurable: true, get() { return this.getAttribute("aria-" + p.toLowerCase()); }, set(v) { if (v === null) this.removeAttribute("aria-" + p.toLowerCase()); else this.setAttribute("aria-" + p.toLowerCase(), v); }});

  function focusable(e) {
    if (e.hasAttribute("tabindex")) return !e.disabled;
    if (FIELD.has(e.localName) && e.localName !== "output") return !e.disabled && e.getAttribute("type") !== "hidden";
    return (e.localName === "a" && e.hasAttribute("href")) || e.localName === "summary" || e.getAttribute("contenteditable") === "true";
  }
  // attached, and nothing on it or above it hides it (classes are not read: see hooks.hiddenBy)
  function visible(e) {
    if (!e.isConnected) return false;
    for (let n = e; n instanceof Element; n = n.parentNode) {
      if (n.hasAttribute("hidden") || (n.localName === "dialog" && !n.hasAttribute("open")) || (n.style && n.style.display === "none")) return false;
      if (hooks.hiddenBy && hooks.hiddenBy(n)) return false;
      const p = n.parentNode;
      if (p instanceof Element && p.localName === "details" && !p.hasAttribute("open") && p.querySelector("summary") !== n) return false;
    }
    return true;
  }
  const BLOCK = new Set("address article aside blockquote br button dd details dialog div dl dt fieldset figure footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol option p pre section summary table td th tr ul".split(" "));
  // the text a learner sees in `e`, blocks on lines of their own; a field shows its value
  function seenText(e) {
    if (e instanceof Element && !visible(e)) return "";
    let t = "";
    (function go(n) {
      for (const c of n.childNodes) {
        if (c.nodeType === 3) t += c.data.replace(/\s+/g, " ");
        else if (c instanceof Element) {
          if (RAW.has(c.localName) || c.localName === "noscript" || c.localName === "template" || !visible(c)) continue;
          const b = BLOCK.has(c.localName);
          if (b) t += "\n";
          if (c.localName === "input" && !CLICKED.has(c.type)) t += c.value; else if (c.localName === "textarea") t += c.value; else if (c.localName === "select") t += c.selectedOptions.map((o) => o.text).join(", "); else go(c);
          if (b) t += "\n";
        }
      }
    })(e);
    return t.replace(/[ \t]*\n\s*/g, "\n").replace(/ {2,}/g, " ").trim();
  }

  class HTMLElement extends Element {}
  class SVGElement extends Element {}
  const kinds = {};
  const kind = (names, C) => { for (const n of names.split(" ")) kinds[n] = C; return C; };
  const HTMLAnchorElement = kind("a area", class extends HTMLElement {
    get href() { const h = this.getAttribute("href"); if (h === null) return ""; try { return new URL(h, window.location.href).href; } catch (e) { return h; } }
    set href(v) { this.setAttribute("href", v); }
  });
  const HTMLInputElement = kind("input", class extends HTMLElement {
    get type() { return (this.getAttribute("type") || "text").toLowerCase(); } set type(v) { this.setAttribute("type", v); }
    get defaultValue() { return this.getAttribute("value") || ""; }
    get value() { return "_value" in this ? this._value : CLICKED.has(this.type) ? this.getAttribute("value") ?? "on" : this.defaultValue; }
    set value(v) {
      v = v === null || v === undefined ? "" : String(v);
      if (this.type === "file") { if (v === "") this.files = []; return; }
      if (CLICKED.has(this.type)) { this.setAttribute("value", v); return; }
      if (this.type === "number" && v !== "" && !/^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(v.trim())) v = "";       // a number field takes nothing else
      this._value = v;
    }
    get valueAsNumber() { return this.value === "" ? NaN : Number(this.value); }
    get checked() { return "_checked" in this ? this._checked : this.hasAttribute("checked"); }
    set checked(v) {
      this._checked = !!v;
      if (v && this.type === "radio" && this.name) for (const o of group(this)) if (o !== this) o._checked = false;
    }
    get defaultChecked() { return this.hasAttribute("checked"); }
    get files() { return this._files || []; } set files(v) { this._files = v || []; }
    get form() { return this.closest("form"); }
    get labels() { return labelsOf(this); }
    get validity() { const v = this.value, n = Number(v); const bad = (this.required && !v) || (this.type === "number" && v !== "" && ((this.min !== "" && n < +this.min) || (this.max !== "" && n > +this.max))); return {valid: !bad}; }
    checkValidity() { return this.validity.valid; } reportValidity() { return this.validity.valid; } setCustomValidity() {}
    select() { this.focus(); } setSelectionRange() {} showPicker() {}
  });
  const HTMLTextAreaElement = kind("textarea", class extends HTMLElement {
    get type() { return "textarea"; }
    get value() { return "_value" in this ? this._value : this.textContent; } set value(v) { this._value = v === null || v === undefined ? "" : String(v); }
    get defaultValue() { return this.textContent; }
    get maxLength() { return this.hasAttribute("maxlength") ? +this.getAttribute("maxlength") : -1; }
    get form() { return this.closest("form"); } get labels() { return labelsOf(this); }
    select() { this.focus(); } setSelectionRange() {} checkValidity() { return true; }
  });
  const HTMLSelectElement = kind("select", class extends HTMLElement {
    get type() { return "select-one"; }
    get options() { return this.querySelectorAll("option"); } get length() { return this.options.length; }
    get selectedIndex() { const o = this.options, at = o.findIndex((x) => x._sel === true); if (at >= 0) return at; const byAttr = o.findIndex((x) => x._sel === undefined && x.hasAttribute("selected")); return byAttr >= 0 ? byAttr : this._none ? -1 : o.length ? 0 : -1; }
    set selectedIndex(i) { this._none = i < 0; this.options.forEach((o, k) => { o._sel = k === i; }); }
    get selectedOptions() { const o = this.options[this.selectedIndex]; return o ? [o] : []; }
    get value() { const o = this.options[this.selectedIndex]; return o ? o.value : ""; }
    set value(v) { this.selectedIndex = this.options.findIndex((o) => o.value === String(v)); }
    add(o) { this.appendChild(o); }
    get form() { return this.closest("form"); } get labels() { return labelsOf(this); }
  });
  const HTMLOptionElement = kind("option", class extends HTMLElement {
    get value() { return this.getAttribute("value") ?? this.text; } set value(v) { this.setAttribute("value", v); }
    get text() { return this.textContent.replace(/\s+/g, " ").trim(); } set text(v) { this.textContent = v; }
    get selected() { const s = this.closest("select"); return !!s && s.selectedOptions[0] === this; }
    set selected(v) { const s = this.closest("select"); if (s && v) s.selectedIndex = s.options.indexOf(this); }
  });
  const HTMLButtonElement = kind("button", class extends HTMLElement {
    get type() { return (this.getAttribute("type") || "submit").toLowerCase(); } set type(v) { this.setAttribute("type", v); }
    get value() { return this.getAttribute("value") || ""; } set value(v) { this.setAttribute("value", v); }
    get form() { return this.closest("form"); }
  });
  kind("output", class extends HTMLElement { get value() { return this.textContent; } set value(v) { this.textContent = v; } });
  kind("progress meter", class extends HTMLElement { get value() { return +this.getAttribute("value") || 0; } set value(v) { this.setAttribute("value", v); } });
  const HTMLFormElement = kind("form", class extends HTMLElement {
    get elements() { return this.querySelectorAll("input,select,textarea,button,output"); }
    requestSubmit(by) { this.dispatchEvent(Object.assign(new Event("submit", {bubbles: true, cancelable: true}), {submitter: by || null})) && hooks.error(new Error("a form was sent: the host has nowhere to send it")); }
    submit() { hooks.error(new Error("a form was sent: the host has nowhere to send it")); }
    reset() { for (const e of this.elements) { delete e._value; delete e._checked; } this.dispatchEvent(new Event("reset", {bubbles: true})); }
    checkValidity() { return this.elements.every((e) => !e.checkValidity || e.checkValidity()); }
  });
  const HTMLDialogElement = kind("dialog", class extends HTMLElement {
    show() { this.open = true; }
    showModal() { if (this.open) throw new DOMException("the dialog is open", "InvalidStateError"); if (!this.isConnected) throw new DOMException("the dialog is not in the page", "InvalidStateError"); this._from = document.activeElement; this.open = true; this._modal = true; const f = this.querySelector("[autofocus]") || this.querySelectorAll("*").find((e) => focusable(e) && visible(e)); if (f) f.focus(); }
    close(v) { if (!this.open) return; if (v !== undefined) this.returnValue = v; this.open = false; this._modal = false; if (this._from && this._from.isConnected && this._from !== document.body) this._from.focus(); hooks.task(() => this.dispatchEvent(new Event("close"))); }
  });
  kind("template", class extends HTMLElement { get content() { return this._content || (this._content = new DocumentFragment()); } });
  const HTMLImageElement = kind("img", class extends HTMLElement { get complete() { return true; } get naturalWidth() { return 0; } decode() { return Promise.resolve(); } });
  const drawn = window._drawn = [];
  const HTMLCanvasElement = kind("canvas", class extends HTMLElement {
    get width() { return this._w || 0; } set width(v) { this._w = v; } get height() { return this._h || 0; } set height(v) { this._h = v; }
    getContext() { return {fillRect() {}, drawImage(p, x, y, w, h) { drawn.push([w, h]); }, clearRect() {}}; }
    toDataURL(type, q) { const j = hooks.jpeg || {}; return type === "image/jpeg" ? j[String(q)] || j.default || "data:," : "data:,"; }
  });
  const labelsOf = (e) => document.querySelectorAll("label").filter((l) => controlOf(l) === e);
  const controlOf = (l) => l.htmlFor ? document.getElementById(l.htmlFor) : l.querySelector("input,select,textarea,button");
  const group = (r) => (r.closest("form") || r.getRootNode()).querySelectorAll("input").filter((o) => o.type === "radio" && o.name === r.name);
  function make(name, svg) { const C = svg ? SVGElement : kinds[name] || HTMLElement; return new C(name, svg); }

  // ---- the default action of a click --------------------------------------------------------------------------------
  let labelling = false;
  function click(e, o) {
    if (FIELD.has(e.localName) && e.disabled) return;
    const box = e.localName === "input" && CLICKED.has(e.type) ? e : null, was = box && e.checked, others = box && e.type === "radio" && e.name ? group(e).filter((x) => x.checked) : [];
    if (box) e.checked = e.type === "radio" ? true : !was;                      // before the listeners, as browsers do
    const ev = new MouseEvent("click", Object.assign({bubbles: true, cancelable: true, detail: 0}, o));
    ev.isTrusted = !!(o && o.trusted);
    if (!e.dispatchEvent(ev)) { if (box) { e.checked = was; for (const x of others) x.checked = true; } return; }
    if (box) { if (e.checked !== was && e.isConnected) { e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); } return; }
    for (let n = e; n instanceof Element; n = n.parentNode) {
      if (n.localName === "a" && n.hasAttribute("href")) return follow(n);
      if (n.localName === "button") { if (n.type === "submit" && n.form) n.form.requestSubmit(n); return; }
      if (n.localName === "summary" && n.parentNode.localName === "details") { n.parentNode.open = !n.parentNode.open; return; }
      if (n.localName === "label" && !labelling) { const c = controlOf(n); if (c && c !== e && !c.contains(e)) { labelling = true; try { c.focus(); click(c, o); } finally { labelling = false; } } return; }
      if (n !== e && FIELD.has(n.localName)) return;
    }
  }
  function follow(a) {
    const h = a.getAttribute("href");
    if (h.startsWith("#")) { window.location.hash = h; return; }
    hooks.open(a.href, a);
  }

  // ---- HTML in and out ---------------------------------------------------------------------------------------------------
  const inner = (n) => n.childNodes.map(outer).join("");
  function outer(n) {
    if (n.nodeType === 3) return n.parentNode && RAW.has(n.parentNode.localName) ? n.data : encText(n.data);
    if (n.nodeType === 8) return `<!--${n.data}-->`;
    if (n.nodeType === 11) return inner(n);
    const at = [...n._attr].map(([k, v]) => ` ${k}="${encAttr(v)}"`).join("");
    return VOID.has(n.localName) && !n._svg ? `<${n.localName}${at}>` : `<${n.localName}${at}>${n.innerHTML}</${n.localName}>`;
  }
  // an element that a start tag closes when it is still open
  const CLOSES = {li: ["li"], dt: ["dt", "dd"], dd: ["dt", "dd"], tr: ["tr", "td", "th"], td: ["td", "th"], th: ["td", "th"], option: ["option"], tbody: ["thead", "tbody", "tr", "td", "th"], thead: ["thead"]};
  const SCOPE = new Set(["ul", "ol", "dl", "table", "select", "template"]);
  const NO_P = new Set("address article aside blockquote details dialog div dl fieldset figure footer form h1 h2 h3 h4 h5 h6 header hr main nav ol p pre section table ul".split(" "));
  const TAG = /<!--([\s\S]*?)-->|<!doctype[^>]*>|<\/([a-zA-Z][^\s>/]*)[^>]*>|<([a-zA-Z][^\s>/]*)((?:\s+[^\s=>"'/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+))?|\s*\/(?!>)|\s+)*)\s*(\/?)>/gi;
  function parse(text, root, svg) {
    const stack = [{node: root, svg: !!svg}], top = () => stack[stack.length - 1];
    const put = (n) => top().node.appendChild(n), addText = (t, raw) => { if (t) put(new Text(raw ? t : decode(t))); };
    let at = 0, m;
    TAG.lastIndex = 0;
    while ((m = TAG.exec(text))) {
      addText(text.slice(at, m.index)); at = TAG.lastIndex;
      if (m[1] !== undefined) put(new Comment(m[1]));
      else if (m[2]) {
        const name = top().svg ? m[2] : m[2].toLowerCase();
        for (let i = stack.length - 1; i > 0; i--) if (stack[i].node.localName.toLowerCase() === name.toLowerCase()) { stack.length = i; break; }
      } else if (m[3]) {
        const low = m[3].toLowerCase(), inSvg = top().svg || low === "svg", name = inSvg ? m[3] : low;
        const shut = inSvg ? null : CLOSES[name];
        if (shut) for (let i = stack.length - 1; i > 0 && !SCOPE.has(stack[i].node.localName); i--) if (shut.includes(stack[i].node.localName)) stack.length = i;
        if (!inSvg && NO_P.has(name) && top().node.localName === "p") stack.pop();
        const e = make(name, inSvg);
        for (const a of m[4].matchAll(/([^\s=>"'/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g)) { const k = inSvg ? a[1] : a[1].toLowerCase(); if (!e._attr.has(k)) e._attr.set(k, decode(a[2] ?? a[3] ?? a[4] ?? "")); }
        put(e);
        if (!inSvg && RAW.has(name)) {
          const end = text.slice(at).search(new RegExp(`</${name}\\s*>`, "i")), stop = end < 0 ? text.length : at + end;
          if (stop > at) e.appendChild(new Text(text.slice(at, stop)));
          at = end < 0 ? text.length : text.indexOf(">", stop) + 1; TAG.lastIndex = at;
        } else if (!(VOID.has(name) && !inSvg) && !(m[5] && inSvg)) stack.push({node: name === "template" && !inSvg ? e.content : e, svg: inSvg && low !== "foreignobject"});
      }
    }
    addText(text.slice(at));
  }

  // ---- selectors --------------------------------------------------------------------------------------------------------------
  const compiled = new Map();
  function compile(sel) {
    if (compiled.has(sel)) return compiled.get(sel);
    const list = splitTop(String(sel), ",").map(complex), test = (e, scope) => list.some((f) => f(e, scope));
    compiled.set(sel, test);
    return test;
  }
  function splitTop(s, by) {
    const out = [""]; let depth = 0, quote = null;
    for (const c of s) {
      if (quote) { if (c === quote) quote = null; } else if (c === '"' || c === "'") quote = c; else if (c === "(" || c === "[") depth++; else if (c === ")" || c === "]") depth--;
      if (c === by && !depth && !quote) out.push(""); else out[out.length - 1] += c;
    }
    return out.map((x) => x.trim());
  }
  function complex(s) {
    const steps = []; let rest = s.trim(), comb = " ";
    const first = /^[>+~]/.exec(rest);
    if (first) { comb = first[0]; rest = rest.slice(1).trim(); steps.push({test: (e, scope) => e === scope, comb: " "}); }
    while (rest) {
      const [test, used] = compound(rest);
      steps.push({test, comb}); rest = rest.slice(used);
      const c = /^\s*([>+~])\s*|^\s+/.exec(rest);
      if (rest && !c) throw new DOMException("selector not known here: " + s, "SyntaxError");
      if (c) { comb = c[1] || " "; rest = rest.slice(c[0].length); }
    }
    return function match(e, scope, i = steps.length - 1) {
      if (!steps[i].test(e, scope)) return false;
      if (i === 0) return true;
      const c = steps[i].comb;
      if (c === ">") return e.parentNode instanceof Node && (e.parentNode instanceof Element || steps[i - 1].test(e.parentNode, scope)) && match(e.parentNode, scope, i - 1);
      if (c === "+") return !!e.previousElementSibling && match(e.previousElementSibling, scope, i - 1);
      if (c === "~") { for (let n = e.previousElementSibling; n; n = n.previousElementSibling) if (match(n, scope, i - 1)) return true; return false; }
      for (let n = e.parentNode; n; n = n.parentNode) if ((n instanceof Element || n === scope) && match(n, scope, i - 1)) return true;
      return false;
    };
  }
  function compound(s) {
    const tests = []; let at = 0, m;
    const eat = (re) => { m = re.exec(s.slice(at)); if (m) at += m[0].length; return m; };
    while (at < s.length && !/[\s>+~]/.test(s[at])) {
      if (eat(/^\*/)) tests.push(() => true);
      else if (eat(/^#((?:[\w-]|\\.)+)/)) { const v = m[1].replace(/\\/g, ""); tests.push((e) => e instanceof Element && e.id === v); }
      else if (eat(/^\.((?:[\w-]|\\.)+)/)) { const v = m[1].replace(/\\/g, ""); tests.push((e) => e instanceof Element && e.classList.contains(v)); }
      else if (eat(/^\[\s*([\w:-]+)\s*(?:([~|^$*]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]\s]+))\s*(i)?\s*)?\]/)) {
        const [, k, op] = m, v = m[3] ?? m[4] ?? m[5], ci = !!m[6];
        tests.push((e) => {
          if (!(e instanceof Element)) return false;
          let a = e.getAttribute(k), w = v;
          if (a === null) return false;
          if (!op) return true;
          if (ci) { a = a.toLowerCase(); w = w.toLowerCase(); }
          return op === "=" ? a === w : op === "~=" ? a.split(/\s+/).includes(w) : op === "|=" ? a === w || a.startsWith(w + "-") : w !== "" && (op === "^=" ? a.startsWith(w) : op === "$=" ? a.endsWith(w) : a.includes(w));
        });
      } else if (s[at] === ":") {
        eat(/^::?([\w-]+)/);
        const name = m[1]; let arg = null;
        if (s[at] === "(") { let d = 0, i = at; do { if (s[i] === "(") d++; if (s[i] === ")") d--; i++; } while (d && i < s.length); arg = s.slice(at + 1, i - 1); at = i; }
        tests.push(pseudo(name, arg));
      } else if (eat(/^[\w-]+/)) { const v = m[0].toLowerCase(); tests.push((e) => e instanceof Element && e.localName.toLowerCase() === v); }
      else throw new DOMException("selector not known here: " + s, "SyntaxError");
    }
    return [(e, scope) => tests.every((t) => t(e, scope)), at];
  }
  function pseudo(name, arg) {
    const kids = (e) => e.parentNode ? e.parentNode.children : [e];
    switch (name) {
      case "not": { const t = compile(arg); return (e, s) => !t(e, s); }
      case "is": case "where": { const t = compile(arg); return (e, s) => t(e, s); }
      case "has": { const list = splitTop(arg, ","); return (e) => list.some((x) => { const t = compile(/^[>+~]/.test(x) ? x : x); let hit = false; walk(e, (n) => { if (n instanceof Element && t(n, e)) { hit = true; return false; } }); return hit; }); }
      case "scope": return (e, s) => e === s;
      case "root": return (e) => e === document.documentElement;
      case "checked": return (e) => e.checked === true || e.selected === true;
      case "disabled": return (e) => FIELD.has(e.localName) && e.disabled;
      case "enabled": return (e) => FIELD.has(e.localName) && !e.disabled;
      case "empty": return (e) => !e.childNodes.length;
      case "focus": case "focus-visible": return (e) => document.activeElement === e;
      case "focus-within": return (e) => e.contains(document.activeElement);
      case "first-child": return (e) => kids(e)[0] === e;
      case "last-child": return (e) => { const k = kids(e); return k[k.length - 1] === e; };
      case "only-child": return (e) => kids(e).length === 1;
      case "first-of-type": return (e) => kids(e).find((x) => x.localName === e.localName) === e;
      case "last-of-type": return (e) => kids(e).filter((x) => x.localName === e.localName).pop() === e;
      case "nth-child": { const m = /^\s*(?:(odd|even)|(?:([+-]?\d*)n)?\s*([+-]?\s*\d+)?)\s*$/.exec(arg); const a = m[1] ? 2 : m[2] === undefined ? 0 : m[2] === "" || m[2] === "+" ? 1 : m[2] === "-" ? -1 : +m[2], b = m[1] ? (m[1] === "odd" ? 1 : 0) : m[3] ? +m[3].replace(/\s/g, "") : 0;
        return (e) => { const i = kids(e).indexOf(e) + 1; return a ? (i - b) / a >= 0 && (i - b) % a === 0 : i === b; }; }
      case "hover": case "active": return () => false;
      default: throw new DOMException("selector not known here: :" + name, "SyntaxError");
    }
  }

  // ---- the document --------------------------------------------------------------------------------------------------------------
  let active = null;
  class DOMException extends Error { constructor(msg, name) { super(msg); this.name = name || "Error"; } }
  class Document extends ParentNode_ {
    get nodeType() { return 9; } get nodeName() { return "#document"; }
    get documentElement() { return this.children[0]; }
    get head() { return this.querySelector("head"); } get body() { return this.querySelector("body"); }
    get activeElement() { if (active && !visible(active)) active = null; return active || this.body; }
    get title() { const t = this.querySelector("title"); return t ? t.textContent : ""; } set title(v) { const t = this.querySelector("title"); if (t) t.textContent = v; }
    get hidden() { return this.visibilityState === "hidden"; }
    get readyState() { return this._ready || "loading"; }
    get defaultView() { return window; } get scrollingElement() { return this.documentElement; } get location() { return window.location; }
    getElementById(id) { let hit = null; walk(this, (n) => { if (n._attr && n._attr.get("id") === String(id)) { hit = n; return false; } }); return hit; }
    createElement(n) { return make(String(n).toLowerCase()); }
    createElementNS(ns, n) { return make(n, /svg/.test(ns)); }
    createTextNode(t) { return new Text(t); } createComment(t) { return new Comment(t); } createDocumentFragment() { return new DocumentFragment(); }
    createRange() { const r = {selectNodeContents(n) { r._n = n; }, selectNode(n) { r._n = n; }, setStart() {}, setEnd() {}, collapse() {}, cloneRange: () => r, toString: () => r._n ? r._n.textContent : "", getBoundingClientRect: () => ({top: 0, left: 0, width: 0, height: 0})}; return r; }
    execCommand() { return false; } hasFocus() { return true; } getSelection() { return window.getSelection(); }
    get fonts() { return {ready: Promise.resolve(), addEventListener() {}}; }
  }
  const document = new Document();
  document.visibilityState = "visible";
  parse(html.replace(/^\ufeff/, ""), document);

  // ---- the window: address, history, scrolling --------------------------------------------------------------------------------------
  Object.assign(window, {document, Event, CustomEvent, UIEvent, MouseEvent, PointerEvent: MouseEvent, KeyboardEvent, InputEvent, FocusEvent, ClipboardEvent, HashChangeEvent, PopStateEvent, EventTarget, MutationObserver,
    Node, Element, HTMLElement, SVGElement, Text, Comment, DocumentFragment, Document, DOMException, HTMLAnchorElement, HTMLInputElement, HTMLTextAreaElement, HTMLSelectElement, HTMLOptionElement, HTMLButtonElement, HTMLFormElement, HTMLDialogElement, HTMLImageElement, HTMLCanvasElement});
  const onWindow = new EventTarget();
  for (const k of ["addEventListener", "removeEventListener", "_run", "dispatchEvent"]) window[k] = EventTarget.prototype[k].bind(window);
  void onWindow;
  const BASE = "https://folio.test/", entries = [{hash: hooks.hash || "", state: null}]; let here = 0;
  const heard = (from, pop) => hooks.task(() => {
    if (pop) window.dispatchEvent(new PopStateEvent("popstate", {state: entries[here].state}));
    if (from !== entries[here].hash) window.dispatchEvent(new HashChangeEvent("hashchange", {oldURL: BASE + from, newURL: BASE + entries[here].hash}));
  });
  const toAnchor = (h) => { if (h === "" || h === "#") window.scrollY = 0; else { const e = document.getElementById(decodeURIComponent(h.slice(1))); if (e) { window.scrollY = 0; window._scrolledTo = e.id; } } };
  window.location = {
    get hash() { const h = entries[here].hash; return h === "#" ? "" : h; },
    set hash(v) { v = String(v); const h = v === "" ? "" : v[0] === "#" ? v : "#" + v, now = h === "#" ? "" : h, was = entries[here].hash; toAnchor(now); if (now === was) return; entries.splice(here + 1); entries.push({hash: now, state: null}); here++; heard(was, false); },
    get href() { return BASE + entries[here].hash; }, set href(v) { hooks.open(new URL(v, BASE).href, null); },
    origin: "https://folio.test", protocol: "https:", host: "folio.test", hostname: "folio.test", pathname: "/", search: "",
    reload() { hooks.reload(); }, assign(v) { this.href = v; }, replace(v) { if (String(v)[0] === "#") { const was = entries[here].hash; entries[here].hash = v; heard(was, false); } else this.href = v; }, toString() { return this.href; },
  };
  const step = (n) => { const to = here + n; if (n && to >= 0 && to < entries.length) hooks.task(() => { const was = entries[here].hash; here = to; heard(was, true); }); };
  const stateUrl = (u) => u === undefined || u === null ? entries[here].hash : (String(u).match(/#.*/) || [""])[0];
  window.history = {scrollRestoration: "auto", get length() { return entries.length; }, get state() { return entries[here].state; },
    pushState(s, t, u) { const h = stateUrl(u); entries.splice(here + 1); entries.push({hash: h, state: s}); here++; }, replaceState(s, t, u) { entries[here] = {hash: stateUrl(u), state: s}; }, back: () => step(-1), forward: () => step(1), go: step};
  window.scrollY = 0; window.scrollX = 0;
  Object.defineProperty(window, "pageYOffset", {configurable: true, get: () => window.scrollY});
  window.scrollTo = (x, y) => { window.scrollY = Math.max(0, +(typeof x === "object" && x ? x.top : y) || 0); };
  window.scroll = window.scrollTo; window.scrollBy = (x, y) => window.scrollTo(0, window.scrollY + (typeof x === "object" ? x.top || 0 : y));
  let selected = null;
  window.getSelection = () => ({removeAllRanges() { selected = null; }, addRange(r) { selected = r; }, toString: () => selected ? selected.toString() : "", get rangeCount() { return selected ? 1 : 0; }, getRangeAt: () => selected});
  window.getComputedStyle = (e) => new Proxy({}, {get: (t, k) => k === "getPropertyValue" ? (n) => e.style.getPropertyValue(n) : k === "display" ? (e.hasAttribute("hidden") ? "none" : e.style.display || "block") : k === "visibility" ? "visible" : e.style[k] || ""});
  class Watcher { constructor(fn) { this._fn = fn; } observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } }
  window.ResizeObserver = Watcher; window.IntersectionObserver = Watcher;
  window.CSS = {escape: (s) => String(s).replace(/[^\w-]/g, (c) => "\\" + c), supports: () => true};
  window.DOMParser = class { parseFromString(t) { const d = new Document(); parse(t, d); return d; } };
  window._dom = {visible, seenText, focusable, Text};
  return document;
}
