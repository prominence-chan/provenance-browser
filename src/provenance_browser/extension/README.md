# Provenance Browser Bridge (Chrome extension)

The companion extension for Provenance Browser: it lets the local Provenance Browser daemon
drive **your own Chrome** (your logins) while the agent works only in its own orange tab group (`Provenance` by
default; the daemon names it on connect, so an existing group keeps its title across updates).

## Setup (once)

```
provenance-browser setup chrome
```

**Unpublished (or `--unpacked`)**: setup opens `chrome://extensions` in Chrome, shows this folder in Finder (and
copies its path), and then waits:

1. On chrome://extensions, turn on **Developer mode** (top right).
2. Click **Load unpacked** and pick this folder (`provenance-browser setup chrome` prints its path; in the picker,
   Cmd+Shift+G, paste, Enter).
3. The extension opens a tab asking to connect. If the code matches the one in the terminal, click **Approve**.

**From the Chrome Web Store** (once published and `PROVENANCE_BROWSER_STORE_ID` is set): setup registers the
extension with Chrome as an external extension (macOS: `~/Library/Application Support/Google/Chrome/External
Extensions/<id>.json`; Windows: the per-user registry key) and opens its store page; then the same Approve click.
`--mobileconfig [path]` writes (never installs) a macOS profile with Chrome's ExtensionInstallForcelist policy.

Nothing is copied or pasted. Flags: `--new` (fresh token, re-pairs), `--wait S`, `--no-wait`, `--no-open`. Manual
fallback: `provenance-browser pair` prints the token; paste it under the popup's Advanced section.

The manifest `"key"` fixes the extension ID (`ebbjnbjjpokmglkojecfbcimhonelopi`), so reloading, moving the folder or
updating never breaks pairing. Keep it when you fork; drop it only in the Web Store upload zip.

### How pairing stays safe

- The daemon listens only on `127.0.0.1` (port 18765, `PROVENANCE_BROWSER_EXT_PORT`). The websocket accepts only this
  extension's origin. Its ID is fixed by the manifest `key`, so web pages can't connect.
- Every later connection uses a mutual HMAC challenge over the shared token, so the token itself never crosses the
  socket. A process squatting on the port can't drive the browser, and the extension won't talk to a daemon that
  doesn't know the token.
- The token goes over the socket only during first pairing, and only under all three of these conditions:
  the setup command is waiting (a 10-minute window), the human clicks Approve on the extension's own page showing
  the same 4-digit code as the terminal, and no other extension has paired yet in this window. One approval closes
  the window.
- A process running as another local user could connect during that window and pair first. You'd notice: `setup`
  wouldn't report your extension as connected. `setup --new` then rotates the token. Same-user processes can already
  read the 0600 token file, so they're outside this threat model.
- Inside Chrome, the agent only touches tabs in its group. `chrome://` pages, extension pages, files and the Web Store
  are refused. The debugger methods it may call are allow-listed (no cookie or storage reads). A badge, an in-page
  glow and Chrome's debugging bar show while it acts. Cancel on that bar, or Stop in the popup, pauses it.

## Privacy and the Web Store

Privacy policy: <https://yufanwang07.github.io/provenance-browser/privacy/> (source `site/privacy/index.html`, served
from the `gh-pages` branch). The extension collects nothing and talks only to the daemon on `127.0.0.1`. Store
packaging, icons and listing media: `python3 .github/scripts/ext_store.py` (`check`, `zip`, `icons`, `images`); the
listing text and permission justifications are in `.github/assets/extension/store/LISTING.md`.

## Text first, pictures only when needed

Snapshots and diffs are plain text. Controls without a name (icon buttons) are listed with the text of their row,
e.g. `button (no name, in: Granite Pan)`. They get a name from `data-icon`, `<use href="#trash">`, `fa-trash`-style
classes or a child's title when one exists. Open shadow roots, iframes (including cross-origin ones), script-only
clickables (`cursor: pointer`) and `draggable` elements are included.

When the text isn't enough, a command adds one line, `vision (why): <file>.jpg`: a downscaled JPEG crop (long side
<= 640 px) of the relevant region, with the refs drawn on it. That happens when:

