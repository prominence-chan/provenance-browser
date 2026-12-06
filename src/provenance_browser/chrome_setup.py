"""Getting the extension into the user's Chrome: Load unpacked (opens chrome://extensions + the folder), or once
published, the Chrome Web Store (external-extension registration + store page) and an optional macOS policy profile.
Then zero-paste pairing (`setup chrome`) or a token to paste (`pair`)."""
import json, os, secrets, shutil, subprocess, sys, time

from . import config as cfg
from .pairing import chrome_support_dirs, read_pair, store_installed, write_pair
from .client import alive, call, ensure, ext_connected, read_state


def cmd_pair(opts):
    p = read_pair()
    if opts.get("new") or not p.get("token"):
        p = {"token": secrets.token_urlsafe(24), "created": time.time()}
        write_pair(p)
        st = read_state()
        if alive(st):
            call(st, "ext_reset", timeout=10)  # an extension paired with the old token gets dropped
        what = "new pairing token"
    else:
        what = "pairing token (unchanged; `pair --new` makes a fresh one)"
    print(f"{what}: {p['token']}\n(saved in {cfg.PAIR}; only paste it into the extension popup)\n"
          f"`{cfg.setup_cmd()}` does the same without copy-paste.\n\n"
          "to connect the user's Chrome (once):\n"
          "  1. open chrome://extensions and turn on Developer mode (top right)\n"
          f"  2. Load unpacked -> pick {cfg.EXT_DIR}\n"
          "  3. click the extension's toolbar icon (pin it from the puzzle-piece menu), Advanced, paste the token, "
          "Save & connect\n"
          f"then `{cfg.PROG} status` says the extension is connected; commands go to the user's Chrome by default.")
    if cfg.EXT_PORT:
        ensure({"target": "own"})  # the daemon (no browser yet) listens, so the extension connects right away
        print(f"(daemon listening on 127.0.0.1:{cfg.EXT_PORT} for the extension)")
    return 0


def open_setup_ui():
    """Open chrome://extensions in the user's Chrome and show the extension folder (macOS; best effort elsewhere)."""
    done = []

    def run(cmd, what, data=None):
        try:
            if subprocess.run(cmd, input=data, capture_output=True, timeout=20).returncode == 0:
                done.append(what)
        except (OSError, subprocess.SubprocessError):
            pass
    if sys.platform == "darwin":
        run(["open", "-a", "Google Chrome", "chrome://extensions"], "chrome://extensions in Chrome")
        run(["open", "-R", cfg.EXT_DIR], "the folder in Finder")
        run(["pbcopy"], "its path to the clipboard", cfg.EXT_DIR.encode())
    else:
        for b in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            if shutil.which(b):
                run([b, "chrome://extensions"], "chrome://extensions in Chrome")
                break
        if shutil.which("xdg-open"):
            run(["xdg-open", cfg.EXT_DIR], "the folder")
    return done


# Chrome's "external extensions" (developer.chrome.com/docs/extensions/how-to/distribute/install-extensions): a small
# file naming a Web Store id makes Chrome offer that extension the next time it starts. Chrome always asks the user to
# enable it (one click on its own dialog); nothing here gets around that, and an extension the user removes stays
# removed (Chrome blocklists it). The fully silent route is ExtensionInstallForcelist policy: see setup --mobileconfig.
def write_external(ext_id):
    """Register the Web Store extension as an external extension for this user. Returns (what was done, note)."""
    body = json.dumps({"external_update_url": cfg.STORE_UPDATE_URL}, indent=2) + "\n"
    if sys.platform == "darwin":
        done = []
        for d in chrome_support_dirs():
            path = os.path.join(d, "External Extensions", f"{ext_id}.json")
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if not os.path.exists(path) or open(path).read() != body:
                    with open(path + ".tmp", "w") as f:
                        f.write(body)
                    os.replace(path + ".tmp", path)
                done.append(path)
            except OSError as e:
                return done, f"couldn't write {path} ({e.strerror or e})"
        return done, "" if done else "Google Chrome isn't installed"
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Google\Chrome\Extensions\{ext_id}") as k:
                winreg.SetValueEx(k, "update_url", 0, winreg.REG_SZ, cfg.STORE_UPDATE_URL)
            return [rf"HKCU\Software\Google\Chrome\Extensions\{ext_id}"], ""
        except OSError as e:
            return [], f"couldn't write the registry key ({e})"
    # Linux reads only system folders (/opt/google/chrome/extensions, /usr/share/google-chrome/extensions): that
    # needs root, so say how instead of running sudo
    return [], (f"on Linux this needs root: echo '{body.strip()}' | sudo tee /usr/share/google-chrome/extensions/"
                f"{ext_id}.json (then chmod 644); or just use the store page")


