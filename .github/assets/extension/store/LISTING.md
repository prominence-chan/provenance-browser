# Chrome Web Store: Provenance Browser Bridge

Item `akefafggmbcmmkipdjndjlldcalkfbfj`, at <https://chrome.google.com/webstore/devconsole>. Everything here matches the
privacy policy at <https://yufanwang07.github.io/provenance-browser/privacy/> (source: `site/privacy/index.html`, served
by GitHub Pages from the `gh-pages` branch) and what `background.js` actually does.

Build: `python3 .github/scripts/ext_store.py check && python3 .github/scripts/ext_store.py zip` gives
`dist/provenance-browser-bridge-<version>.zip` (manifest `key` removed). Media: `ext_store.py icons` and
`ext_store.py images` (this folder).

## Package

Package > Upload new package: `dist/provenance-browser-bridge-0.3.2.zip`.

## Store listing

- **Description**:

```
Provenance Browser Bridge connects Provenance Browser, a free, open-source browser tool for AI agents that runs on your own computer, to your own Chrome. Your agent can then work with the sites you're already signed in to, in its own tab group, without touching your other tabs.

HOW IT WORKS
• You install Provenance Browser (pip install provenance-browser). AI agents you run, such as Claude Code or Codex, use its CLI or MCP server to open pages, read them as compact text and act on them.
• This extension is the bridge: Provenance Browser connects to it on 127.0.0.1, and it operates the agent's tabs.
• Setup is once, with no copy-paste: run `provenance-browser setup chrome`, check that the code in your terminal matches the one in Chrome, and click Approve.

YOUR TABS STAY YOURS
• The agent works only in its own orange "Provenance" tab group. Drag a tab in to hand it over, drag it out to take it back.
• It never touches your other tabs, chrome:// pages, extension pages, local files or the Chrome Web Store.
• While it acts you see an ON badge, a glow around the page and Chrome's "started debugging this browser" bar.
• Stop agent in the popup, or Cancel on that bar, stops it until you resume.

PRIVATE BY DESIGN
• No data collection: no servers, accounts, analytics or tracking. The extension sends nothing to the developer or anyone else.
• It only talks to Provenance Browser on your own computer (127.0.0.1). Pairing uses a token that stays on your machine; every connection proves both sides know it.
• Debugger access is limited to an allow-list (input, screenshots, layout, accessibility). No cookie or storage reads.

REQUIREMENTS
Provenance Browser (Python 3.9+) on the same computer: https://github.com/yufanwang07/provenance-browser. Without it, the extension does nothing.

Open source (MIT). Privacy policy: https://yufanwang07.github.io/provenance-browser/privacy/
```

- **Category**: Developer Tools. **Language**: English.
- **Store icon**: `icon-128.png` (96x96 art, 16 px transparent padding).
- **Screenshots** (1280x800): `screenshot-1-tab-group.png`, `screenshot-2-pair.png`, `screenshot-3-control.png`,
  `screenshot-4-local-only.png`.
- **Small promo tile** (440x280): `promo-small-440x280.png`. **Marquee** (1400x560): `marquee-1400x560.png`.
- **Homepage URL**: <https://github.com/yufanwang07/provenance-browser>.
  **Support URL**: <https://github.com/yufanwang07/provenance-browser/issues>.

## Privacy practices

**Single purpose**

> Lets Provenance Browser, a browser tool for AI agents that the user installs and runs on their own computer, open
> and operate web pages in a dedicated "Provenance" tab group of the user's Chrome. The extension connects only to
> Provenance Browser on the same computer (127.0.0.1), after the user approves a pairing code, and has no other
> features.

**Permission justifications**

- `tabs`: Opens, switches, reloads and closes the agent's tabs, and reads the URL and title of tabs in the agent's
  tab group so the agent knows which page it is on. Every URL is checked before an action so the agent never works on
  chrome:// pages, extension pages, local files or the Chrome Web Store. When a new tab opens, it checks whether an
  agent tab opened it, so that popup joins the agent's group.
- `tabGroups`: Keeps the agent's tabs in one labelled orange tab group, "Provenance". The extension acts only on tabs
  inside that group, so the user's other tabs are untouched; the user hands a tab over or takes it back by dragging
  it in or out.
- `scripting`: Injects the extension's own packaged script (page.js) into the agent's tabs to read the page as text
  (visible elements with their roles, names and values, with password values masked) and to show the "agent is
  driving" glow. No code is fetched from anywhere.
- `debugger`: Sends trusted mouse and keyboard input, takes screenshots of the agent's tab, reads its accessibility
  tree and layout, sets files on file inputs, and evaluates script the user's local agent asks for, through an
  allow-list of debugger methods. Many pages ignore synthetic events, so real input is needed. Chrome shows its
  debugging bar while attached, and cancelling it stops the agent. No cookie, storage or request-body methods are
  allowed; console messages and request summaries (method, URL, status) are kept in memory for the local agent's
  debugging.
- `storage`: Stores the pairing token, the local port, the paused/running switch, the tab group name and the setup
  command text in chrome.storage.local on this device.
- `alarms`: Wakes the service worker every 30 seconds to reconnect to Provenance Browser on 127.0.0.1 when it
  restarts.
- `downloads`: Downloads a file the user's agent asks for, and reports the file name, path and size of downloads that
  finish while the agent is working, so the agent can use files its clicks downloaded.
- `webNavigation`: Lists the frames in the agent's tab with their URLs, so content inside iframes can be read and
  labelled with where it comes from.
- Host permission `<all_urls>`: The user decides which websites their agent works on, so the extension needs access
  to whatever page is open in the agent's tab group. It acts only on tabs in that group, only while connected to the
  user's own Provenance Browser, and refuses chrome://, extension, file and Web Store pages.

**Remote code**: "No, I am not using remote code." All JavaScript is in the package. Script the user's own agent
asks to evaluate in its tab comes from the user's computer over 127.0.0.1, through the chrome.debugger API (an MV3
exemption), not from a server.

**Data usage**: tick **none** of the data types (the extension collects and transmits nothing to the developer or
any third party; page content goes only to Provenance Browser on the same computer, at the user's request). Tick all
three certifications (no selling or transfer outside approved uses; no use unrelated to the single purpose; no
creditworthiness or lending).

**Privacy policy URL**: <https://yufanwang07.github.io/provenance-browser/privacy/>
