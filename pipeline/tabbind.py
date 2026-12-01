# Exec'd first inside browser-harness when AP_TAB is set. Each AP_TAB name runs in its own harness daemon (BU_NAME=ap-<name>,
# set by ap.py) whose dedicated tab is created by the daemon, never the user's. We record name -> targetId and re-attach to
# exactly that target on every command, never activating/bringing it to front, and hide every other tab from list_tabs().
import json as _json
import os as _os
import sys as _sys

_PIPE = _os.environ["AP_PIPE"]
if _PIPE not in _sys.path:
    _sys.path.insert(0, _PIPE)
import locks as _locks

AP_TAB = _os.environ.get("AP_TAB", "")
_STATE = _PIPE + r"\tabs.json"
_raw_list_tabs, _raw_switch_tab = list_tabs, switch_tab
_own = {"tid": None}


def _targets():
    return cdp("Target.getTargets")["targetInfos"]


def ap_bind():
    pages = {t["targetId"] for t in _targets() if t["type"] == "page"}
    chosen = {}

    def upd(st):
        tid = st.get(AP_TAB)
        if tid not in pages:
            taken = {v for k, v in st.items() if k != AP_TAB}
            cur = current_tab()["targetId"]  # the named daemon's own dedicated tab
            tid = cur if cur in pages and cur not in taken else cdp("Target.createTarget", url="about:blank", background=True)["targetId"]
            st[AP_TAB] = tid
        chosen["tid"] = tid
    _locks.update_json(_STATE, upd)
    _own["tid"] = chosen["tid"]
    if current_tab()["targetId"] != chosen["tid"]:
        _raw_switch_tab(chosen["tid"], activate=False)


def _family():
    """Own tab + popups it opened (Google SSO windows)."""
    ids = {_own["tid"]}
    grown = True
    while grown:
        grown = False
        for t in _targets():
            if t["type"] == "page" and t.get("openerId") in ids and t["targetId"] not in ids:
                ids.add(t["targetId"])
                grown = True
    return ids


def list_tabs(include_chrome=True):
    ids = _family()
    return [t for t in _raw_list_tabs(include_chrome) if t["targetId"] in ids]


def switch_tab(target, activate=False):
    tid = target.get("targetId") if isinstance(target, dict) else target
    if tid not in _family():
        raise RuntimeError("AP_TAB: refusing to attach to a tab this agent does not own")
    return _raw_switch_tab(tid, activate=False)


def activate_tab(target):  # never bring to front
    return target


def new_tab(url="about:blank"):
    raise RuntimeError("AP_TAB: new_tab disabled; the agent works in its own tab")


if AP_TAB:
    ap_bind()