def chrome_running():
    if sys.platform != "darwin":
        return False
    try:
        return subprocess.run(["pgrep", "-x", "Google Chrome"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_url_in_chrome(url):
    try:
        if sys.platform == "darwin":
            return subprocess.run(["open", "-a", "Google Chrome", url], capture_output=True, timeout=20).returncode == 0
        if sys.platform == "win32":
            os.startfile(url)  # the default browser
            return True
        for b in ("google-chrome", "google-chrome-stable", "xdg-open"):
            if shutil.which(b):
                subprocess.Popen([b, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def mobileconfig(ext_id):
    """A macOS configuration profile that force-installs the Web Store extension with Chrome policy
    (ExtensionInstallForcelist). Only generated: the user installs it themselves in System Settings."""
    import plistlib
    import uuid
    ident = "org.provenance.browser-bridge"
    chrome = {"PayloadType": "com.google.Chrome", "PayloadVersion": 1, "PayloadIdentifier": ident + ".chrome",
              "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, ident + ".chrome." + ext_id)).upper(),
              "PayloadDisplayName": "Google Chrome: install the Provenance Browser Bridge extension", "PayloadEnabled": True,
              "ExtensionInstallForcelist": [f"{ext_id};{cfg.STORE_UPDATE_URL}"]}
    return plistlib.dumps({
        "PayloadType": "Configuration", "PayloadVersion": 1, "PayloadScope": "User", "PayloadIdentifier": ident,
        "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, ident + "." + ext_id)).upper(),
        "PayloadDisplayName": "Provenance Browser Bridge for Chrome", "PayloadOrganization": "Provenance Browser (self-made)",
        "PayloadDescription": ("Makes Google Chrome install the Provenance Browser Bridge extension from the Chrome Web Store "
                               f"({ext_id}) and keep it installed. It sets this one Chrome policy and nothing else. "
                               "Remove the profile in System Settings to undo; Chrome then removes the extension."),
        "PayloadRemovalDisallowed": False, "PayloadContent": [chrome]})


def cmd_mobileconfig(opts):
    if not cfg.STORE_ID:
        print("the extension isn't on the Chrome Web Store yet (STORE_ID is empty), and policy can only force-install "
              f"Web Store extensions on an unmanaged Mac; use `{cfg.setup_cmd()}`")
        return 1
    out = opts["mobileconfig"] if isinstance(opts.get("mobileconfig"), str) else os.path.join(
        cfg.HOME, "browser-bridge.mobileconfig")
    out = os.path.abspath(os.path.expanduser(out))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(mobileconfig(cfg.STORE_ID))
    print(f"wrote {out} (not installed)\n"
          "it makes Chrome install the extension silently and keep it (Chrome policy ExtensionInstallForcelist). "
          "Only the user can install it:\n"
          "  1. double-click the file (macOS says the profile was downloaded)\n"
          "  2. System Settings > General > Device Management (Profiles on older macOS): open it, Install, enter the "
          "Mac password\n"
          "  3. restart Chrome; chrome://policy lists ExtensionInstallForcelist and the extension appears\n"
          "Chrome then shows 'Managed by your organization' in its menu; removing the profile undoes all of it. Then "
          f"`{cfg.setup_cmd()}` pairs it (one Approve click).")
    return 0


def install_from_store(ext_id, opts):
    """Get the published extension into the user's Chrome with as few clicks as Chrome allows. Returns
    (opened: list of what happened, human: the one-line instruction for the human)."""
    did = []
    if store_installed(ext_id):
        return ["the extension is already installed"], "nothing to install; approve the connect tab when it opens"
    if not opts.get("no-external"):
        written, note = write_external(ext_id)
        if written:
            did.append("registered it with Chrome (" + ", ".join(written) + ")")
        if note:
            did.append(note)
    if opts.get("no-open"):
        return did, (f"open {cfg.STORE_LISTING.format(id=ext_id)} in Chrome and click Add to Chrome (or click Enable "
                     "when Chrome offers it on its next start)")
    running = chrome_running()
    if open_url_in_chrome(cfg.STORE_LISTING.format(id=ext_id)):
        did.append("opened its Web Store page in Chrome")
    if sys.platform == "darwin" and not running and did:
        return did, ("in Chrome, click Enable extension on its dialog (or Add to Chrome on the store page if no "
                     "dialog shows)")
    return did, ("in Chrome, click Add to Chrome, then Add extension (quitting and reopening Chrome instead offers a "
                 "single Enable button)")


def cmd_setup(opts):
    """First run: connect the user's own Chrome. A published extension comes from the Chrome Web Store (registered as
    an external extension + its store page opened, so Chrome asks once); otherwise Chrome only installs unpacked
    extensions by hand, so this opens the right page and folder. Either way pairing needs no copy-paste: the
    extension asks the human to approve a code that matches the one printed here."""
    if opts.get("mobileconfig"):
        return cmd_mobileconfig(opts)
    if not cfg.EXT_PORT:
        print(f"the extension bridge is off ({cfg.ENV_NAME}_EXT_PORT=0), nothing to set up")
        return 1
    p = read_pair()
    if opts.get("new") or not p.get("token"):
        write_pair({"token": secrets.token_urlsafe(24), "created": time.time()})
        st = read_state()
        if alive(st):
            call(st, "ext_reset", timeout=10)
    st = ensure({"target": "own"})  # the daemon listens for the extension (no browser is started)
    if ext_connected(st) and not opts.get("new"):
        print(f"already set up: the Chrome extension is connected, so {cfg.PROG} uses the user's Chrome by default "
              f"(`{cfg.PROG} status`)")
        return 0
    wait = float(opts.get("wait") or 600)
    res = call(st, "pair_open", [str(int(wait))], timeout=15)
    if not res.get("ok"):
        print(res.get("out"))
        return 1
    code = json.loads(res["out"])["code"]
    if cfg.STORE_ID and not opts.get("unpacked"):
        did, human = install_from_store(cfg.STORE_ID, opts)
        print(f"connect your own Chrome to {cfg.PROG} (once):" + "".join(f"\n({d})" for d in did))
        print(f"human: {human}; then click Approve on the tab that shows code {code}")
    else:
        opened = [] if opts.get("no-open") else open_setup_ui()
        print(f"connect your own Chrome to {cfg.PROG} (once):" + (f"\n(opened {', '.join(opened)})" if opened else ""))
        print("  1. chrome://extensions: turn on Developer mode (top right)\n"
              f"  2. Load unpacked -> choose {cfg.EXT_DIR}\n"
              "     (in the picker: Cmd+Shift+G, paste, Enter; or drag that folder from Finder onto the page)\n"
              f"  3. the extension opens a tab asking to connect: check the code is {code} and click Approve")
        print(f"human: load the unpacked extension (steps above), then click Approve on the tab that shows code {code}")
    if opts.get("no-wait"):
        print(f"(pairing stays open for {wait / 60:g} min; `{cfg.PROG} status` shows when it's connected)")
        return 0
    print(f"waiting up to {wait / 60:g} min for that…", flush=True)
    end = time.time() + wait
    try:
        while time.time() < end:
            if ext_connected(st):
                info = json.loads(call(st, "ext_status", timeout=5)["out"]).get("info") or {}
                print(f"connected: extension v{info.get('version', '?')} is paired. {cfg.PROG} now drives this Chrome "
                      "by default, in its own tab group (`--target own` for the private browser).")
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        print()
    call(st, "pair_close", timeout=10)
    print(f"not connected yet: run `{cfg.setup_cmd()}` again once the extension is in Chrome")
    return 1
