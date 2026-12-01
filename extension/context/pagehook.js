// Runs in the web page's own JavaScript world (world: "MAIN"), next to content.js.
// content.js runs in Chrome's isolated world and can't see a React component's props. A custom
// dropdown (e.g. a filter like "All Statuses") often holds its options only as a prop and renders
// them only while open, so the page view would show just its current choice.
// content.js fires "krify:options" on a dropdown element; this replies with "krify:options-result"
// (detail: a JSON string {names, total}) if a React select-like component owns that element.
// Nothing is clicked or changed. Injected on demand; safe to inject more than once.

if (!window.__krifyHook) {
  window.__krifyHook = true;

  const MAX_COMPONENTS = 3; // how far up from the element to look (never the whole page)

  const nameOf = (o) => {
    if (typeof o === "string" || typeof o === "number") return String(o);
    if (!o || typeof o !== "object") return null;
    for (const key of ["label", "name", "title", "text"]) {
      if (typeof o[key] === "string" || typeof o[key] === "number") return String(o[key]);
    }
    return null; // e.g. a JSX label
  };

  // [{label, options: [...]}] groups (react-select) → their options.
  const flatten = (list) => list.flatMap((o) => (o && Array.isArray(o.options) ? o.options : [o]));

  function optionsOf(el) {
    const key = Object.keys(el).find((k) => k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$"));
    let fiber = key ? el[key] : null;
    // The node keeps the fiber from its first render; React swaps between two copies on updates.
    // The current copy is the one holding the element's current props (__reactProps$) – its
    // parents then carry the current props too (e.g. options that loaded after the first render).
    const propsKey = Object.keys(el).find((k) => k.startsWith("__reactProps$"));
    if (fiber?.alternate && propsKey && fiber.alternate.memoizedProps === el[propsKey]) fiber = fiber.alternate;
    let components = 0;
    while (fiber && components <= MAX_COMPONENTS) {
      const props = fiber.memoizedProps;
      const list = props && (Array.isArray(props.options) ? props.options : Array.isArray(props.items) ? props.items : null);
      const selectLike = props && (typeof props.onChange === "function" || typeof props.onSelect === "function" ||
        typeof props.onValueChange === "function" || "value" in props);
      if (list && list.length && selectLike) {
        const all = flatten(list);
        const names = all.map(nameOf).filter((n) => n && n.trim());
        if (names.length && names.length >= all.length / 2) return { names: names.slice(0, 200), total: names.length };
      }
      if (typeof fiber.type !== "string") components++; // a component, not a DOM element
      fiber = fiber.return;
    }
    return null;
  }

  // ---- YouTube's player: its functions (quality, caption language, volume) are properties of the #movie_player
  // element that only the page's own world can call. content.js sends "krify:player" (detail: JSON string
  // {action, value}) and gets "krify:player-result" back at once (detail: JSON string {text} or {error}).
  const QUALITY = { tiny: "144p", small: "240p", medium: "360p", large: "480p", hd720: "720p", hd1080: "1080p",
    hd1440: "1440p", hd2160: "2160p (4K)", hd2880: "2880p (5K)", highres: "4320p (8K)", auto: "Auto" };
  const QUALITY_ID = { 144: "tiny", 240: "small", 360: "medium", 480: "large", 720: "hd720", 1080: "hd1080",
    1440: "hd1440", 2160: "hd2160", 2880: "hd2880", 4320: "highres" };
  const label = (id) => QUALITY[id] || id;

  function qualityId(value) {
    let v = String(value || "").toLowerCase().replace(/[\s_-]/g, "");
    if (v === "auto") return "auto";
    if (v === "4k") v = "2160";
    if (v === "8k") v = "4320";
    if (v === "hd") v = "720";
    return QUALITY_ID[parseInt(v.replace(/p.*$/, ""), 10)] || null;
  }

  function playerCall({ action, value }) {
    const p = document.getElementById("movie_player");
    if (!p || typeof p.getAvailableQualityLevels !== "function") return { error: "This page has no YouTube player." };
    switch (action) {
      case "quality?": {
        const levels = (p.getAvailableQualityLevels() || []).filter((l) => l !== "auto");
        return { now: label(p.getPlaybackQuality()), available: levels.map(label) };
      }
      case "quality": {
        const id = qualityId(value);
        const levels = p.getAvailableQualityLevels() || [];
        const names = levels.filter((l) => l !== "auto").map(label).join(", ");
        if (!id) return { error: `"${value}" isn't a quality – use e.g. 720p, 1080p, 4k, auto or list. This video has: ${names}.` };
        if (id !== "auto" && !levels.includes(id)) return { error: `${label(id)} isn't available for this video. It has: ${names}.` };
        p.setPlaybackQualityRange(id, id);
        if (typeof p.setPlaybackQuality === "function") p.setPlaybackQuality(id);
        return { text: label(id) };
      }
      case "tracks": {
        const list = p.getOption("captions", "tracklist") || [];
        return { tracks: list.map((t) => `${t.languageName?.simpleText || t.displayName || t.languageName || t.languageCode} (${t.languageCode})`) };
      }
      case "track": {
        const want = String(value || "").toLowerCase().trim();
        p.loadModule("captions");
        const list = p.getOption("captions", "tracklist") || [];
        const name = (t) => String(t.languageName?.simpleText || t.displayName || t.languageName || "").toLowerCase();
        const track = list.find((t) => t.languageCode?.toLowerCase() === want) ||
          list.find((t) => name(t) === want) || list.find((t) => name(t).startsWith(want));
        if (!track) {
          const names = list.map((t) => `${t.languageName?.simpleText || t.displayName || t.languageCode} (${t.languageCode})`);
          return { error: names.length ? `No "${value}" captions. This video has: ${names.join(", ")}.`
                                       : "The caption languages aren't loaded yet – try again in a second." };
        }
        p.setOption("captions", "track", track);
        return { text: track.languageName?.simpleText || track.displayName || track.languageCode };
      }
      case "volume": {
        const now = typeof p.getVolume === "function" ? p.getVolume() : 100;
        const text = String(value).trim();
        const n = /^[+-]/.test(text) ? now + parseFloat(text) : parseFloat(text);
        if (!Number.isFinite(n)) return { error: `"${value}" isn't a volume – use 0–100, +10 or -10.` };
        const level = Math.max(0, Math.min(100, Math.round(n)));
        p.setVolume(level);
        if (level > 0 && p.isMuted?.()) p.unMute();
        return { text: String(level) };
      }
      default:
        return { error: `unknown player action "${action}"` };
    }
  }

  document.addEventListener("krify:player", (event) => {
    let result;
    try {
      result = playerCall(JSON.parse(event.detail || "{}"));
    } catch (error) {
      result = { error: String(error?.message || error) };
    }
    document.dispatchEvent(new CustomEvent("krify:player-result", { detail: JSON.stringify(result) }));
  }, true);

  document.addEventListener("krify:options", (event) => {
    const el = event.composedPath?.()[0] || event.target;
    let found = null;
    try {
      found = optionsOf(el);
    } catch {
      return;
    }
    if (found) el.dispatchEvent(new CustomEvent("krify:options-result", { detail: JSON.stringify(found) }));
  }, true);
}
