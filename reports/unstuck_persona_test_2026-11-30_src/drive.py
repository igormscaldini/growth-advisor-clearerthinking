#!/usr/bin/env python3
"""Drive the live Unstuck page (GuidedTrack) step by step, keeping ONE browser page open
across calls, so a tester can act, look, and act again like a real visitor.

  python drive.py --agent NAME [--width 390|1200] start          # opens a fresh run (new profile)
  python drive.py --agent NAME do '[{"click": "Anxiety"}]'        # actions, then prints the page
  python drive.py --agent NAME look                                # prints the page, no action
  python drive.py --agent NAME stop                                # closes the browser

Actions (a JSON list, run in order; the page state is printed after the last one):
  {"click": "visible text"}            exact text of an answer, button or link (exact match)
  {"click_contains": "text"}           first visible element containing the text
  {"fill": "text"}                     types into the visible text box / text area (replaces)
  {"submit": true}                     presses the page's Submit/Start/Next button for a text box
  {"check": "label text"}              ticks a checkbox answer by its label
  {"slider": 0.8}                      sets the slider (0 = left, 1 = right) by clicking the track
  {"wait": 5}                          waits N seconds (timers run on their own)
  {"wait_for_text": "text", "timeout": 60}   waits until the text is on the page
  {"back": true}                       clicks GuidedTrack's back arrow (if shown)
  {"reload": true}                     reloads the page (as a visitor pressing refresh)
  {"set_time": true}                   on a time picker, just accepts the default (clicks Next)
  {"popup_click": "text"}              clicks a link that opens a new tab; reports where it ends up
  {"download_click": "text"}           clicks a link that downloads a file; prints the file content
  {"screenshot": "name"}               saves a full-page PNG (path is printed)
  {"js": "expression"}                 evaluates JavaScript in the page, prints the result
Every run uses ?fast=1&src=qa (short timers, tagged as a test run).
"""
import hashlib, json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = "https://programs.clearerthinking.org/unstuck/?fast=1&src=qa"
PY = sys.executable


def port_for(agent):
    return 9100 + int(hashlib.md5(agent.encode()).hexdigest(), 16) % 800


def call(agent, payload, timeout=240):
    req = urllib.request.Request(f"http://127.0.0.1:{port_for(agent)}/", data=json.dumps(payload).encode(),
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def server_up(agent):
    s = socket.socket(); s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port_for(agent))); return True
    except OSError:
        return False
    finally:
        s.close()


