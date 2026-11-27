// Logins the user saved in Krify (side panel → 🔑 Saved logins).
//
// They live ONLY in this browser (chrome.storage.local, which is not synced and not sent anywhere) and the
// `login` operation (operations.js) hands them straight to the page. The Krify server is told only WHICH SITES
// have a login (sidepanel.js sends the list with each task, so the AI can be told "a saved login exists") –
// never a username or password – so they never reach an AI model, the task history or the LLM report.
//
// Note: chrome.storage.local is not encrypted on disk, like every extension's storage. Anyone who can read
// this browser profile's files can read these. Use it for the accounts you would let your browser remember.

const KEY = "logins"; // { "example.com": { username, password } }

/** "https://www.Example.com/login?x=1" or "example.com" → "example.com" ("" if it isn't an address). */
export function siteOf(input) {
  const text = String(input || "").trim();
  if (!text) return "";
  try {
    return new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `https://${text}`).hostname.replace(/^www\./, "").toLowerCase();
  } catch {
    return "";
  }
}

export async function allLogins() {
  const { [KEY]: logins } = await chrome.storage.local.get(KEY);
  return logins && typeof logins === "object" ? logins : {};
}

/** The sites that have a saved login (no usernames, no passwords): what the server is told. */
export async function savedSites() {
  return Object.keys(await allLogins()).sort();
}

/** Save (or replace) the login for a site. Throws a message for the panel when something is missing. */
export async function saveLogin(siteInput, username, password) {
  const site = siteOf(siteInput);
  if (!site || !site.includes(".")) throw new Error("Enter the site, e.g. members.example.com");
  if (!username) throw new Error("Enter the username or email.");
  if (!password) throw new Error("Enter the password.");
  const logins = await allLogins();
  logins[site] = { username, password };
  await chrome.storage.local.set({ [KEY]: logins });
  return site;
}

export async function removeLogin(site) {
  const logins = await allLogins();
  delete logins[site];
  await chrome.storage.local.set({ [KEY]: logins });
}

/** The saved login for a page's host: that exact site, else the nearest parent domain saved
 *  (a login saved for "example.com" is used on "members.example.com"). → { username, password } or null. */
export async function loginFor(host) {
  const logins = await allLogins();
  let name = siteOf(host);
  while (name.includes(".")) {
    if (logins[name]) return logins[name];
    name = name.slice(name.indexOf(".") + 1);
  }
  return null;
}

/** "santhosh@krify.com" → "s•••••••@krify.com": enough to tell two logins apart in the panel's list. */
export function maskUser(username) {
  const [name, domain] = String(username).split("@");
  const hidden = name.slice(0, 1) + "•".repeat(Math.max(2, Math.min(name.length - 1, 8)));
  return domain === undefined ? hidden : `${hidden}@${domain}`;
}
