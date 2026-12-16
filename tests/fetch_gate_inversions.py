# SPDX-License-Identifier: MIT
# ruff: noqa: E501 - each inversion holds source text exactly as it stands, on one line
"""The inversion check for the fetch gate (issue #555): every condition the gate and the
refused-fetch count rest on is inverted or removed, one at a time, and the tests must then fail.

    python3 tests/fetch_gate_inversions.py            (about seven minutes)
    python3 tests/fetch_gate_inversions.py "the log"  (only the inversions so named)

It never touches the working tree: the repository's files are copied into a temporary folder
(without `.git`), each inversion is written into that copy, and the tests run there. Not a test
module (pytest does not collect it). It prints one line per inversion and exits 1 if any is not
caught ("SURVIVED") or no longer applies to the source ("NOT APPLIED")."""

import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
GATE = "plugins/clinical-cme/hooks/fetch_gate.py"
PREPARED = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/prepared.py"

ONLY = sys.argv[1] if len(sys.argv) > 1 else ""  # run only the inversions whose name holds this
TIMEOUT = 240  # seconds for one run of a test file; the gate's tests take about five

# (what is inverted, the text as it stands, the text it becomes)
GATE_INVERSIONS = [
    # ---- who the gate speaks for
    (
        "fetch decided for anyone but a helper",
        '    if tool != "WebFetch" or not is_helper(agent):\n        return None\n',
        '    if tool != "WebFetch" or is_helper(agent):\n        return None\n',
    ),
    (
        "fetch decided for every agent",
        '    if tool != "WebFetch" or not is_helper(agent):\n        return None\n',
        '    if tool != "WebFetch":\n        return None\n',
    ),
    (
        "the bare helper name accepted",
        '    return isinstance(agent_type, str) and agent_type in {PLUGIN + ":" + n for n in HELPERS}',
        '    return isinstance(agent_type, str) and agent_type.split(":")[-1] in HELPERS and agent_type.count(":") < 2 and agent_type.split(":")[0] in (PLUGIN, agent_type)',
    ),
    (
        "any plugin's helper of that name accepted",
        '    return isinstance(agent_type, str) and agent_type in {PLUGIN + ":" + n for n in HELPERS}',
        '    return isinstance(agent_type, str) and agent_type.split(":")[-1] in HELPERS and ":" in agent_type',
    ),
    (
        "the bare name answered in the program",
        '        if folder:\n            _log(folder, "none", "bare-name", None, agent)\n        return\n',
        '        agent = payload["agent_type"] = PLUGIN + ":" + agent\n',
    ),
    (
        "the bare name not logged",
        '            _log(folder, "none", "bare-name", None, agent)\n',
        "            pass\n",
    ),
    (
        "event check dropped",
        '    if not isinstance(payload, dict) or payload.get("hook_event_name") != "PreToolUse":\n        return None\n    tool, agent',
        "    if not isinstance(payload, dict):\n        return None\n    tool, agent",
    ),
    (
        "another tool decided as a fetch",
        '    if tool != "WebFetch" or not is_helper(agent):\n        return None\n',
        "    if not is_helper(agent):\n        return None\n",
    ),
    # ---- which host is listed
    (
        "a name covers everything under it",
        '    return any(".".join(parts[i:]) in trees for i in range(len(parts) - 1))',
        '    return any(".".join(parts[i:]) in trees | names for i in range(len(parts) - 1))',
    ),
    (
        "suffix match without a dot",
        '    return any(".".join(parts[i:]) in trees for i in range(len(parts) - 1))',
        "    return any(host.endswith(t) for t in trees)",
    ),
    (
        "a tree does not cover what is under it",
        '    return any(".".join(parts[i:]) in trees for i in range(len(parts) - 1))',
        "    return host in trees",
    ),
    (
        "www. not covered",
        '    if host in names or (parts[0] == "www" and len(parts) > 2 and host[4:] in names):',
        "    if host in names:",
    ),
    (
        "any first label covered",
        '    if host in names or (parts[0] == "www" and len(parts) > 2 and host[4:] in names):',
        '    if host in names or (len(parts) > 2 and ".".join(parts[1:]) in names):',
    ),
    (
        "a one-label entry matches",
        '    if len(parts) < 2:\n        return False\n    if host in names or (parts[0] == "www" and len(parts) > 2 and host[4:] in names):\n        return True\n    return any(".".join(parts[i:]) in trees for i in range(len(parts) - 1))',
        '    if host in names or (parts[0] == "www" and host[4:] in names):\n        return True\n    return any(".".join(parts[i:]) in trees for i in range(len(parts)))',
    ),
    (
        "listed inverted",
        '    if listed(host, hosts):\n        return True, "listed", host',
        '    if not listed(host, hosts):\n        return True, "listed", host',
    ),
    (
        "own hosts not told apart in the log",
        '        return True, "listed-own", host',
        '        return True, "listed", host',
    ),
    # ---- the address
    (
        "userinfo allowed",
        '    if "@" in authority:\n        return None, "userinfo"\n',
        '    authority = authority.rsplit("@", 1)[-1]\n',
    ),
    ("any port allowed", 'if colon and port != "443":', "if colon and not port.isdigit():"),
    (
        "http allowed",
        '    if url[:8].lower() != "https://":\n        return None, "scheme"\n    authority = re.split(r"[/?#]", url[8:], maxsplit=1)[0]',
        '    if "://" not in url:\n        return None, "scheme"\n    authority = re.split(r"[/?#]", url.split("://", 1)[1], maxsplit=1)[0]',
    ),
    ("scheme case-sensitive", 'url[:8].lower() != "https://"', 'url[:8] != "https://"'),
    ("backslash allowed", ' or "\\\\" in url', ""),
    ("non-ASCII and spaces allowed", "if not _PRINTABLE.match(url) or", "if"),
    # (the whole address's cap, MAX_URL, has no inversion: the host's cap and the after-host cap
    # together imply it, so it is only an early bound)
    (
        "after-host cap dropped",
        '    if len(url) - 8 - len(authority) > MAX_AFTER_HOST:\n        return None, "length"\n',
        "",
    ),
    (
        "after-host cap off by one",
        "len(url) - 8 - len(authority) > MAX_AFTER_HOST",
        "len(url) - 8 - len(authority) > MAX_AFTER_HOST + 1",
    ),
    (
        "a last label of digits allowed",
        '_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\\Z")',
        '_LAST_LABEL = re.compile(r"[a-z0-9-]{1,63}\\Z")',
    ),
    (
        "a one-letter last label allowed",
        '_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\\Z")',
        '_LAST_LABEL = re.compile(r"(?:[a-z]{1,63}|xn--[a-z0-9-]{1,59})\\Z")',
    ),
    (
        "a punycode last label refused",
        '_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\\Z")',
        '_LAST_LABEL = re.compile(r"(?:[a-z]{2,63})\\Z")',
    ),
    (
        "bracketed host check dropped",
        '    if authority.startswith("["):\n        return None, "host"\n',
        "",
    ),
    ("a single label allowed", "    if len(labels) < 2:\n        return None\n", ""),
    ("no lower-casing", "    host = text.lower()", "    host = text"),
    ("trailing dot kept", '    if host.endswith("."):\n        host = host[:-1]\n', ""),
    (
        "every trailing dot dropped",
        '    if host.endswith("."):\n        host = host[:-1]\n',
        '    host = host.rstrip(".")\n',
    ),
    (
        "label rule loosened",
        '_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\Z")',
        '_LABEL = re.compile(r"[^.]+\\Z")',
    ),
    (
        "host length cap dropped",
        '    if not isinstance(text, str) or not text or len(text) > 254:\n        return None\n    host = text.lower()\n    if host.endswith("."):\n        host = host[:-1]\n    if not host or len(host) > 253:',
        '    if not isinstance(text, str) or not text:\n        return None\n    host = text.lower()\n    if host.endswith("."):\n        host = host[:-1]\n    if not host:',
    ),
    # ---- the decision
    ("deny becomes no decision", '    return "deny", REFUSAL % why', "    return None"),
    (
        "deny becomes ask",
        '"permissionDecision": kind,',
        '"permissionDecision": "ask" if kind == "deny" else kind,',
    ),
    (
        "refusal echoes the address",
        '    return "deny", REFUSAL % why',
        '    return "deny", REFUSAL % (why + " " + str(url))',
    ),
    (
        "allow reason echoes the address",
        '        return "allow", "clinical-cme fetch gate: %s is on the list of source hosts" % host',
        '        return "allow", "clinical-cme fetch gate: %s is on the list of source hosts" % url',
    ),
    # ---- faults
    (
        "fault becomes exit 2",
        '    except BaseException:  # any fault must end as "no decision", never as a block\n        return 0',
        "    except BaseException:\n        sys.exit(2)",
    ),
    (
        "fault becomes allow",
        '    except BaseException:  # any fault must end as "no decision", never as a block\n        return 0',
        "    except BaseException:\n        stdout.write(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow', 'permissionDecisionReason': 'x'}}))\n        return 0",
    ),
    (
        "a missing list becomes an empty list",
        "        hosts, _unread = read_hosts(os.path.join(here, HOSTS_NAME))",
        "        try:\n            hosts, _unread = read_hosts(os.path.join(here, HOSTS_NAME))\n        except Exception:\n            pass",
    ),
    (
        "input over the cap answered",
        "    if len(data) > MAX_INPUT:\n        return\n",
        "    if len(data) > MAX_INPUT:\n        stdout.write('x')\n        return\n",
    ),
    (
        "the environment names the shipped list",
        "    here = os.path.dirname(os.path.abspath(__file__))",
        "    here = os.path.join(env['CLAUDE_PLUGIN_ROOT'], 'hooks') if env.get('CLAUDE_PLUGIN_ROOT') else os.path.dirname(os.path.abspath(__file__))",
    ),
    # ---- the list files
    (
        "list size cap dropped",
        '    if len(data) > MAX_LIST:\n        raise ValueError("host list too large")\n',
        "",
    ),
    (
        "a pipe read as a list",
        '    if not stat.S_ISREG(os.stat(path).st_mode):  # never a pipe or a device: reading could hang\n        raise ValueError("host list is not a regular file")\n',
        "",
    ),
    (
        "wildcard line accepted",
        '        host = normalise_host(name)\n        if host is None or name.endswith(".")',
        '        host = normalise_host(name.lstrip("*.") if isinstance(name, str) else name)\n        if host is None or name.endswith(".")',
    ),
    (
        "an entry with a trailing dot accepted",
        '        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):',
        "        if host is None or (tree and own) or refused_entry(host):",
    ),
    (
        "a learner's file may hold a tree",
        '        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):',
        '        if host is None or name.endswith(".") or refused_entry(host):',
    ),
    (
        "the shipped list may hold no tree",
        '        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):',
        '        if host is None or name.endswith(".") or tree or refused_entry(host):',
    ),
    (
        "registry names and open hosts accepted",
        '        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):',
        '        if host is None or name.endswith(".") or (tree and own):',
    ),
    (
        "refused only in a learner's file",
        '        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):',
        '        if host is None or name.endswith(".") or (tree and own) or (own and refused_entry(host)):',
    ),
    (
        "a country registry accepted",
        "    if len(labels) == 2 and len(labels[1]) == 2 and labels[0] in REGISTRY_SECOND:\n        return True\n",
        "",
    ),
    (
        "three-label names read as registries",
        "    if len(labels) == 2 and len(labels[1]) == 2 and labels[0] in REGISTRY_SECOND:",
        "    if len(labels[-1]) == 2 and labels[-2] in REGISTRY_SECOND:",
    ),
    ("a private registry accepted", "    if host in REGISTRIES:\n        return True\n", ""),
    (
        "a name under an open host accepted",
        '    return any(host == name or host.endswith("." + name) for name in OPEN_HOSTS)',
        "    return any(host == name for name in OPEN_HOSTS)",
    ),
    (
        "an open host itself accepted",
        '    return any(host == name or host.endswith("." + name) for name in OPEN_HOSTS)',
        '    return any(host.endswith("." + name) for name in OPEN_HOSTS)',
    ),
    (
        "a tree marked entry read as a name",
        "        elif tree:\n            trees.add(host)\n",
        "        elif tree and own:\n            trees.add(host)\n",
    ),
    # ---- the learner's own file
    (
        "the learner's file ignored",
        "                own, bad = read_hosts(os.path.join(folder, HOSTS_NAME), own=True)",
        "                own, bad = None, []",
    ),
    (
        "the learner's file read as a shipped list",
        "                own, bad = read_hosts(os.path.join(folder, HOSTS_NAME), own=True)",
        "                own, bad = read_hosts(os.path.join(folder, HOSTS_NAME))",
    ),
    (
        "the learner's file replaces the shipped list",
        "        _allowed, code, host = judge(url, hosts, own)\n    decision",
        "        _allowed, code, host = judge(url, hosts, own)\n        hosts = own or hosts\n    decision",
    ),
    (
        "a fault in the learner's file not caught",
        "            except (OSError, ValueError):\n                own = None",
        "            except KeyError:\n                own = None",
    ),
    (
        "unread lines not noted",
        '        if bad:  # lines of the learner\'s file that were not read\n            _log(folder, "note", "bad-entry", None, agent)\n',
        "",
    ),
    (
        "a relative data folder accepted",
        "    if isinstance(folder, str) and os.path.isabs(folder) and os.path.isdir(folder):",
        "    if isinstance(folder, str) and folder and os.path.isdir(folder):",
    ),
    (
        "a data folder that is no folder accepted",
        "    if isinstance(folder, str) and os.path.isabs(folder) and os.path.isdir(folder):",
        "    if isinstance(folder, str) and os.path.isabs(folder):",
    ),
    # ---- the guard
    (
        "the guard off",
        '        if is_own_agent(agent) and guarded(tool, tool_input, places, payload.get("cwd")):\n            return "deny", GUARDED\n',
        "",
    ),
    (
        "the guard speaks to every agent",
        '        if is_own_agent(agent) and guarded(tool, tool_input, places, payload.get("cwd")):',
        '        if guarded(tool, tool_input, places, payload.get("cwd")):',
    ),
    (
        "the guard refuses every write",
        '        if is_own_agent(agent) and guarded(tool, tool_input, places, payload.get("cwd")):',
        "        if is_own_agent(agent):",
    ),
    (
        "the guard only for the fetching helpers",
        '        if is_own_agent(agent) and guarded(tool, tool_input, places, payload.get("cwd")):',
        '        if is_helper(agent) and guarded(tool, tool_input, places, payload.get("cwd")):',
    ),
    (
        "another plugin's agent taken for the plugin's",
        "        and agent_type.startswith(prefix)\n",
        '        and ":" in agent_type\n',
    ),
    (
        "the files' names not guarded",
        '    if os.path.basename(path).lower() in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):\n        return True\n',
        "",
    ),
    (
        "the names matched with their case",
        '    if os.path.basename(path).lower() in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):',
        '    if os.path.basename(path) in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):',
    ),
    (
        "the folders not guarded",
        "    return any(_inside(form, folder) for form in _forms(path) for folder in root + data)",
        "    return False",
    ),
    (
        "a detour or a link not followed",
        "    return [os.path.normpath(path), os.path.realpath(path)]",
        "    return [os.path.normpath(path)]",
    ),
    (
        "a folder's name as a prefix",
        "        return os.path.commonpath([path, folder]) == folder",
        "        return path.startswith(folder)",
    ),
    (
        "a relative path not read from the call's folder",
        "        base = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else os.getcwd()",
        "        base = os.getcwd()",
    ),
    (
        "shell: the files' names not matched",
        '        if "fetch_hosts" in text or "fetch_gate" in text or "plugins/data" in text:\n            return True\n',
        '        if "plugins/data" in text:\n            return True\n',
    ),
    (
        "shell: the data folders not matched",
        '        if "fetch_hosts" in text or "fetch_gate" in text or "plugins/data" in text:',
        '        if "fetch_hosts" in text or "fetch_gate" in text:',
    ),
    (
        "shell: the gate's folders not matched",
        '        return any(mark.lower().replace("\\\\", "/") in text for mark in marks)',
        "        return False",
    ),
    (
        "shell: the whole plugin folder matched",
        '        marks = [os.path.join(form, "hooks") for form in root] + data',
        "        marks = root + data",
    ),
    (
        "shell: case kept",
        '        text = command.lower().replace("\\\\", "/")',
        '        text = command.replace("\\\\", "/")',
    ),
    (
        "the guard waits for the list",
        '    hosts, own, code, host, bad = hosts_of([])[0], None, "guarded", None, []\n    if tool == "WebFetch":',
        '    hosts, own, code, host, bad = hosts_of([])[0], None, "guarded", None, []\n    read_hosts(os.path.join(here, HOSTS_NAME))\n    if tool == "WebFetch":',
    ),
    # ---- the log
    (
        "the log holds the address",
        "        _allowed, code, host = judge(url, hosts, own)\n    decision",
        "        _allowed, code, host = judge(url, hosts, own)\n        host = url\n    decision",
    ),
    (
        "a failing log changes the decision",
        "    except Exception:  # the log must never change a decision\n        return\n",
        "    except KeyError:\n        return\n",
    ),
    (
        "the log grows without end",
        "            if not stat.S_ISREG(info.st_mode) or info.st_size >= LOG_LIMIT:",
        "            if not stat.S_ISREG(info.st_mode):",
    ),
    (
        "the log written through a link",
        '        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)',
        '        flags |= getattr(os, "O_NONBLOCK", 0)',
    ),
    (
        "the log readable by others",
        "        fd = os.open(path, flags, 0o600)",
        "        fd = os.open(path, flags, 0o644)",
    ),
]