- an action fails (unresolvable ref or selector, covered element, timeout),
- `find` has no good match,
- a click, check, select, drag or Enter changes nothing in view, or
- canvas, svg charts, images without alt text (on a mostly-picture view) or unnamed buttons come into view (once per
  page).

The agent reads the file and continues by ref, or with `click @x,y` in that image's pixels. `--vision off` or
`PROVENANCE_BROWSER_VISION=off` disables it.

## Installing without Developer mode: the options

Chrome doesn't let a program silently install an unpacked extension. These are the alternatives, checked in
December 2026:

| option | works on a personal, unmanaged Mac? | notes |
|---|---|---|
| Load unpacked (what `setup` does) | yes | Three clicks once. Since Chrome 133-134, unpacked extensions are disabled whenever Developer mode is off, so leave it on. |
| `--load-extension` flag | no | Removed from branded Google Chrome in Chrome 137 (April 2025). It still works in Chromium / Chrome for Testing, which is how the tests load it. |
| `ExtensionInstallForcelist` / `ExtensionSettings` with a self-hosted `update_url` + signed `.crx` | effectively no | Chrome's policy docs: *"On macOS instances, apps and extensions from outside the Chrome Web Store can only be force installed if the instance is managed via MDM, joined to a domain via MCX or enrolled in Chrome Enterprise Core."* Values from `defaults write com.google.Chrome` are treated as recommended, not mandatory. A hand-installed `.mobileconfig` makes the values mandatory, but Chrome's "managed device" check looks at MDM enrollment, so off-store force-install still doesn't happen (this comes from the Chromium source, not documented behavior). Since Big Sur, `profiles install` can't install profiles silently anyway: the user must approve them in System Settings. |
| MDM enrollment (self-hosted or a commercial MDM) + the policy above | yes | Needs an APNs certificate and an MDM server, which is a lot of work for one Mac. The machine also becomes "managed". |
| Chrome Enterprise Core (cloud-managed browser) + the policy above | yes, per Google's docs | Enrollment token file in `/Library/Google/Chrome/` (sudo, device level). It needs a Google admin account (Workspace / Cloud Identity). I couldn't confirm that the free sign-up allows browser enrollment. It puts the browser under an admin console. |
| Chrome Web Store, **Unlisted** | yes | One-time $5 developer registration. Anyone with the link can install with one click, and updates are automatic. Review takes "a few days, up to a few weeks"; broad host permissions and powerful permissions get closer review. Putting the store's public key in the manifest `"key"` keeps the extension ID identical to the unpacked build, so pairing keeps working. |

**Plan:** publish on the Chrome Web Store (Unlisted at first). Everything for it is ready in
the Chrome Web Store docs. Until the store id is
set, `setup` keeps using Load unpacked. Once it's set, setup installs from the store, as described above. Off-store
policy installs still need MDM. Force-installing the *store* item with a user-approved configuration profile is the
optional silent route (`setup --mobileconfig`).

Sources: [ExtensionInstallForcelist policy definition](https://chromium.googlesource.com/chromium/src/+/main/components/policy/resources/templates/policy_definitions/Extensions/ExtensionInstallForcelist.yaml),
[Mac policy loader](https://chromium.googlesource.com/chromium/src/+/main/components/policy/core/common/policy_loader_mac.mm),
[enterprise_util_mac](https://chromium.googlesource.com/chromium/src/+/main/base/enterprise_util_mac.mm),
[Chrome Enterprise Core enrollment](https://support.google.com/chrome/a/answer/9301891),
[profiles on Big Sur](https://developer.apple.com/forums/thread/658667),
[--load-extension removal](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/1-g8EFx2BBY),
[unpacked extensions and Developer mode](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/cTdMVtxxooY),
[CWS registration](https://developer.chrome.com/docs/webstore/register),
[CWS visibility](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution),
[CWS review](https://developer.chrome.com/docs/webstore/review-process),
[manifest key](https://developer.chrome.com/docs/extensions/reference/manifest/key).