# ---------------------------------------------------------------- server side
def serve(agent, width):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from playwright.sync_api import sync_playwright
    out = HERE / "runs" / agent
    out.mkdir(parents=True, exist_ok=True)
    profile = out / "profile"
    pw = sync_playwright().start()
    ctx = pw.chromium.launch_persistent_context(str(profile), channel="chrome", headless=True,
                                                viewport={"width": width, "height": 900}, accept_downloads=True)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:300]))
    page.goto(URL, timeout=120000)
    page.wait_for_timeout(4000)
    shots = {"n": 0}

    def main():
        return page.locator(".program_container .main")

    def state():
        page.wait_for_timeout(900)
        st = {"url": page.url}
        try:
            st["page_text"] = page.inner_text(".program_container .main", timeout=5000).strip()
        except Exception as e:
            st["page_text"] = f"(could not read the program area: {str(e)[:80]})"
        st["answers"] = [t.strip() for t in page.locator(".program_container .main li.answer:visible").all_inner_texts()]
        st["buttons"] = [t.strip() for t in page.locator(".program_container .main button:visible").all_inner_texts() if t.strip()]
        st["button_labels_shown"] = page.evaluate("""[...document.querySelectorAll('.program_container .main button')].filter(b => b.offsetParent)
            .map(b => { const a = getComputedStyle(b, '::after').content; return (a && a !== 'none' && a !== 'normal') ? a.replace(/"/g, '') : b.innerText.trim(); })""")
        st["text_boxes"] = page.locator(".program_container .main textarea:visible, .program_container .main input[type=text]:visible").count()
        st["links"] = page.evaluate("[...document.querySelectorAll('.program_container .main a, footer a')].filter(a => a.offsetParent).map(a => ({text: a.innerText.trim(), href: a.href}))")
        st["back_arrow_shown"] = page.evaluate("(() => { const b = document.querySelector('#back-button'); return !!(b && b.offsetParent && b.innerHTML.trim()); })()")
        st["clickable_components"] = [t.strip() for t in page.locator(".program_container .main .component.clickable:visible").all_inner_texts()]
        st["page_errors_so_far"] = errors[-5:]
        return st

    def do(actions):
        log = []
        for a in actions:
            try:
                if "click" in a:
                    loc = page.get_by_text(a["click"], exact=True).locator("visible=true").first
                    loc.click(timeout=15000); log.append(f"clicked {a['click']!r}")
                elif "click_contains" in a:
                    page.get_by_text(a["click_contains"]).locator("visible=true").first.click(timeout=15000)
                    log.append(f"clicked element containing {a['click_contains']!r}")
                elif "fill" in a:
                    box = page.locator(".program_container .main textarea:visible, .program_container .main input[type=text]:visible").first
                    box.fill(a["fill"], timeout=10000); log.append("filled text box")
                elif "submit" in a:
                    page.locator(".program_container .main .answer_submit:visible, .program_container .main form button:visible").first.click(timeout=10000)
                    log.append("pressed the text box's button")
                elif "check" in a:
                    page.locator(".program_container .main li.answer", has_text=a["check"]).first.click(timeout=10000)
                    log.append(f"ticked {a['check']!r}")
                elif "slider" in a:
                    tr = page.locator(".program_container .main .slider-track").first.bounding_box()
                    page.mouse.click(tr["x"] + tr["width"] * float(a["slider"]), tr["y"] + tr["height"] / 2)
                    log.append(f"set slider to {a['slider']}")
                elif "wait" in a:
                    page.wait_for_timeout(int(float(a["wait"]) * 1000)); log.append(f"waited {a['wait']}s")
                elif "wait_for_text" in a:
                    page.get_by_text(a["wait_for_text"]).first.wait_for(timeout=int(a.get("timeout", 60)) * 1000)
                    log.append(f"saw {a['wait_for_text']!r}")
                elif "back" in a:
                    page.locator("#back-button").first.click(timeout=8000); log.append("clicked the back arrow")
                elif "reload" in a:
                    page.reload(timeout=120000); page.wait_for_timeout(3000); log.append("reloaded the page")
                elif "set_time" in a:
                    page.locator(".program_container .main button:visible").last.click(timeout=8000); log.append("accepted the time picker's default time")
                elif "popup_click" in a:
                    with page.context.expect_page(timeout=20000) as pi:
                        page.get_by_text(a["popup_click"], exact=True).first.click()
                    pop = pi.value; pop.wait_for_load_state(timeout=30000); pop.wait_for_timeout(2500)
                    log.append(f"new tab opened at: {pop.url[:600]}"); pop.close()
                elif "download_click" in a:
                    with page.expect_download(timeout=30000) as di:
                        page.get_by_text(a["download_click"], exact=True).first.click()
                    d = di.value; p = out / d.suggested_filename; d.save_as(p)
                    log.append(f"downloaded {d.suggested_filename}:\n" + p.read_text(errors="replace")[:1500])
                elif "screenshot" in a:
                    shots["n"] += 1; p = out / f"{shots['n']:02d}_{a['screenshot']}.png"
                    page.screenshot(path=str(p), full_page=True); log.append(f"screenshot {p}")
                elif "js" in a:
                    log.append(f"js -> {json.dumps(page.evaluate(a['js']))[:1500]}")
                else:
                    log.append(f"unknown action {a}")
            except Exception as e:
                log.append(f"FAILED {a}: {str(e).splitlines()[0][:300]}")
                break
        return {"log": log, "state": state()}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["content-length"])))
            if req.get("cmd") == "stop":
                self._send({"ok": True}); ctx.close(); pw.stop(); os._exit(0)
            res = do(req.get("actions", [])) if req.get("cmd") == "do" else {"log": [], "state": state()}
            self._send(res)
        def _send(self, obj):
            body = json.dumps(obj, indent=1).encode()
            self.send_response(200); self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)

    HTTPServer(("127.0.0.1", port_for(agent)), H).serve_forever()


# ---------------------------------------------------------------- client side
def main():
    args = sys.argv[1:]
    if args and args[0] == "--serve":
        serve(args[1], int(args[2])); return
    agent, width = None, 1200
    while args and args[0].startswith("--"):
        if args[0] == "--agent": agent = args[1]; args = args[2:]
        elif args[0] == "--width": width = int(args[1]); args = args[2:]
        else: sys.exit(f"unknown option {args[0]}")
    if not agent or not args: sys.exit(__doc__)
    cmd = args[0]
    if cmd == "start":
        if server_up(agent):
            call(agent, {"cmd": "stop"}, timeout=30); time.sleep(2)
        prof = HERE / "runs" / agent / "profile"
        if prof.exists():
            subprocess.run(["rm", "-rf", str(prof)])
        logf = open(HERE / f"server_{agent}.log", "w")
        subprocess.Popen([PY, __file__, "--serve", agent, str(width)], stdout=logf, stderr=logf, start_new_session=True)
        for _ in range(120):
            if server_up(agent): break
            time.sleep(1)
        else:
            sys.exit("server did not start; see server_%s.log" % agent)
        print(json.dumps(call(agent, {"cmd": "look"}), indent=1)); return
    if not server_up(agent): sys.exit("no browser for this agent: run `start` first")
    if cmd == "look": print(json.dumps(call(agent, {"cmd": "look"}), indent=1))
    elif cmd == "do": print(json.dumps(call(agent, {"cmd": "do", "actions": json.loads(args[1])}), indent=1))
    elif cmd == "stop": call(agent, {"cmd": "stop"}, timeout=30); print("stopped")
    else: sys.exit(__doc__)


if __name__ == "__main__":
    main()