COUNT_INVERSIONS = [
    (
        "every line is read, not only the routes tried",
        'TRIED_LINE_RE = re.compile(r"^.*\\btried[ \\t*_`]*:.*$", re.M | re.I)',
        'TRIED_LINE_RE = re.compile(r"^.*$", re.M | re.I)',
    ),
    (
        "anything after `refused:` counts as a host",
        "                if REFUSED_HOST_RE.match(host):\n",
        "                if host:\n",
    ),
    (
        "hosts not lower-cased",
        '                host = raw.lower().rstrip(".")',
        '                host = raw.rstrip(".")',
    ),
    (
        "no cap on the hosts named",
        "sorted(hosts)[:FETCH_REFUSED_HOSTS_MAX]",
        "sorted(hosts)",
    ),
    (
        "reported when nothing was refused",
        '    if refused["count"]:  # issue #555',
        "    if True:  # issue #555",
    ),
    (
        "never reported",
        '    if refused["count"]:  # issue #555',
        "    if False:  # issue #555",
    ),
]


def run(copy, rel, inversions, tests):
    path = copy / rel
    original = (ROOT / rel).read_text(encoding="utf-8")
    open_ = []
    for name, old, new in inversions:
        if ONLY and ONLY not in name:
            continue
        if original.count(old) != 1:
            print("NOT APPLIED", name)
            open_.append(name)
            continue
        path.write_text(original.replace(old, new), encoding="utf-8")
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests],
                cwd=str(copy),
                capture_output=True,
                timeout=TIMEOUT,
            )
            caught = result.returncode != 0
        except subprocess.TimeoutExpired:  # an inversion that makes a test wait for ever
            caught = True
        print("caught     " if caught else "SURVIVED   ", name)
        if not caught:
            open_.append(name)
    path.write_text(original, encoding="utf-8")
    return open_


def main():
    skip = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "runs", ".venv")
    with tempfile.TemporaryDirectory(prefix="fetch-gate-inversions-") as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(str(ROOT), str(copy), ignore=skip)
        open_ = run(copy, GATE, GATE_INVERSIONS, ["tests/test_fetch_gate.py"])
        open_ += run(copy, PREPARED, COUNT_INVERSIONS, ["tests/test_fetch_refused.py"])
    total = sum(1 for name, _, _ in GATE_INVERSIONS + COUNT_INVERSIONS if ONLY in name)
    print("%d inversions, %d not caught" % (total, len(open_)))
    return 1 if open_ else 0


if __name__ == "__main__":
    sys.exit(main())
