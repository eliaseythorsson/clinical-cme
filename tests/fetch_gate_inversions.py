# SPDX-License-Identifier: MIT
# ruff: noqa: E501 - each inversion holds source text exactly as it stands, on one line
"""The inversion check for the fetch gate (issue #555) and the shell reader (issue #592): every
condition the gate, the reader (`scripts/fetch_source.py`) and the refused-fetch count (and the
testing note that carries it, issue #573) rest on is inverted or removed, one at a time, and the
tests must then fail.

    python3 tests/fetch_gate_inversions.py            (about ten minutes)
    python3 tests/fetch_gate_inversions.py "the log"  (only the inversions so named)
    python3 tests/fetch_gate_inversions.py "reader:"  (only the reader's)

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
SOURCE = "plugins/clinical-cme/skills/clinical-cme/scripts/fetch_source.py"
PREPARED = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/prepared.py"
TESTING = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/testing.py"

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
        "shell: the data folder's variable not matched",
        '        if "claude_plugin_data" in text or ("claude_plugin_root" in text and "hooks" in text):',
        '        if ("claude_plugin_root" in text and "hooks" in text):',
    ),
    (
        "shell: the plugin folder's variable not matched",
        '        if "claude_plugin_data" in text or ("claude_plugin_root" in text and "hooks" in text):',
        '        if "claude_plugin_data" in text:',
    ),
    (
        "shell: the plugin folder's variable matched without hooks",
        '        if "claude_plugin_data" in text or ("claude_plugin_root" in text and "hooks" in text):',
        '        if "claude_plugin_data" in text or "claude_plugin_root" in text:',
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

# The shell reader (issue #592). Each is one condition of `scripts/fetch_source.py`.
SOURCE_INVERSIONS = [
    # ---- which address is requested
    (
        "reader: an address is requested unjudged",
        '        if not allowed:\n            return EXIT_REFUSED, "refused: %s" % (host or code), ""\n',
        "",
    ),
    (
        "reader: only the first address is judged",
        "        allowed, code, host = gate.judge(url, hosts)\n        if not allowed:",
        "        allowed, code, host = gate.judge(url, hosts)\n        if not allowed and _hop == 0:",
    ),
    (
        "reader: the first address is not judged, only redirects",
        "        allowed, code, host = gate.judge(url, hosts)\n        if not allowed:",
        "        allowed, code, host = gate.judge(url, hosts)\n        if not allowed and _hop > 0:",
    ),
    (
        "reader: the judgement inverted",
        "        allowed, code, host = gate.judge(url, hosts)\n        if not allowed:",
        "        allowed, code, host = gate.judge(url, hosts)\n        if allowed:",
    ),
    (
        "reader: the opener follows redirects itself",
        "    opener = urllib.request.build_opener(_NoRedirect)",
        "    opener = urllib.request.build_opener()",
    ),
    (
        "reader: the redirect handler hands the next request on",
        "        return None  # every next address is judged before it is requested",
        "        return super().redirect_request(req, fp, code, msg, headers, newurl)",
    ),
    (
        "reader: one redirect more than the limit",
        "    for _hop in range(MAX_HOPS + 1):",
        "    for _hop in range(MAX_HOPS + 2):",
    ),
    (
        "reader: one redirect fewer than the limit",
        "    for _hop in range(MAX_HOPS + 1):",
        "    for _hop in range(MAX_HOPS):",
    ),
    (
        "reader: a redirect to plain http is not asked as https",
        '            if url[:7].lower() == "http://":  # resolvers still hand out plain http: asked as https\n                url = "https://" + url[7:]\n',
        "",
    ),
    (
        "reader: a 303 is no redirect",
        "REDIRECTS = (301, 302, 303, 307, 308)",
        "REDIRECTS = (301, 302, 307, 308)",
    ),
    (
        "reader: a 300 is a redirect",
        "REDIRECTS = (301, 302, 303, 307, 308)",
        "REDIRECTS = (300, 301, 302, 303, 307, 308)",
    ),
    (
        "reader: a redirect relative to nothing",
        "                url = urllib.parse.urljoin(url, target.strip())",
        "                url = target.strip()",
    ),
    (
        "reader: a malformed redirect is a traceback",
        '            except ValueError:\n                return EXIT_NOT_REACHED, "not reached: %s bad redirect" % host, ""',
        "            except KeyError:\n                raise",
    ),
    (
        "reader: a quote in a query sent as it is",
        "    url = urllib.parse.quote(url, safe=_SAFE)\n",
        "",
    ),
    # ---- tries
    (
        "reader: a refusal by the account is tried again",
        '                    return EXIT_NOT_ALLOWED, "not allowed: %s" % host, ""',
        "                    continue",
    ),
    (
        "reader: every failure is the account's refusal",
        '                if re.search(r"\\b(403|407)\\b", str(error)) and "unnel" in str(error):',
        "                if True:",
    ),
    (
        "reader: any 403 is the account's refusal",
        '                if re.search(r"\\b(403|407)\\b", str(error)) and "unnel" in str(error):',
        '                if re.search(r"\\b(403|407)\\b", str(error)):',
    ),
    (
        "reader: any failed tunnel is the account's refusal",
        '                if re.search(r"\\b(403|407)\\b", str(error)) and "unnel" in str(error):',
        '                if "unnel" in str(error):',
    ),
    ("reader: a dropped line is not tried again", "TRIES = 2", "TRIES = 1"),
    ("reader: a dropped line is tried twice more", "TRIES = 2", "TRIES = 3"),
    (
        "reader: a line cut in the answer is a traceback",
        "            except (OSError, http.client.HTTPException) as error:",
        "            except OSError as error:",
    ),
    # ---- the caps
    (
        "reader: bytes past the cap become text",
        "        body = decode(raw[:MAX_BYTES], content_type)",
        "        body = decode(raw, content_type)",
    ),
    (
        "reader: the cut at the cap is silent",
        '        if len(raw) > MAX_BYTES:\n            line += " (first %d bytes)" % MAX_BYTES\n',
        "",
    ),
    (
        "reader: the cut of characters is silent",
        '        line += " (cut at %d)" % len(text)\n',
        "",
    ),
    (
        "reader: --max-chars does not cut",
        "        text = text[: max(0, args.max_chars)]\n",
        "",
    ),
    (
        "reader: a negative --max-chars cuts from the end",
        "        text = text[: max(0, args.max_chars)]\n",
        "        text = text[: args.max_chars]\n",
    ),
    # ---- an honest read
    (
        "reader: any status below 400 is a page read",
        "        if status != 200:  # also 202 (a wait page) and 203 (a browser check)",
        "        if status >= 400:",
    ),
    (
        "reader: 203 is a page read",
        "        if status != 200:  # also 202 (a wait page) and 203 (a browser check)",
        "        if status not in (200, 203):",
    ),
    (
        "reader: an error status is a page read",
        "        if status != 200:  # also 202 (a wait page) and 203 (a browser check)",
        "        if status < 200:",
    ),
    (
        "reader: an obstacle is a page read",
        '        if why:\n            return EXIT_NOT_REACHED, "not reached: %s %s" % (host, why), ""\n',
        "",
    ),
    (
        "reader: a long page with a marker is an obstacle",
        '    if kind != "html" or len(text) >= SHORT_TEXT:\n        return None\n',
        '    if kind != "html":\n        return None\n',
    ),
    (
        "reader: the short text is one character longer",
        'if kind != "html" or len(text) >= SHORT_TEXT:',
        'if kind != "html" or len(text) > SHORT_TEXT:',
    ),
    (
        "reader: markers looked for in JSON and XML",
        '    if kind != "html" or len(text) >= SHORT_TEXT:\n        return None\n',
        "    if len(text) >= SHORT_TEXT:\n        return None\n",
    ),
    (
        "reader: the title is not looked at",
        '    seen = " ".join((title + " " + text).lower().split())',
        '    seen = " ".join(text.lower().split())',
    ),
    (
        "reader: markers compared with their case",
        '    seen = " ".join((title + " " + text).lower().split())',
        '    seen = " ".join((title + " " + text).split())',
    ),
    (
        "reader: an empty page is a page read",
        '    if not text:\n        return "needs a browser" if kind == "html" else "no text"\n',
        "",
    ),
    (
        "reader: an empty answer of an interface needs a browser",
        '        return "needs a browser" if kind == "html" else "no text"',
        '        return "needs a browser"',
    ),
    (
        "reader: the browser check has no markers",
        '        "browser check",\n        (',
        '        "browser check",\n        ()\n        and (',
    ),
    (
        "reader: the sign-in has no markers",
        '        "sign-in",\n        (',
        '        "sign-in",\n        ()\n        and (',
    ),
    (
        "reader: needs-a-browser has no markers",
        '        "needs a browser",\n        (',
        '        "needs a browser",\n        ()\n        and (',
    ),
    (
        "reader: what is not text is printed",
        '        if kind is None:\n            return EXIT_NOT_REACHED, "not reached: %s not text" % host, ""\n',
        '        kind = kind or "plain"\n',
    ),
    (
        "reader: any type is text",
        '    if kind.startswith("text/") or "json" in kind or not kind:',
        "    if True:",
    ),
    (
        "reader: XML is not stripped",
        '    if "xml" in kind:\n        return "xml"\n',
        '    if "xml" in kind:\n        return "plain"\n',
    ),
    (
        "reader: CDATA is dropped",
        '    if kind == "xml":  # a CDATA section is text\n',
        "    if False:\n",
    ),
    # ---- the text
    (
        "reader: a superscript is the next digit",
        '        elif tag == "sup":\n            self.parts.append("^")  # 10^9/L, m^2: a raised figure is not the next digit\n',
        "",
    ),
    (
        "reader: a body does not end what was skipped",
        "            self.skip, self.head = 0, False\n",
        "            self.head = False\n",
    ),
    (
        "reader: a title in the body is taken for the page's title",
        '        self.in_title = self.head and tag == "title"',
        '        self.in_title = tag == "title"',
    ),
    (
        "reader: scripts are text",
        "        if tag in _SKIP:\n            self.skip += 1\n        elif tag in _BLOCK:",
        "        if tag in _BLOCK:",
    ),
    (
        "reader: the header's charset ignored",
        '    names = [m.group(1) for m in [re.search(r"charset=\\"?([\\w-]+)", content_type or "", re.I)] if m]',
        "    names = []",
    ),
    (
        "reader: the page's own charset ignored",
        '    if meta:\n        names.append(meta.group(1).decode("ascii", "replace"))\n',
        "",
    ),
    (
        "reader: the page's charset before the header's",
        '        names.append(meta.group(1).decode("ascii", "replace"))',
        '        names.insert(0, meta.group(1).decode("ascii", "replace"))',
    ),
    (
        "reader: no windows-1252 as the last resort",
        '    return raw.decode("cp1252", "replace")',
        '    return raw.decode("utf-8", "replace")',
    ),
    (
        "reader: an unknown charset is a traceback",
        "        except (LookupError, UnicodeDecodeError):",
        "        except UnicodeDecodeError:",
    ),
    # ---- the outcome line
    (
        "reader: the outcome line holds the address",
        '        line = "read: %s %s %d" % (host, label or "unknown", len(text))',
        '        line = "read: %s %s %d" % (url, label or "unknown", len(text))',
    ),
    (
        "reader: a refusal names the address",
        '            return EXIT_REFUSED, "refused: %s" % (host or code), ""',
        '            return EXIT_REFUSED, "refused: %s" % url, ""',
    ),
    (
        "reader: the server's type goes into the line as sent",
        '        label = re.sub(r"[^a-z0-9/+.-]", "", content_type.split(";")[0].strip().lower())[:40]',
        '        label = content_type.split(";")[0].strip()',
    ),
    (
        "reader: the server's type at any length",
        '        label = re.sub(r"[^a-z0-9/+.-]", "", content_type.split(";")[0].strip().lower())[:40]',
        '        label = re.sub(r"[^a-z0-9/+.-]", "", content_type.split(";")[0].strip().lower())',
    ),
    (
        "reader: a fault is a traceback",
        "    except Exception as error:  # the first line is always an outcome, never a traceback",
        "    except KeyError as error:",
    ),
    (
        "reader: a fault's own words are printed",
        'line = "not reached: %s fault %s" % (host, re.sub(r"\\W", "", type(error).__name__)[:40])',
        'line = "not reached: %s fault %s" % (host, error)',
    ),
    (
        "reader: a fault is a page read",
        '        code, text = EXIT_NOT_REACHED, ""\n        line = "not reached: %s fault',
        '        code, text = EXIT_READ, ""\n        line = "not reached: %s fault',
    ),
    (
        "reader: a console that is not UTF-8 is left as it is",
        '        stream.reconfigure(encoding="utf-8", errors="replace")\n',
        "        pass\n",
    ),
    # ---- the gate and the lists
    (
        "reader: no gate is a traceback",
        "    except Exception:  # no gate, no list: nothing is requested",
        "    except KeyError:",
    ),
    (
        "reader: a missing shipped list is an empty list",
        "    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))",
        "    try:\n        hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))\n    except Exception:\n        hosts = gate.hosts_of([])[0]",
    ),
    (
        "reader: loading the gate leaves a cache file",
        '    module = types.ModuleType("cme_fetch_gate")\n    module.__file__ = path\n    with open(path, encoding="utf-8") as fh:  # compiled here: no cache file beside the gate\n        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin\'s own file\n    return module',
        '    import importlib.util\n\n    spec = importlib.util.spec_from_file_location("cme_fetch_gate", path)\n    module = importlib.util.module_from_spec(spec)\n    spec.loader.exec_module(module)\n    return module',
    ),
    # ---- `--out`
    (
        "reader: --out through a link is not refused before the request",
        '    if os.path.islink(full) or (os.path.lexists(full) and not os.path.isfile(full)):\n        return "--out names a link or what is not a plain file"\n',
        "",
    ),
    (
        "reader: --out may write the gate's files",
        '    if gate.guarded("Write", {"file_path": full}, (plugin, gate.data_folder(env))):\n        return "--out names one of the gate\'s files or the plugin\'s folders"\n',
        "",
    ),
    (
        "reader: --out may write into the plugin's folder",
        '    if gate.guarded("Write", {"file_path": full}, (plugin, gate.data_folder(env))):',
        '    if gate.guarded("Write", {"file_path": full}, (None, gate.data_folder(env))):',
    ),
    (
        "reader: --out guards only the hooks folder",
        "    plugin = os.path.dirname(os.path.dirname(os.path.abspath(gate.__file__)))",
        "    plugin = os.path.dirname(os.path.abspath(gate.__file__))",
    ),
    (
        "reader: --out written for a page not read",
        "    if code == EXIT_READ and args.out:",
        "    if args.out:",
    ),
    (
        "reader: the text printed beside --out",
        "    if code == EXIT_READ and not args.out:",
        "    if code == EXIT_READ:",
    ),
    (
        "reader: text printed for a page not read",
        "    if code == EXIT_READ and not args.out:",
        "    if not args.out:",
    ),
    # ---- an honest request
    (
        "reader: a browser's User-Agent",
        'AGENT = "clinical-cme-fetch (+https://github.com/eliaseythorsson/clinical-cme)"',
        'AGENT = "Mozilla/5.0 (X11; Linux x86_64) clinical-cme-fetch"',
    ),
    (
        "reader: cookies kept and sent back",
        "    opener = urllib.request.build_opener(_NoRedirect)\n",
        '    import http.cookiejar\n\n    global _JAR\n    _JAR = globals().get("_JAR") or http.cookiejar.CookieJar()\n    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPCookieProcessor(_JAR))\n',
    ),
    (
        "reader: an error status handed back with its page",
        '        return error.code, error.headers, b""',
        "        return error.code, error.headers, error.read()",
    ),
    # ---- after the security review of #621
    (
        "reader: a learner's own list is read from the caller's environment",
        "    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))\n    return hosts",
        "    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))\n    folder = gate.data_folder(os.environ)\n    if folder:\n        try:\n            own = gate.read_hosts(os.path.join(folder, gate.HOSTS_NAME), own=True)[0]\n            hosts = (hosts[0] | own[0], hosts[1])\n        except (OSError, ValueError):\n            pass\n    return hosts",
    ),
    (
        "reader: the whole answer is read",
        "            while size <= MAX_BYTES:  # a piece at a time: a line that drips is not waited out",
        "            while True:",
    ),
    (
        "reader: the opener reads no byte past the cap",
        "                part = answer.read1(min(CHUNK, MAX_BYTES + 1 - size))",
        "                part = answer.read1(min(CHUNK, MAX_BYTES - size))",
    ),
    (
        "reader: a line that drips is waited out",
        "                in_time(end)\n                part = answer.read1(",
        "                part = answer.read1(",
    ),
    (
        "reader: the answer is read in one wait",
        "                part = answer.read1(min(CHUNK, MAX_BYTES + 1 - size))",
        "                part = answer.read(MAX_BYTES + 1 - size)",
    ),
    (
        "reader: no request is refused for time",
        "                in_time(end)\n                answer = opener(url, end)",
        "                answer = opener(url, end)",
    ),
    (
        "reader: the page is read without a deadline",
        "        in_time(end)\n        parser.feed(body[at : at + CHUNK])",
        "        parser.feed(body[at : at + CHUNK])",
    ),
    (
        "reader: the deadline never passes",
        "    if left <= 0:\n        raise TooSlow()\n",
        "",
    ),
    (
        "reader: white space folded by a pattern that looks back",
        '    lines = (" ".join(line.split()) for line in "".join(parser.parts).split("\\n"))\n    return "\\n".join(line for line in lines if line), " ".join("".join(parser.title).split())',
        '    text = re.sub(r"[ \\t\\r\\f\\v]+", " ", "".join(parser.parts))\n    return re.sub(r"\\s*\\n\\s*", "\\n", text).strip(), " ".join("".join(parser.title).split())',
    ),
    (
        "reader: CDATA found by a pattern that looks ahead",
        "        body = cdata_as_text(body)",
        '        body = re.sub(r"<!\\[CDATA\\[(.*?)\\]\\]>", lambda m: html.escape(m.group(1)), body, flags=re.S)',
    ),
    (
        "reader: packed bytes are text",
        '    return raw[:2] == b"\\x1f\\x8b" or "\\x00" in start or odd * 10 > len(start)',
        '    return "\\x00" in start or odd * 10 > len(start)',
    ),
    (
        "reader: bytes with a NUL are text",
        '    return raw[:2] == b"\\x1f\\x8b" or "\\x00" in start or odd * 10 > len(start)',
        '    return raw[:2] == b"\\x1f\\x8b" or odd * 10 > len(start)',
    ),
    (
        "reader: bytes that did not decode are text",
        '    return raw[:2] == b"\\x1f\\x8b" or "\\x00" in start or odd * 10 > len(start)',
        '    return raw[:2] == b"\\x1f\\x8b" or "\\x00" in start',
    ),
    (
        "reader: binary bytes under an html type are a page",
        "        kind = None if binary(raw, body) else family(content_type, body)",
        "        kind = family(content_type, body)",
    ),
    (
        "reader: markup sent as plain text is not stripped",
        '        return "html" if body.lstrip()[:1] == "<" else "plain"',
        '        return "plain"',
    ),
    (
        "reader: every plain text is read as markup",
        '        return "html" if body.lstrip()[:1] == "<" else "plain"',
        '        return "html"',
    ),
    (
        "reader: --out onto a file with a second name is not refused before the request",
        '    if os.path.lexists(full) and os.stat(full).st_nlink > 1:  # a second name of another file\n        return "--out names a link or what is not a plain file"\n',
        "",
    ),
    (
        "reader: --out writes a file with a second name",
        "        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:",
        "        if not stat.S_ISREG(info.st_mode):",
    ),
    (
        "reader: --out cuts the older file before it is checked",
        '    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)',
        '    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)',
    ),
    (
        "reader: --out keeps the end of a longer older file",
        "        fh.truncate(0)\n",
        "",
    ),
    (
        "reader: --out follows a link when it writes",
        '    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)',
        "    flags = os.O_WRONLY | os.O_CREAT",
    ),
    (
        "reader: --out may write into the data folder the variable names",
        '    if gate.guarded("Write", {"file_path": full}, (plugin, gate.data_folder(env))):',
        '    if gate.guarded("Write", {"file_path": full}, (plugin, None)):',
    ),
    (
        "reader: --out may write into a data folder no variable names",
        '    if "/plugins/data/" in real or "/plugins/data/" in full.replace("\\\\", "/").lower():\n        return "--out names one of the gate\'s files or the plugin\'s folders"\n',
        "",
    ),
    (
        "reader: a data folder reached by a link is written",
        '    if "/plugins/data/" in real or "/plugins/data/" in full.replace("\\\\", "/").lower():',
        '    if "/plugins/data/" in full.replace("\\\\", "/").lower():',
    ),
    (
        "reader: a failed write of --out is a traceback",
        '        except OSError:\n            stdout.write("not written: --out could not be written\\n")',
        '        except KeyError:\n            stdout.write("not written: --out could not be written\\n")',
    ),
    (
        "reader: a redirect to HTTP:// in capitals is not asked as https",
        '            if url[:7].lower() == "http://":',
        '            if url[:7] == "http://":',
    ),
    (
        "reader: a redirect's address keeps its spaces",
        "                url = urllib.parse.urljoin(url, target.strip())",
        "                url = urllib.parse.urljoin(url, target)",
    ),
    (
        "reader: a browser's Accept header",
        '"Accept": "*/*"',
        '"Accept": "text/html,application/xhtml+xml"',
    ),
    # ---- after the second security review of #621
    (
        "reader: a page names any decoder the interpreter has",
        '    for name in [name for name in names if CHARSETS.match(name.lower())] + ["utf-8"]:',
        '    for name in names + ["utf-8"]:',
    ),
    (
        "reader: the fixed set of charsets matched by its start",
        '    r"|euc-kr|koi8-[ru])\\Z"',
        '    r"|euc-kr|koi8-[ru])"',
    ),
    (
        "reader: a charset in capitals is passed over",
        "if CHARSETS.match(name.lower())]",
        "if CHARSETS.match(name)]",
    ),
    (
        "reader: the work is not done beside a clock",
        "    worker.start()\n    worker.join(DEADLINE)\n",
        "    worker.start()\n    worker.join()\n",
    ),
    (
        "reader: too slow is a traceback",
        "    if done and not isinstance(done[0], TooSlow):\n        raise done[0]\n",
        "    if done:\n        raise done[0]\n",
    ),
    (
        "reader: a fault in the work is too slow",
        "    if done and not isinstance(done[0], TooSlow):\n        raise done[0]\n",
        "",
    ),
    (
        "reader: a page read beside the clock is too slow",
        "    if done and not isinstance(done[0], BaseException):\n        return done[0]\n",
        "",
    ),
    (
        "reader: the last resort is not set",
        "    last_resort(2 * DEADLINE)\n",
        "",
    ),
    (
        "reader: the last resort sets no alarm",
        "        signal.alarm(seconds)",
        "        pass",
    ),
    (
        "reader: a wait on the line longer than the run has left",
        "timeout=max(1, min(TIMEOUT, in_time(end)))",
        "timeout=TIMEOUT",
    ),
    (
        "reader: no gate and the page is asked all the same",
        "        return EXIT_NO_GATE\n    why, folder =",
        "        opener(args.url, None)\n        return EXIT_NO_GATE\n    why, folder =",
    ),
    (
        "reader: --out is refused only after the request",
        '    if why:\n        stdout.write("not written: %s\\n" % why)\n        return EXIT_USAGE\n    try:\n        return _main(',
        '    try:\n        if why:\n            read(args.url, gate, hosts, opener)\n            stdout.write("not written: %s\\n" % why)\n            return EXIT_USAGE\n        return _main(',
    ),
    (
        "reader: --out is written by its path, not into the open folder",
        "        fd = os.open(os.path.basename(path), flags, 0o600, dir_fd=folder)",
        "        fd = os.open(os.path.abspath(path), flags, 0o600)",
    ),
    (
        "reader: a pipe at the name of --out is waited for",
        ' | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)',
        ' | getattr(os, "O_NOFOLLOW", 0)',
    ),
    (
        "reader: --out writes into what is no plain file",
        "        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:",
        "        if info.st_nlink > 1:",
    ),
    (
        "reader: --out readable by others",
        "        fd = os.open(os.path.basename(path), flags, 0o600, dir_fd=folder)",
        "        fd = os.open(os.path.basename(path), flags, 0o644, dir_fd=folder)",
    ),
    (
        "reader: a path written through plugins/data is judged only where it leads",
        '    if "/plugins/data/" in real or "/plugins/data/" in full.replace("\\\\", "/").lower():',
        '    if "/plugins/data/" in real:',
    ),
    (
        "reader: characters that did not decode are not counted",
        'if c == "\\ufffd" or (c < " "',
        'if (c < " "',
    ),
    # ---- after the third security review of #621
    (
        "reader: the folder that was opened is not judged again",
        "        why = out_refusal(os.path.join(real, os.path.basename(path)), gate, env) if same else None",
        "        why = None",
    ),
    (
        "reader: a folder other than the one its path names is written",
        "        same = os.path.realpath(real) == real and os.path.samestat(os.stat(real), os.fstat(folder))",
        "        same = os.path.realpath(real) == real",
    ),
    (
        "reader: a folder whose path has changed is written",
        "        same = os.path.realpath(real) == real and os.path.samestat(os.stat(real), os.fstat(folder))",
        "        same = os.path.samestat(os.stat(real), os.fstat(folder))",
    ),
    (
        "reader: the folder is opened through links",
        "            step = os.open(name, flags, dir_fd=fd)",
        "            step = os.open(name, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)",
    ),
    (
        "reader: the folder is opened through dots",
        '            if name in (".", ".."):\n                raise OSError("not a real path")\n',
        "",
    ),
    (
        "reader: a name that goes between two looks is a traceback",
        "    except OSError:  # also a name that went between two looks at it",
        "    except KeyError:",
    ),
    (
        "reader: a refused folder stays open",
        '    os.close(folder)\n    return why or "the folder of --out',
        '    return why or "the folder of --out',
    ),
    (
        "reader: the opened folder is never closed",
        "        if folder is not None:\n            os.close(folder)\n",
        "        pass\n",
    ),
    (
        "reader: the worker keeps the program alive",
        "    worker = threading.Thread(target=work, daemon=True)",
        "    worker = threading.Thread(target=work)",
    ),
    (
        "reader: what ends the work is called too slow",
        "        except BaseException as error:  # handed to the caller below",
        "        except Exception as error:",
    ),
    (
        "reader: --out is not checked",
        "    why, folder = out_check(args.out, gate, env) if args.out else (None, None)",
        "    why, folder = None, None",
    ),
    (
        "reader: the folder of --out is not kept open for the request",
        "        if same and not why:\n            return None, folder",
        "        if same and not why:\n            os.close(folder)\n            return None, None",
    ),
    (
        "reader: the folder of --out is opened as it is named, link and all",
        "        real = os.path.realpath(os.path.dirname(os.path.abspath(path)))",
        "        real = os.path.dirname(os.path.abspath(path))",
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
        "the count not kept with the round",
        '        plan["prepared"] = dict(plan.get("prepared") or {}, fetch_refused=refused)',
        "        pass",
    ),
    (
        "the count kept only when something was refused",
        "    if not args.no_evidence:  # kept with the round for its testing note (issue #573)",
        '    if refused["count"] and not args.no_evidence:  # kept with the round (issue #573)',
    ),
    (
        "the count kept for a round prepared without a checker",
        "    if not args.no_evidence:  # kept with the round for its testing note (issue #573)",
        "    if True:  # kept with the round for its testing note (issue #573)",
    ),
    (
        "never reported",
        '    if refused["count"]:  # issue #555',
        "    if False:  # issue #555",
    ),
]

# the count kept with the prepared round and read by its testing note (issue #573)
NOTE_INVERSIONS = [
    (
        "note: the count never carried",
        '        "fetch_refused": prepared_fetch_refused(work, sid),',
        '        "fetch_refused": None,',
    ),
    (
        "note: a round not prepared ahead read",
        '    if not isinstance(prepared, dict) or prepared.get("used") is not True:',
        "    if not isinstance(prepared, dict):",
    ),
    (
        "note: another round's count read",
        '    if prepared.get("session_id") != sid:\n        return None\n',
        "",
    ),
    (
        "note: a count not a whole number read",
        '    if not isinstance(got, dict) or type(got.get("count")) is not int or got["count"] < 0:',
        "    if not isinstance(got, dict):",
    ),
    (
        "note: a negative count read",
        '    if not isinstance(got, dict) or type(got.get("count")) is not int or got["count"] < 0:',
        '    if not isinstance(got, dict) or type(got.get("count")) is not int:',
    ),
    (
        "note: anything taken for a host",
        "    hosts = [h for h in hosts if isinstance(h, str) and REFUSED_HOST_RE.match(h)]\n",
        "",
    ),
    (
        "note: any text taken for a host",
        "    hosts = [h for h in hosts if isinstance(h, str) and REFUSED_HOST_RE.match(h)]",
        "    hosts = [h for h in hosts if isinstance(h, str)]",
    ),
    (
        "note: no cap on the hosts",
        '    return {"count": got["count"], "hosts": hosts[:FETCH_REFUSED_HOSTS_MAX]}',
        '    return {"count": got["count"], "hosts": hosts}',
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
        open_ += run(copy, SOURCE, SOURCE_INVERSIONS, ["tests/test_fetch_source.py"])
        open_ += run(copy, PREPARED, COUNT_INVERSIONS, ["tests/test_fetch_refused.py"])
        open_ += run(copy, TESTING, NOTE_INVERSIONS, ["tests/test_fetch_refused.py"])
    every = GATE_INVERSIONS + SOURCE_INVERSIONS + COUNT_INVERSIONS + NOTE_INVERSIONS
    total = sum(1 for name, _, _ in every if ONLY in name)
    print("%d inversions, %d not caught" % (total, len(open_)))
    return 1 if open_ else 0


if __name__ == "__main__":
    sys.exit(main())
