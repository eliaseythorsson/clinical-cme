# SPDX-License-Identifier: MIT
# ruff: noqa: E501 - each inversion holds source text exactly as it stands, on one line
"""The inversion check for the fetch gate (issue #555), the shell reader (issue #592), its
PDF reader (issue #594), its papers by number (issue #595), the sections of a page (issue #927)
and the site check (issue #596):
every condition the gate, the reader (`scripts/fetch_source.py`), the PDF reader
(`scripts/pdf_text.py`), the site check (`scripts/check_sites.py`) and the refused-fetch count
(and the testing note that carries it, issue #573) rest on is inverted or removed, one at a
time, and the tests must then fail.

    python3 tests/fetch_gate_inversions.py            (about ten minutes)
    python3 tests/fetch_gate_inversions.py "the log"  (only the inversions so named)
    python3 tests/fetch_gate_inversions.py "reader:"  (only the reader's)
    python3 tests/fetch_gate_inversions.py "pdf:"     (only the PDF reader's)
    python3 tests/fetch_gate_inversions.py "papers:"  (only the papers by number)
    python3 tests/fetch_gate_inversions.py "sections:" (only the sections of a page)
    python3 tests/fetch_gate_inversions.py "check:"   (only the site check)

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
PDF = "plugins/clinical-cme/skills/clinical-cme/scripts/pdf_text.py"
SECTIONS = "plugins/clinical-cme/skills/clinical-cme/scripts/page_sections.py"
PREPARED = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/prepared.py"
TESTING = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/testing.py"
WEBSITES = "plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/websites.py"
CHECK = "plugins/clinical-cme/skills/clinical-cme/scripts/check_sites.py"

ONLY = sys.argv[1] if len(sys.argv) > 1 else ""  # run only the inversions whose name holds this
TIMEOUT = 240  # seconds for one run of a test file; the gate's tests take about five

# (what is inverted, the text as it stands, the text it becomes)
GATE_INVERSIONS = [
    # ---- who the gate speaks for
    (
        "a former helper given its fetch back",  # #601: no agent of the plugin has WebFetch
        "HELPERS = frozenset()\n",
        'HELPERS = frozenset({"cme-checker"})\n',
    ),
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
        '        if host is None or name.endswith(".") or refused_entry(host):',
        "        if host is None or refused_entry(host):",
    ),
    (
        "registry names and open hosts accepted",
        '        if host is None or name.endswith(".") or refused_entry(host):',
        '        if host is None or name.endswith("."):',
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
        "        elif False:\n            trees.add(host)\n",
    ),
    # ---- the data folder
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
        '    if os.path.basename(path).casefold() in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):\n        return True\n',
        "",
    ),
    (
        "the names matched with their case",
        '    if os.path.basename(path).casefold() in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):',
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
        '        return any(mark.casefold().replace("\\\\", "/") in text for mark in marks)',
        "        return False",
    ),
    (
        "shell: the whole plugin folder matched",
        '        marks = [os.path.join(form, "hooks") for form in root] + data',
        "        marks = root + data",
    ),
    (
        "shell: case kept",
        '        text = command.casefold().replace("\\\\", "/")',
        '        text = command.replace("\\\\", "/")',
    ),
    (
        "the guard waits for the list",
        '    hosts, code, host = hosts_of([])[0], "guarded", None\n    if tool == "WebFetch":',
        '    hosts, code, host = hosts_of([])[0], "guarded", None\n    read_hosts(os.path.join(here, HOSTS_NAME))\n    if tool == "WebFetch":',
    ),
    # ---- the log
    (
        "the log holds the address",
        "        _allowed, code, host = judge(url, hosts)\n    decision",
        "        _allowed, code, host = judge(url, hosts)\n        host = url\n    decision",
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
    # ---- after the review of 2026-12-22
    (
        "a letter that folds to a plain one is not guarded",
        "path, folder = path.casefold(), folder.casefold()",
        "path, folder = path.lower(), folder.lower()",
    ),
    (
        "shell: a letter that folds to a plain one is not matched",
        "text = command.casefold().replace",
        "text = command.lower().replace",
    ),
    (
        "a guarded folder in another case is not guarded",
        "    path, folder = path.casefold(), folder.casefold()\n",
        "",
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
        "        text = text[:most]\n",
        "",
    ),
    (
        "reader: a negative --max-chars cuts from the end",
        "        text = text[:most]\n",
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
        '        elif tag == "sup":\n            self.parts.append(_SUP)  # 10^9/L, m^2: a raised figure is not the next digit\n',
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
        "            self.skip += 1\n",
        "            self.skip += 0\n",
    ),
    (
        "reader: the header's charset ignored",
        '    names = [m.group(1) for m in [re.search(r"charset=\\"?([\\w-]+)", content_type or "", re.I)] if m]',
        "    names = []",
    ),
    (
        "reader: the page's own charset ignored",
        '        names.append(meta.group(1).decode("ascii", "replace"))\n',
        "        pass\n",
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
        '    module = types.ModuleType(name)\n    module.__file__ = path\n    with open(path, encoding="utf-8") as fh:  # compiled here: no cache file beside it\n        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin\'s own file\n    return module',
        "    import importlib.util\n\n    spec = importlib.util.spec_from_file_location(name, path)\n    module = importlib.util.module_from_spec(spec)\n    spec.loader.exec_module(module)\n    return module",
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
    # ---- issue #662: an older --out never stands for a page not read
    (
        "reader: an older --out is kept when no page is read",
        "                write_out(args.out, None, folder)\n",
        "                pass\n",
    ),
    (
        "reader: an older --out that cannot be emptied is passed over",
        '                stdout.write("not written: --out could not be emptied\\n")\n                return EXIT_USAGE\n',
        "                pass\n",
    ),
    (
        "reader: emptying --out makes a file",
        "    if text is None:\n        flags &= ~os.O_CREAT\n",
        "",
    ),
    (
        "reader: emptying --out writes a line",
        "        if text is not None:\n            fh.write(text",
        '        if True:\n            fh.write((text or "")',
    ),
    (
        "reader: a missing older --out is a fault",
        "        if text is None:  # no older file: nothing to empty\n            return\n",
        "",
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
        "    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))\n    folder = gate.data_folder(os.environ)\n    if folder:\n        try:\n            own = gate.read_hosts(os.path.join(folder, gate.HOSTS_NAME))[0]\n            hosts = (hosts[0] | own[0], hosts[1])\n        except (OSError, ValueError):\n            pass\n    return hosts",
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
        "            in_time(end)\n            answer = opener(url, end)",
        "            answer = opener(url, end)",
    ),
    (
        "reader: the page is read without a deadline",
        "    parser = _Text(kind)\n    for at in range(0, len(body), CHUNK):\n        in_time(end)\n",
        "    parser = _Text(kind)\n    for at in range(0, len(body), CHUNK):\n",
    ),
    (
        "reader: the deadline never passes",
        "    if left <= 0:\n        raise TooSlow()\n",
        "",
    ),
    (
        "reader: white space folded by a pattern that looks back",
        '    lines = (" ".join(line.split()) for line in settled("".join(parser.parts)).split("\\n"))\n    text = "\\n".join(line for line in lines if line)\n',
        '    text = re.sub(r"[ \\t\\r\\f\\v]+", " ", settled("".join(parser.parts)))\n    text = re.sub(r"\\s*\\n\\s*", "\\n", text).strip()\n',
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
        "    why, folder = out_check(args.out, gate, env) if args.out else (None, None)\n",
        "    why, folder = out_check(args.out, gate, env) if args.out else (None, None)\n    if why:\n        read(args.url, gate, hosts, opener)\n",
    ),
    (
        "reader: --out is written by its path, not into the open folder",
        "        fd = os.open(os.path.basename(path), flags, 0o600, dir_fd=folder)",
        "        fd = os.open(os.path.abspath(path), flags, 0o600)",
    ),
    (
        "reader: a pipe at the name of --out is waited for",
        'os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)',
        'os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)',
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
        "    finally:\n        for fd in (folder, shelf and shelf[1]):\n",
        "    finally:\n        for fd in (shelf and shelf[1],):\n",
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
    # ---- issue #594: a PDF is read as its text
    (
        "reader: a pdf is not known by its first bytes",
        '    return raw[:5] == b"%PDF-"',
        "    return False",
    ),
    (
        "reader: bytes that only hold the mark somewhere are a pdf",
        '    return raw[:5] == b"%PDF-"',
        '    return b"%PDF-" in raw[:1024]',
    ),
    (
        "reader: a pdf is known by its first four bytes",
        '    return raw[:5] == b"%PDF-"',
        '    return raw[:4] == b"%PDF"',
    ),
    (
        "reader: a pdf is read before its status is looked at",
        "        if status != 200:  # also 202 (a wait page) and 203 (a browser check)\n",
        "        if status != 200 and not is_pdf(raw):\n",
    ),
    (
        "reader: a pdf's bytes past the cap are read",
        "        text, pages, whole = reader.text_of(raw[:MAX_BYTES], lambda: in_time(end))",
        "        text, pages, whole = reader.text_of(raw, lambda: in_time(end))",
    ),
    (
        "reader: a pdf is read without the clock",
        "        text, pages, whole = reader.text_of(raw[:MAX_BYTES], lambda: in_time(end))",
        "        text, pages, whole = reader.text_of(raw[:MAX_BYTES], lambda: None)",
    ),
    (
        "reader: a locked pdf is a traceback",
        "    except reader.Locked:\n",
        "    except ZeroDivisionError:\n",
    ),
    (
        "reader: a pdf without text is a page read",
        "    if not text:\n        why = ",
        "    if text is None:\n        why = ",
    ),
    (
        "reader: an unreadable pdf is called a scan",
        '        why = "pdf without text" if whole else "pdf not read"',
        '        why = "pdf without text"',
    ),
    (
        "reader: a scan is called unreadable",
        '        why = "pdf without text" if whole else "pdf not read"',
        '        why = "pdf not read"',
    ),
    (
        "reader: a pdf cut by a bound is called whole",
        '"" if whole else ", not all read")',
        '"")',
    ),
    (
        "reader: every pdf is called not all read",
        '"" if whole else ", not all read")',
        '", not all read")',
    ),
    (
        "reader: one page is called pages",
        '"" if pages == 1 else "s"',
        '"s"',
    ),
    (
        "reader: the cut of a pdf at the cap is silent",
        '    if len(raw) > MAX_BYTES:\n        line += " (first %d bytes)" % MAX_BYTES\n    return EXIT_READ, line, text\n\n',
        "    return EXIT_READ, line, text\n\n",
    ),
    (
        "reader: the pdf's type comes from the server",
        '    line = "read: %s application/pdf %d (%s)" % (host, len(text), count)',
        '    line = "read: %s %s %d (%s)" % (host, "secret", len(text), count)',
    ),
    (
        "reader: the pdf reader is taken from the folder the caller stands in",
        '    return load_file(os.path.join(here, "pdf_text.py"), "cme_pdf_text")',
        '    return load_file(os.path.abspath("pdf_text.py"), "cme_pdf_text")',
    ),
    (
        "reader: the pdf reader is loaded for every page",
        "        if is_pdf(raw):\n",
        "        load_pdf()\n        if is_pdf(raw):\n",
    ),
    (
        "reader: loading a file of the plugin leaves a cache beside it",
        '        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin\'s own file',
        '        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin\'s own file\n    open(path + "c", "w").close()',
    ),
    # ---- the 2026-12-22 pass: figures kept apart, tables, formulas, bytes
    (
        "reader: a fraction read as a power",
        "    (_FRACTION, lambda m:",
        '    (re.compile("(?!)"), lambda m:',
    ),
    (
        "reader: the whole number runs into its fraction",
        '(m[1] and m[1] + " ", m[2]',
        "(m[1], m[2]",
    ),
    (
        "reader: a power over a figure is a fraction",
        "\\s*(?:[/\\u2215\\u2044]\\s*%s|\\u2044)\\s*",
        "\\s*(?:[/\\u2215\\u2044]\\s*%s|[/\\u2044])\\s*",
    ),
    (
        "reader: two figures that touch are one number",
        '(_BETWEEN, lambda m: " ")',
        '(_BETWEEN, lambda m: "")',
    ),
    (
        "reader: a dose of .5 runs into a note's number",
        '+(?=\\.?\\d)" %',
        '+(?=\\d)" %',
    ),
    (
        "reader: a lowered figure has no edge",
        '        elif tag == "sub":\n            self.parts.append(_SUB)\n',
        "",
    ),
    (
        "reader: a raised figure has no end",
        '            self.edge(_SUP if tag == "sup" else _SUB, _END)',
        '            if tag == "sub":\n                self.edge(_SUB, _END)',
    ),
    (
        "reader: a link has no edge before it",
        "                self.parts.append(_LINK)",
        '                self.parts.append("")',
    ),
    (
        "reader: a number of a formula has no edge",
        '            if tag == "mfrac":\n                self.parts.append(_EDGE)\n',
        "",
    ),
    (
        "reader: brackets round one sign",
        "    (_ONE_SIGN, lambda m: _EDGE + m[1] + _EDGE),\n",
        "",
    ),
    (
        "reader: a root is not shown",
        '            self.parts.append("\\u221a" + _OPEN)\n            end += _SHUT\n',
        "            pass\n",
    ),
    (
        "reader: a third root is a power",
        '    "mroot": {2: "^(1/"},  # the third root of 8 is 8^(1/3)\n',
        "",
    ),
    (
        "reader: brackets of a formula are lost",
        '            self.parts.append(named.get("open", "(") or "")\n',
        "",
    ),
    (
        "reader: a style that strikes out is not seen",
        "        style = next((v.lower() for",
        "        style = next((v for",
    ),
    (
        "reader: a struck paragraph without an end goes on",
        "        while self.struck and self.struck[-1].begins(tag):",
        "        while False:",
    ),
    (
        "reader: an element with no end is struck out for ever",
        " and tag not in _VOID:",
        ":",
    ),
    (
        "reader: TeX read beside its formula",
        '                self.parts[place[0] : place[1]] = [""] * (place[1] - place[0])',
        "                pass",
    ),
    (
        "reader: TeX read after its formula",
        "                    del self.parts[place[0] :]",
        "                    pass",
    ),
    (
        "reader: a formula's annotation is read",
        "        elif tag in _AGAIN and self.mute is None:\n            self.mute = len(self.math)\n",
        "",
    ),
    (
        "reader: an annotation without an end mutes the page",
        "                if self.mute is not None and len(self.math) <= self.mute:\n                    self.mute = None\n",
        "",
    ),
    (
        "reader: an empty cell vanishes",
        'row.append(text if _SIGNS.sub("", text).strip() else EMPTY)',
        "row.extend([text] if text else [])",
    ),
    (
        "reader: a cell with a tick is empty",
        "        elif self.tables and self.tables[-1].cell:\n            self.parts",
        "        elif False:\n            self.parts",
    ),
    (
        "reader: a cell that reaches down is not held",
        "                    if down > 1:\n                        held[column] = down\n",
        "",
    ),
    (
        "reader: a cell reaches down for ever",
        "left - 1 for place, left in held.items() if left > 1",
        "left for place, left in held.items() if left > 1",
    ),
    (
        "reader: a cell reaches into the next part of its table",
        "                group, held = now, {}",
        "                group = now",
    ),
    (
        "reader: a cell reaches over one column only",
        "line.append(LEFT if step else text)",
        "line.extend([] if step else [text])",
    ),
    (
        "reader: a table round a table is laid out",
        "        if self.tables:\n            self.tables[-1].plain = True\n",
        "",
    ),
    (
        "reader: cells placed by name are guessed at",
        "            if place is None:\n                self.plain = True\n",
        "            if place is None:\n                pass\n",
    ),
    (
        "reader: a long cell makes a row",
        "                if self.shown_length(text) > CELL_LONG:\n                    return None\n",
        "",
    ),
    (
        "reader: cells that stretch have no bound",
        "        return self.spanned <= SPANNED",
        "        return self.spanned >= 0",
    ),
    (
        "reader: a row short of its cells past the bound",
        "            if self.spanned > SPANNED:\n                return None\n",
        "",
    ),
    (
        "reader: a bar inside a cell looks like two cells",
        '                text = text.replace(" | ", " \\u00a6 ")\n',
        "",
    ),
    (
        "reader: an image of a sign is lost",
        "        if _SIGN_ALT.match(alt):",
        "        if not alt:",
    ),
    (
        "reader: a logo's words are text",
        "        if _SIGN_ALT.match(alt):",
        "        if alt:",
    ),
    (
        "reader: images alone are a page",
        '    if not _NO_WORDS.sub("", text):  # images and empty cells alone are no page\n        text = ""\n',
        "",
    ),
    (
        "reader: a dash of windows is a control",
        "        return text.translate(_C1) if re",
        "        return text if re",
    ),
    (
        "reader: one bad byte makes a page of UTF-8 windows-1252",
        ">= 2 * lost:  # no fewer read than lost",
        "< 0:",
    ),
    (
        "reader: the mark of UTF-8 is not looked for",
        '    if raw[:3] == b"\\xef\\xbb\\xbf":',
        "    if False:",
    ),
    (
        "reader: a page's own UTF-16 is believed",
        '    if meta and not re.match(rb"utf-?16", meta.group(1), re.I):',
        "    if meta:",
    ),
    (
        "reader: soft hyphens stay",
        '_EDGES + "\\u00ad\\u200b\\u2060\\ufeff"}',
        '_EDGES + "\\u200b\\u2060\\ufeff"}',
    ),
    # ---- after the review of 2026-12-22
    (
        "reader: a power that is a fraction reads as a fraction",
        "(\\d|(?<![\\w)\\]%s]))[%s]*%s[\\s%s]*",
        "(\\d|(?<![%s]))[%s]*%s[\\s%s]*",
    ),
    (
        "reader: a date after a note is a fraction",
        '(\\d{1,3})(?!\\d|%s?/)"',
        '(\\d{1,3})(?!\\d|%s{99})"',
    ),
    (
        "reader: an element that holds nothing parts a number",
        "        if self.parts and self.parts[-1] == start:",
        "        if False:",
    ),
    (
        "reader: a figure before a formula is part of its first",
        '        elif tag == "math":  # the text beside',
        '        elif tag == "no math":  # the text beside',
    ),
    (
        "reader: a link without an address parts nothing",
        'or not keys & {"name", "id"}',
        "",
    ),
    (
        "reader: a place that has a name parts a number",
        '"href" in keys or not keys & {"name", "id"}',
        "True",
    ),
    (
        "reader: a figure after a power of a formula is its next digit",
        '            end = _EDGE + end\n        elif tag == "math":',
        '            pass\n        elif tag == "math":',
    ),
    (
        "reader: a lowered figure of a formula is the next digit",
        '    "msub": {2: _EDGE},\n',
        "",
    ),
    (
        "reader: TeX is blanked for every part of a formula",
        "                self.either[0] = None  # once",
        "                pass  # once",
    ),
    (
        "reader: a struck element's parent does not end it",
        'return "around" if around else None',
        "return None",
    ),
    (
        "reader: a stray end of a paragraph ends what is struck",
        "            around = self.tag not in _BLOCK",
        "            around = True",
    ),
    (
        "reader: a struck element ends with one inside it",
        "        if self.count.get(tag):\n",
        "        if False:\n",
    ),
    (
        "reader: a list inside a struck item ends it",
        "not any(self.count.get(name) for name in kept_by)",
        "True",
    ),
    (
        "reader: a table inside a struck cell ends it",
        '            return not self.count.get("table")',
        "            return True",
    ),
    (
        "reader: the next cell does not end what is struck in one",
        "        if self.in_cell and tag in",
        "        if False and tag in",
    ),
    (
        "reader: bold struck out ends with its paragraph",
        "        if self.goes_on:",
        "        if False:",
    ),
    (
        "reader: columns passed over are not said",
        "                while place is not None and column < place and self.room():",
        "                while False:",
    ),
    (
        "reader: a column used already is written over",
        "                if place is not None and (column != place or place in held):\n                    return None\n",
        "",
    ),
    (
        "reader: a span that runs back is laid out",
        "                self.plain = self.plain or wide < 1\n",
        "",
    ),
    (
        "reader: a column's own number is not read",
        'place = int(number) - 1 if re.match(r"[1-9][0-9]{0,2}\\Z", number) else',
        "place = 0 if False else",
    ),
    (
        "reader: a part of a table keeps the columns of the one before",
        "self.tables[-1].names, self.tables[-1].group = {}, self.tables[-1].group + 1",
        "self.tables[-1].group += 1",
    ),
    (
        "reader: no columns for a cell is a thousand",
        '    least = 1000 if name == "rowspan" else 1',
        "    least = 1000",
    ),
    (
        "reader: a head's cell reaches past the head's end",
        '            elif self.tables and tag in ("thead", "tbody", "tfoot"):\n                self.tables[-1].group += 1\n',
        "",
    ),
    (
        "reader: an arrow of a menu is a sign",
        '            self.parts.append(" [image: %s] " % alt)',
        "            self.parts.append(alt)",
    ),
    (
        "reader: an image that may be a sign is passed over",
        "        elif alt in _MAYBE_SIGN:",
        "        elif False:",
    ),
]

# The PDF reader (issue #594). Each is one condition of `scripts/pdf_text.py`.
PAPER_INVERSIONS = [
    # ---- the forms and their rules
    (
        "papers: a form read as an address",
        "    code, line, text = find(args.url, gate, hosts, opener)",
        "    code, line, text = read(args.url, gate, hosts, opener)",
    ),
    (
        "papers: an address read as a form",
        "    if form is None:\n        return read(arg, gate, hosts, opener)\n",
        "",
    ),
    (
        "papers: a form that breaks its rule is asked",
        '    if value is None:\n        return EXIT_REFUSED, "refused: %s form" % name, ""\n',
        "",
    ),
    (
        "papers: a form without its colon",
        "    if not colon or name not in FORMS:",
        "    if name not in FORMS:",
    ),
    (
        "papers: a form's name in capitals is no form",
        "    name = name.strip().lower()",
        "    name = name.strip()",
    ),
    ("papers: a value is not trimmed", "    value = value.strip()\n", ""),
    (
        "papers: a PMCID in small letters is no PMCID",
        "        value = value.upper()",
        "        pass",
    ),
    (
        "papers: a title keeps every character",
        '        value = " ".join(re.sub(r"[^\\w-]", " ", value).split())[:512] or None',
        '        value = " ".join(value.split())[:512] or None',
    ),
    (
        "papers: a huge title is not cut first",
        '        value = " ".join(re.sub(r"[^\\w-]", " ", value).split())[:512] or None',
        '        value = " ".join(re.sub(r"[^\\w-]", " ", value).split()) or None',
    ),
    (
        "papers: an empty title is a title",
        '        value = " ".join(re.sub(r"[^\\w-]", " ", value).split())[:512] or None',
        '        value = " ".join(re.sub(r"[^\\w-]", " ", value).split())[:512]',
    ),
    (
        "papers: any value is taken",
        "    return name, value if rule.match(value) else None",
        "    return name, value",
    ),
    (
        "papers: a PMID of ten digits",
        'PMID = re.compile(r"[0-9]{1,9}\\Z")',
        'PMID = re.compile(r"[0-9]{1,10}\\Z")',
    ),
    (
        "papers: a PMID with a tail",
        'PMID = re.compile(r"[0-9]{1,9}\\Z")',
        'PMID = re.compile(r"[0-9]{1,9}")',
    ),
    (
        "papers: a PMCID with a tail",
        'PMCID = re.compile(r"PMC[0-9]{1,9}\\Z")',
        'PMCID = re.compile(r"PMC[0-9]{1,9}")',
    ),
    (
        "papers: a PMCID without PMC",
        'PMCID = re.compile(r"PMC[0-9]{1,9}\\Z")',
        'PMCID = re.compile(r"(?:PMC)?[0-9]{1,9}\\Z")',
    ),
    (
        "papers: a DOI with a tail",
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}")',
    ),
    (
        "papers: a DOI of a short prefix",
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
        'DOI = re.compile(r"10\\.[0-9]{3,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
    ),
    (
        "papers: a DOI too long",
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,201}\\Z")',
    ),
    (
        "papers: a DOI with any character",
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
        'DOI = re.compile(r"10\\.[0-9]{4,9}/\\S{1,200}\\Z")',
    ),
    (
        "papers: a DOI with no prefix",
        'DOI = re.compile(r"10\\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
        'DOI = re.compile(r"[0-9.]{4,12}/[-._;()/:a-zA-Z0-9]{1,200}\\Z")',
    ),
    # ---- JSON
    (
        "papers: a long number in JSON is worked out",
        "        return json.loads(text, parse_int=str, parse_float=str, parse_constant=str)",
        "        return json.loads(text, parse_float=str, parse_constant=str)",
    ),
    (
        "papers: a long fraction in JSON is worked out",
        "        return json.loads(text, parse_int=str, parse_float=str, parse_constant=str)",
        "        return json.loads(text, parse_int=str, parse_constant=str)",
    ),
    (
        "papers: NaN in JSON is a number",
        "        return json.loads(text, parse_int=str, parse_float=str, parse_constant=str)",
        "        return json.loads(text, parse_int=str, parse_float=str)",
    ),
    (
        "papers: JSON nested too deep is a fault",
        "    except (ValueError, RecursionError):\n        return None",
        "    except ValueError:\n        return None",
    ),
    (
        "papers: a list is dug as a dictionary",
        "        value = value.get(key) if isinstance(value, dict) else None",
        "        value = value.get(key) if value is not None else None",
    ),
    (
        "papers: a value of no text is shown",
        '    if not isinstance(value, str):\n        return ""\n',
        "",
    ),
    (
        "papers: a value is not cut",
        '    return " ".join(as_text(value, "html", end)[0].split())[:cap]',
        '    return " ".join(as_text(value, "html", end)[0].split())',
    ),
    (
        "papers: a value keeps its markup",
        '    return " ".join(as_text(value, "html", end)[0].split())[:cap]',
        '    return " ".join(value.split())[:cap]',
    ),
    (
        "papers: a lite record's journal is left out",
        '    journal = dig(hit, "journalInfo", "journal", "title") or hit.get("journalTitle")',
        '    journal = dig(hit, "journalInfo", "journal", "title")',
    ),
    (
        "papers: an empty value is shown",
        '    lines = ["%s: %s" % (label, value) for label, value in shown if value]',
        '    lines = ["%s: %s" % (label, value) for label, value in shown]',
    ),
    (
        "papers: an abstract of no text is read",
        "    if isinstance(summary, str):\n        lines",
        "    if summary is not False:\n        lines",
    ),
    (
        "papers: the abstract keeps its markup",
        '        lines += ["", as_text(summary, "html", end)[0]]',
        '        lines += ["", summary]',
    ),
    (
        "papers: a number of any shape reaches the line",
        "        if isinstance(hit.get(key), str) and rule.match(hit.get(key))",
        "        if isinstance(hit.get(key), str)",
    ),
    (
        "papers: a number of no text is matched",
        "        if isinstance(hit.get(key), str) and rule.match(hit.get(key))",
        "        if rule.match(hit.get(key))",
    ),
    (
        "papers: a record with no number names no DOI",
        '    return " " + " ".join(found or ["doi " + doi])',
        '    return " " + " ".join(found)',
    ),
    # ---- pmid
    ("papers: NCBI is not told the tool", 'TOOL = "clinical-cme"', 'TOOL = ""'),
    (
        "papers: a pmid not reached is checked as a record",
        "    code, line, text = step(url % (pmid, TOOL))\n    if code != EXIT_READ:\n        return code, line, text\n",
        "    code, line, text = step(url % (pmid, TOOL))\n",
    ),
    (
        "papers: any text is the record",
        '    if not re.search(r"^PMID: %s\\b" % pmid, text, re.M):',
        "    if not text:",
    ),
    (
        "papers: a longer PMID is the record",
        '    if not re.search(r"^PMID: %s\\b" % pmid, text, re.M):',
        '    if not re.search(r"^PMID: %s" % pmid, text, re.M):',
    ),
    (
        "papers: the PMID line only at the start",
        '    if not re.search(r"^PMID: %s\\b" % pmid, text, re.M):',
        '    if not re.search(r"^PMID: %s\\b" % pmid, text):',
    ),
    (
        "papers: the line does not name the PMID",
        '    return code, line + " pmid " + pmid, text',
        "    return code, line, text",
    ),
    # ---- doi
    (
        "papers: the DOI is sent as it stands",
        '    term = urllib.parse.quote(doi + "[doi]", safe="")',
        '    term = doi + "[doi]"',
    ),
    (
        "papers: the DOI is searched in every field",
        '    term = urllib.parse.quote(doi + "[doi]", safe="")',
        '    term = urllib.parse.quote(doi, safe="")',
    ),
    (
        "papers: any list of ids is taken",
        "    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
        "    if ids and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
    ),
    (
        "papers: the first of many ids is taken",
        "    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
        "    if isinstance(ids, list) and len(ids) >= 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
    ),
    (
        "papers: an id of no text is matched",
        "    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
        "    if isinstance(ids, list) and len(ids) == 1 and PMID.match(ids[0]):",
    ),
    (
        "papers: an id of any shape is asked",
        "    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):",
        "    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str):",
    ),
    (
        "papers: Europe PMC is never asked for a DOI",
        '    query = urllib.parse.quote(\'DOI:"%s"\' % doi, safe="")\n',
        '    return found\n    query = urllib.parse.quote(\'DOI:"%s"\' % doi, safe="")\n',
    ),
    (
        "papers: a result that is no list is indexed",
        "    hit = hits[0] if isinstance(hits, list) and hits and isinstance(hits[0], dict) else {}",
        "    hit = hits[0] if hits and isinstance(hits[0], dict) else {}",
    ),
    (
        "papers: an empty result is indexed",
        "    hit = hits[0] if isinstance(hits, list) and hits and isinstance(hits[0], dict) else {}",
        "    hit = hits[0] if isinstance(hits, list) and isinstance(hits[0], dict) else {}",
    ),
    (
        "papers: a hit that is no record is read",
        "    hit = hits[0] if isinstance(hits, list) and hits and isinstance(hits[0], dict) else {}",
        "    hit = hits[0] if isinstance(hits, list) and hits else {}",
    ),
    (
        "papers: a record of another DOI is taken",
        '    if not isinstance(hit.get("doi"), str) or hit["doi"].lower() != doi.lower():',
        '    if not isinstance(hit.get("doi"), str):',
    ),
    (
        "papers: a record's DOI of no text is compared",
        '    if not isinstance(hit.get("doi"), str) or hit["doi"].lower() != doi.lower():',
        '    if hit.get("doi") is None or hit["doi"].lower() != doi.lower():',
    ),
    (
        "papers: a record's DOI must be in the asked case",
        '    if not isinstance(hit.get("doi"), str) or hit["doi"].lower() != doi.lower():',
        '    if not isinstance(hit.get("doi"), str) or hit["doi"] != doi:',
    ),
    (
        "papers: the whole record is printed",
        "    text = record_text(hit, step.end)\n    return (",
        "    text = json.dumps(hit)\n    return (",
    ),
    # ---- pmc
    (
        "papers: an article without its body is taken",
        '    if code == EXIT_READ and b"<body" in seen[0]:',
        "    if code == EXIT_READ:",
    ),
    (
        "papers: a PMC answer not read is looked into",
        '    if code == EXIT_READ and b"<body" in seen[0]:',
        '    if b"<body" in seen[0]:',
    ),
    (
        "papers: the bytes of a page are not kept",
        "        if seen is not None:\n            seen.append(raw)\n",
        "",
    ),
    (
        "papers: Europe PMC's text not taken",
        '    code, line, text = step(EPMC + "%s/fullTextXML" % pmcid)\n    if code == EXIT_READ:',
        '    code, line, text = step(EPMC + "%s/fullTextXML" % pmcid)\n    if False:',
    ),
    (
        "papers: the line does not name the PMCID",
        '    code, line, text = step(EPMC + "%s/fullTextXML" % pmcid)\n    if code == EXIT_READ:\n        return code, line + " pmcid " + pmcid, text',
        '    code, line, text = step(EPMC + "%s/fullTextXML" % pmcid)\n    if code == EXIT_READ:\n        return code, line, text',
    ),
    (
        "papers: no open text is its status",
        '    if line.endswith(" status 404"):\n        return no_record(line, "no open text")\n',
        "",
    ),
    (
        "papers: every fault is no open text",
        '    if line.endswith(" status 404"):\n        return no_record(line, "no open text")\n',
        '    return no_record(line, "no open text")\n',
    ),
    # ---- title
    (
        "papers: the title is not fitted to the gate",
        "    while len(urllib.parse.quote(",
        "    while False and len(urllib.parse.quote(",
    ),
    (
        "papers: the title room one short",
        '    room = step.gate.MAX_AFTER_HOST - (len(base) - len("https://www.ebi.ac.uk"))',
        '    room = step.gate.MAX_AFTER_HOST - 1 - (len(base) - len("https://www.ebi.ac.uk"))',
    ),
    (
        "papers: a title that fits exactly is cut",
        '" ".join(kept), safe="")) > room:',
        '" ".join(kept), safe="")) >= room:',
    ),
    (
        "papers: an empty title is asked",
        '    if not kept:\n        return EXIT_REFUSED, "refused: title form", ""\n',
        "",
    ),
    (
        "papers: a title search not reached is read as one",
        '    code, line, text = step(base + urllib.parse.quote("TITLE:(%s)" % " ".join(kept), safe=""))\n    if code != EXIT_READ:\n        return code, line, text\n',
        '    code, line, text = step(base + urllib.parse.quote("TITLE:(%s)" % " ".join(kept), safe=""))\n',
    ),
    (
        "papers: every hit is a candidate",
        "    for hit in (hits if isinstance(hits, list) else [])[:CANDIDATES]:",
        "    for hit in hits if isinstance(hits, list) else []:",
    ),
    (
        "papers: a result that is no list is walked",
        "    for hit in (hits if isinstance(hits, list) else [])[:CANDIDATES]:",
        "    for hit in (hits or [])[:CANDIDATES]:",
    ),
    (
        "papers: a candidate that is no record is read",
        "        if isinstance(hit, dict):\n            keys",
        "        if hit is not None:\n            keys",
    ),
    ("papers: no candidate is read", "    if not rows:\n        return no_record(line)\n", ""),
    (
        "papers: an empty value of a candidate is left empty",
        '            rows.append(" | ".join(words(hit.get(key), step.end) or "-" for key in keys))',
        '            rows.append(" | ".join(words(hit.get(key), step.end) for key in keys))',
    ),
    (
        "papers: a title search names the first host only for time",
        '    first = "www.ebi.ac.uk" if name == "title" else "eutils.ncbi.nlm.nih.gov"',
        '    first = "eutils.ncbi.nlm.nih.gov"',
    ),
    # ---- polite under load
    (
        "papers: no request is spaced",
        "            if host in SPACING:\n                gap",
        "            if False:\n                gap",
    ),
    (
        "papers: the spacing forgets the last request",
        "                self.last[host] = time.monotonic()\n",
        "",
    ),
    (
        "papers: the spacing is not added",
        "                gap = self.last.get(host, -SPACING[host]) + SPACING[host] - time.monotonic()",
        "                gap = self.last.get(host, -SPACING[host]) - time.monotonic()",
    ),
    (
        "papers: the first request of a run is held back",
        "                gap = self.last.get(host, -SPACING[host]) + SPACING[host] - time.monotonic()",
        "                gap = self.last.get(host, 0) + SPACING[host] - time.monotonic()",
    ),
    (
        "papers: a short gap is not waited",
        "                if gap > 0:\n                    nap(",
        "                if gap > 0.5:\n                    nap(",
    ),
    (
        "papers: a spacing wait passes the deadline",
        "                    nap(min(gap, in_time(end)))",
        "                    nap(gap)",
    ),
    (
        "papers: NCBI's spacing too short",
        '{"eutils.ncbi.nlm.nih.gov": 0.34,',
        '{"eutils.ncbi.nlm.nih.gov": 0.3,',
    ),
    ("papers: Europe PMC's spacing dropped", '"www.ebi.ac.uk": 0.12}', '"www.ebi.ac.uk": 0.0}'),
    (
        "papers: a busy answer of any host is waited out",
        "            if host not in SPACING or answer[0] not in BUSY:",
        "            if answer[0] not in BUSY:",
    ),
    (
        "papers: a busy answer is never waited out",
        "            if host not in SPACING or answer[0] not in BUSY:",
        "            if host not in SPACING or answer[0] in BUSY:",
    ),
    ("papers: a 429 is not busy", "BUSY = (429, 503)", "BUSY = (503,)"),
    ("papers: a 503 is not busy", "BUSY = (429, 503)", "BUSY = (429,)"),
    ("papers: a 504 is busy", "BUSY = (429, 503)", "BUSY = (429, 503, 504)"),
    (
        "papers: a wait may leave less than the reserve",
        "            if wait is None or in_time(end) - wait < RESERVE:",
        "            if wait is None:",
    ),
    (
        "papers: a wait that leaves just the reserve is not waited",
        "            if wait is None or in_time(end) - wait < RESERVE:",
        "            if wait is None or in_time(end) - wait <= RESERVE:",
    ),
    (
        "papers: the waits are not counted",
        "            self.waits, self.waited = self.waits + 1, self.waited + wait\n",
        "",
    ),
    (
        "papers: the waited seconds are not counted",
        "            self.waits, self.waited = self.waits + 1, self.waited + wait\n",
        "            self.waits = self.waits + 1\n",
    ),
    ("papers: a busy answer is asked again at once", "            nap(wait)\n", ""),
    (
        "papers: one wait more than the tries",
        "        if self.waits >= BUSY_TRIES:",
        "        if self.waits > BUSY_TRIES:",
    ),
    (
        "papers: the waits do not grow",
        "        wait = BUSY_FIRST * 2**self.waits * (0.5 + jitter())",
        "        wait = BUSY_FIRST * (0.5 + jitter())",
    ),
    (
        "papers: the waits are not spread",
        "        wait = BUSY_FIRST * 2**self.waits * (0.5 + jitter())",
        "        wait = BUSY_FIRST * 2**self.waits",
    ),
    (
        "papers: the waits are spread only upward",
        "        wait = BUSY_FIRST * 2**self.waits * (0.5 + jitter())",
        "        wait = BUSY_FIRST * 2**self.waits * (1 + jitter())",
    ),
    (
        "papers: an answer without headers is a fault",
        '        after = str((headers or {}).get("Retry-After") or "").strip()',
        '        after = str(headers.get("Retry-After") or "").strip()',
    ),
    (
        "papers: a Retry-After is not trimmed",
        '        after = str((headers or {}).get("Retry-After") or "").strip()',
        '        after = str((headers or {}).get("Retry-After") or "")',
    ),
    (
        "papers: a record without the DOI is taken",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        "        if found[0] == EXIT_READ:",
    ),
    (
        "papers: the DOI check is a prefix",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        '        if re.search(r"^DOI: %s" % re.escape(doi), found[2], re.M | re.I):',
    ),
    (
        "papers: the DOI line anywhere in a line",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        '        if re.search(r"DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
    ),
    (
        "papers: the record's DOI must be in the asked case",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M):',
    ),
    (
        "papers: the DOI is matched as a pattern",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        '        if re.search(r"^DOI: %s[ \\t]*$" % doi, found[2], re.M | re.I):',
    ),
    (
        "papers: the DOI line only at the start",
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.M | re.I):',
        '        if re.search(r"^DOI: %s[ \\t]*$" % re.escape(doi), found[2], re.I):',
    ),
    (
        "papers: a Europe PMC search not reached is read as one",
        "    code, line, text = step(europe)\n    if code != EXIT_READ:\n        return code, line, text\n",
        "    code, line, text = step(europe)\n",
    ),
    (
        "papers: a DOI the gate would cut is asked",
        '    if not fits(europe, step.gate):  # the longer of the two addresses\n        return EXIT_REFUSED, "refused: doi form", ""\n',
        "",
    ),
    (
        "papers: an address one longer than the gate reads fits",
        '    return len(path) - len(path.split("/", 1)[0]) <= gate.MAX_AFTER_HOST',
        '    return len(path) - len(path.split("/", 1)[0]) <= gate.MAX_AFTER_HOST + 1',
    ),
    (
        "papers: a refusal of the PubMed step is dropped",
        "    code, line, text = step(search)\n    if code == EXIT_REFUSED:\n        return code, line, text\n",
        "    code, line, text = step(search)\n",
    ),
    (
        "papers: a Retry-After of another form is passed over",
        '        if after and not re.match(r"[0-9]+\\Z", after):  # a date: none is waited for\n            return None\n',
        "",
    ),
    (
        "papers: a Retry-After with a tail",
        '        if after and not re.match(r"[0-9]+\\Z", after):',
        '        if after and not re.match(r"[0-9]+", after):',
    ),
    (
        "papers: an empty Retry-After ends the waits",
        '        if after and not re.match(r"[0-9]+\\Z", after):',
        '        if not re.match(r"[0-9]{1,3}\\Z", after):',
    ),
    (
        "papers: a Retry-After is never kept to",
        "        if after:\n            wait = max(wait, float(after))\n",
        "",
    ),
    (
        "papers: a Retry-After shorter than the wait is kept to",
        "            wait = max(wait, float(after))",
        "            wait = float(after)",
    ),
    (
        "papers: the waiting allowed is not kept to",
        "        return wait if self.waited + wait <= BUSY_WAIT else None",
        "        return wait",
    ),
    (
        "papers: just the waiting allowed is not waited",
        "        return wait if self.waited + wait <= BUSY_WAIT else None",
        "        return wait if self.waited + wait < BUSY_WAIT else None",
    ),
    (
        "papers: a busy service still busy is its status",
        '        if status in BUSY and host in SPACING:  # still busy after the waits `pace` allows\n            return EXIT_NOT_REACHED, "not reached: %s busy" % host, ""\n',
        "",
    ),
    (
        "papers: a busy answer of any host is busy",
        "        if status in BUSY and host in SPACING:  # still busy",
        "        if status in BUSY:  # still busy",
    ),
    ("papers: the waiting allowed is longer", "BUSY_WAIT = 20  #", "BUSY_WAIT = 30  #"),
    ("papers: the tries are more", "BUSY_TRIES = 4  #", "BUSY_TRIES = 5  #"),
    ("papers: the reserve is shorter", "RESERVE = 10  #", "RESERVE = 5  #"),
    ("papers: the first wait is shorter", "BUSY_FIRST = 1.0  #", "BUSY_FIRST = 0.5  #"),
    ("papers: the help names no form", "        epilog=forms,\n", ""),
]


PDF_INVERSIONS = [
    (
        "pdf: a number of any length is worked out",
        "    if len(token) > MAX_DIGITS:\n        return 0\n",
        "",
    ),
    (
        "pdf: a number one digit shorter is dropped",
        "    if len(token) > MAX_DIGITS:",
        "    if len(token) >= MAX_DIGITS:",
    ),
    (
        "pdf: a coded byte in a name is left",
        '    if b"#" in raw:',
        "    if False:",
    ),
    (
        "pdf: an odd hex string loses its last digit",
        '(digits + b"0" if len(digits) % 2 else digits)',
        "(digits[:-1] if len(digits) % 2 else digits)",
    ),
    (
        "pdf: white space in a hex string is kept",
        "    digits = token[1:-1].translate(None, _WS)",
        "    digits = token[1:-1]",
    ),
    (
        "pdf: a string never closed is a fault",
        "            out += view[at:]\n            return bytes(out), size",
        '            raise Malformed("open")',
    ),
    (
        "pdf: a bracket inside a string ends it",
        '            depth += 1\n            out += b"("',
        '            out += b"("',
    ),
    (
        "pdf: a string ends at its first closing bracket",
        "            if not depth:\n                return bytes(out), at",
        "            if True:\n                return bytes(out), at",
    ),
    (
        "pdf: a backslash at the very end is read past it",
        "        elif at < size:\n            after = data[at]",
        "        elif True:\n            after = data[at]",
    ),
    (
        "pdf: escapes are not read",
        "            if after in _ESCAPES:",
        "            if False:",
    ),
    (
        "pdf: an octal escape takes four digits",
        "while stop < min(at + 3, size)",
        "while stop < min(at + 4, size)",
    ),
    (
        "pdf: an octal escape takes two digits",
        "while stop < min(at + 3, size)",
        "while stop < min(at + 2, size)",
    ),
    (
        "pdf: an octal escape runs past the end",
        "while stop < min(at + 3, size) and",
        "while stop < at + 3 and",
    ),
    (
        "pdf: an octal escape above 255 is a fault",
        "int(data[at:stop], 8) & 255",
        "int(data[at:stop], 8)",
    ),
    (
        "pdf: a broken line in a string keeps its line feed",
        'at += 2 if data[at + 1 : at + 2] == b"\\n" else 1',
        "at += 1",
    ),
    (
        "pdf: a line feed after a backslash is kept",
        "            elif after == 0x0A:\n                at += 1",
        "            elif after == 0x0A:\n                pass",
    ),
    (
        "pdf: nothing where an object should be is a loop or a fault of another kind",
        '        if found is None:\n            raise Unparsed("no object", pos, count)',
        "        if found is None:\n            return None, pos, 1",
    ),
    (
        "pdf: a comment is an object",
        '        if kind == "comment":\n            continue\n        if kind == "open":',
        '        if kind == "open":',
    ),
    (
        "pdf: nesting without a limit",
        "            if len(open_) >= MAX_DEPTH:",
        "            if False:",
    ),
    (
        "pdf: nesting one level less",
        "            if len(open_) >= MAX_DEPTH:",
        "            if len(open_) >= MAX_DEPTH - 1:",
    ),
    (
        "pdf: a closing bracket with nothing open is taken",
        "            if not open_ or (token",
        "            if (token",
    ),
    (
        "pdf: a list closed as a dict is taken",
        '            if not open_ or (token == b">>") != (kinds[-1] == b"<<"):',
        "            if not open_:",
    ),
    (
        "pdf: a dict key that is no name is kept",
        "zip(keys, items[1::2]) if isinstance(k, Name)}",
        "zip(keys, items[1::2])}",
    ),
    (
        "pdf: a reference needs no two whole numbers",
        'if token == b"R" and len(top) > 1 and type(top[-2]) is int and type(top[-1]) is int:',
        'if token == b"R" and len(top) > 1:',
    ),
    (
        "pdf: R with one value before it is a reference",
        'if token == b"R" and len(top) > 1 and',
        'if token == b"R" and len(top) > 0 and',
    ),
    (
        "pdf: a reference is left as two numbers",
        "                top[-2:] = [Ref(top[-2])]\n                continue",
        "                continue",
    ),
    (
        "pdf: a bare word is an object",
        '        else:\n            raise Unparsed("not an object", pos, count)',
        "        else:\n            value = None",
    ),
    (
        "pdf: values of one object without a limit",
        '        if count > MAX_ITEMS:\n            raise Unparsed("too many values", pos, count)\n',
        "",
    ),
    (
        "pdf: one value fewer in an object",
        "        if count > MAX_ITEMS:",
        "        if count >= MAX_ITEMS:",
    ),
    (
        "pdf: a glyph's suffix is part of its name",
        '    label, _dot, form = label.partition(".")',
        '    form = ""',
    ),
    (
        "pdf: any one character is its own glyph",
        "    if len(label) == 1 and label.isascii() and label.isalpha():",
        "    if len(label) == 1:",
    ),
    (
        "pdf: a coded glyph outside Unicode is a fault",
        'return chr(code) if code < 0x110000 and not 0xD800 <= code < 0xE000 else ""',
        "return chr(code)",
    ),
    (
        "pdf: a coded glyph may be half a pair",
        'return chr(code) if code < 0x110000 and not 0xD800 <= code < 0xE000 else ""',
        'return chr(code) if code < 0x110000 else ""',
    ),
    (
        "pdf: an unknown letter with an accent is a fault",
        '    except KeyError:\n        pass\n    return ""',
        '    except ZeroDivisionError:\n        pass\n    return ""',
    ),
    (
        "pdf: a Greek name in any case",
        "if label.lower() in _GREEK and label[1:].islower():",
        "if label.lower() in _GREEK:",
    ),
    (
        "pdf: Greek names are not read",
        "if label.lower() in _GREEK and label[1:].islower():",
        "if False:",
    ),
    (
        "pdf: a code below every range is read from the last",
        "        if at < 0:\n            return None\n        low, high, base",
        "        low, high, base",
    ),
    (
        "pdf: a range has no end",
        "        if code > high or not base:",
        "        if not base:",
    ),
    (
        "pdf: a range without characters is a fault",
        "        if code > high or not base:",
        "        if code > high:",
    ),
    (
        "pdf: a range may leave Unicode",
        'return base[:-1] + chr(last) if last < 0x110000 and not 0xD800 <= last < 0xE000 else ""',
        "return base[:-1] + chr(last)",
    ),
    (
        "pdf: a range adds nothing to its first character",
        "        last = ord(base[-1]) + code - low",
        "        last = ord(base[-1])",
    ),
    (
        "pdf: two-byte codes are read as one byte each",
        "        codes = data if self.size == 1 else",
        "        codes = data if True else",
    ),
    (
        "pdf: one-byte codes are read in pairs",
        "        codes = data if self.size == 1 else",
        "        codes = data if False else",
    ),
    (
        "pdf: a last byte alone is a fault",
        "        pairs = range(0, len(data) - 1, 2)",
        "        pairs = range(0, len(data), 2)",
    ),
    (
        "pdf: the ranges of a table are not asked",
        "            if shown is None and self.los:\n                shown = self.ranged(code)\n",
        "",
    ),
    (
        "pdf: the font's encoding is not asked",
        "                shown = table.get(code) if table is not None else None",
        "                shown = None",
    ),
    (
        "pdf: a code without a character is not counted",
        "                    missed += 1\n",
        "",
    ),
    (
        "pdf: widths are not added",
        "            width += widths.get(code, usual)",
        "            width += usual",
    ),
    (
        "pdf: spaces are not counted",
        '        spaces = data.count(b" ") if self.size == 1 else 0',
        "        spaces = 0",
    ),
    (
        "pdf: a table entry of one byte is dropped",
        "    if len(data) == 1:\n        return chr(data[0])\n",
        "",
    ),
    (
        "pdf: objects without a limit",
        "            if len(self.where) >= MAX_OBJECTS:\n                self.whole = False\n                break\n",
        "",
    ),
    (
        "pdf: the cut at the objects' limit is silent",
        "            if len(self.where) >= MAX_OBJECTS:\n                self.whole = False\n",
        "            if len(self.where) >= MAX_OBJECTS:\n",
    ),
    (
        "pdf: the first object of a number is the one",
        "            self.where[int(found.group(1))] = found.end()",
        "            self.where.setdefault(int(found.group(1)), found.end())",
    ),
    (
        "pdf: packed objects are not looked for",
        "        for found in _PACKED.finditer(raw):",
        "        for found in []:",
    ),
    (
        "pdf: an offset before every object is in the last",
        "        return self.owner.get(self.starts[at]) if at >= 0 else None",
        "        return self.owner.get(self.starts[at])",
    ),
    (
        "pdf: any stream is taken for packed objects",
        '            if entry.get("Type") != "ObjStm":\n                return\n',
        "",
    ),
    (
        "pdf: an object is read again each time",
        "        if num in self.cache:\n            return self.cache[num]\n",
        "",
    ),
    (
        "pdf: the clock is not asked at an object",
        "            return self.cache[num]\n        self.tick()\n",
        "            return self.cache[num]\n",
    ),
    (
        "pdf: a packed object comes before one written whole",
        "        if num in self.where:\n            found = self.read((None, self.where[num]), self.raw, self.where[num])\n        elif num in self.packed:\n            pack, start = self.packed[num]\n            found = self.read((pack, start), self.packs[pack], start)\n",
        "        if num in self.packed:\n            pack, start = self.packed[num]\n            found = self.read((pack, start), self.packs[pack], start)\n        elif num in self.where:\n            found = self.read((None, self.where[num]), self.raw, self.where[num])\n",
    ),
    (
        "pdf: a broken object is a fault",
        "        except FAULTS as fault:\n            self.broken.add(place)",
        "        except ZeroDivisionError as fault:\n            self.broken.add(place)",
    ),
    (
        "pdf: what is kept of objects has no bound",
        "        if self.cached > MAX_CACHED:  # a bound on what is kept, not on what is read\n            self.cache.clear()\n            self.cached = count\n",
        "",
    ),
    (
        "pdf: the clock is not asked at a stream",
        '            raise Malformed("no stream")\n        self.tick()\n',
        '            raise Malformed("no stream")\n',
    ),
    (
        "pdf: a stream kept in another file is read from this one",
        '        if "F" in entry:  # the bytes lie in another file: never opened\n            raise Malformed("a stream kept outside the file")\n',
        "",
    ),
    (
        "pdf: a stream's length is believed as written",
        "        if type(length) is int and 0 <= length <= len(raw) and _END.match(raw, start + length):",
        "        if type(length) is int and 0 <= length <= len(raw):",
    ),
    (
        "pdf: a stream's length is never believed",
        "        if type(length) is int and 0 <= length <= len(raw) and _END.match(raw, start + length):",
        "        if False:",
    ),
    (
        "pdf: a stream without its end is not read",
        "        data = raw[start:stop] if stop >= 0 else raw[start:]",
        '        data = raw[start:stop] if stop >= 0 else b""',
    ),
    (
        "pdf: any packing is taken for the one undone",
        '            if kind not in ("FlateDecode", "Fl") or not plain:',
        "            if not plain:",
    ),
    (
        "pdf: the short name of the packing is not known",
        '            if kind not in ("FlateDecode", "Fl") or not plain:',
        '            if kind != "FlateDecode" or not plain:',
    ),
    (
        "pdf: a predictor is passed over in silence",
        '            if kind not in ("FlateDecode", "Fl") or not plain:',
        '            if kind not in ("FlateDecode", "Fl"):',
    ),
    (
        "pdf: a part packed another way is passed over in silence",
        '                self.whole = False\n                raise Malformed("packed in a way that is not undone here")',
        '                raise Malformed("packed in a way that is not undone here")',
    ),
    (
        "pdf: one part unpacks without its own cap",
        "        room = min(MAX_STREAM, MAX_INFLATED - self.inflated)",
        "        room = MAX_INFLATED - self.inflated",
    ),
    (
        "pdf: all parts unpack without the run's cap",
        "        room = min(MAX_STREAM, MAX_INFLATED - self.inflated)",
        "        room = MAX_STREAM",
    ),
    (
        "pdf: unpacking has no cap at all",
        "            out = packer.decompress(data, room)",
        "            out = packer.decompress(data)",
    ),
    (
        "pdf: a spent budget is silent",
        '        if room <= 0:\n            self.whole = False\n            return b""',
        '        if room <= 0:\n            return b""',
    ),
    (
        "pdf: a spent budget unpacks everything",
        '        if room <= 0:\n            self.whole = False\n            return b""\n',
        "",
    ),
    (
        "pdf: bytes that do not unpack are silent",
        "        except zlib.error:\n            self.whole = False\n            raise",
        "        except zlib.error:\n            raise",
    ),
    (
        "pdf: a part cut at its cap is silent",
        "        if packer.unconsumed_tail or not packer.eof:",
        "        if len(out) < room and not packer.eof:",
    ),
    (
        "pdf: what is unpacked is not counted",
        "        self.inflated += len(out)\n",
        "",
    ),
    (
        "pdf: a font is built again each time",
        "        if key in self.fonts:\n            return self.fonts[key][0]\n",
        "",
    ),
    (
        "pdf: a broken font is a fault",
        "        with contextlib.suppress(FAULTS):  # a broken font is read as far as it was built",
        "        with contextlib.suppress(ZeroDivisionError):",
    ),
    (
        "pdf: fonts are kept without a bound",
        "        if len(self.fonts) >= MAX_FONTS:\n            self.fonts.clear()\n",
        "",
    ),
    (
        "pdf: the entries kept for fonts have no budget",
        "        if self.codes + count > MAX_CODES:\n            self.whole = False\n            return False\n",
        "",
    ),
    (
        "pdf: a spent font budget is silent",
        "        if self.codes + count > MAX_CODES:\n            self.whole = False\n",
        "        if self.codes + count > MAX_CODES:\n",
    ),
    (
        "pdf: one entry fewer is kept for fonts",
        "        if self.codes + count > MAX_CODES:",
        "        if self.codes + count >= MAX_CODES:",
    ),
    (
        "pdf: entries kept for fonts are not counted",
        "        self.codes += count\n        return True",
        "        return True",
    ),
    (
        "pdf: a wide font is read as a simple one",
        '        wide = entry.get("Subtype") == "Type0"',
        "        wide = False",
    ),
    (
        "pdf: a wide font has an encoding of one byte",
        "            font.size, font.table, font.width = 2, None, 1000",
        "            font.size, font.table, font.width = 2, _WINDOWS, 1000",
    ),
    (
        "pdf: a wide font's usual width is not read",
        '            font.width = self.get(below.get("DW", 1000)) + 0\n',
        "",
    ),
    (
        "pdf: a wide font's widths are not read",
        '            self.wide_widths(font, self.get(below.get("W")))\n',
        "",
    ),
    (
        "pdf: a simple font's encoding is not read",
        '                self.encoding(font, self.get(entry.get("Encoding")), base)',
        "                font.table = base",
    ),
    (
        "pdf: a simple font's widths start at code 0",
        '        font.first = self.get(entry.get("FirstChar", 0))',
        "        font.first = 0",
    ),
    (
        "pdf: a simple font's widths are kept outside the budget",
        "        if isinstance(widths, list) and self.keep(len(widths)):",
        "        if isinstance(widths, list):",
    ),
    (
        "pdf: a font's table to Unicode is not read",
        '        if isinstance(entry.get("ToUnicode"), Ref):',
        "        if False:",
    ),
    (
        "pdf: a wide font is never of one-byte codes",
        "            if wide and sizes == {1}:",
        "            if False:",
    ),
    (
        "pdf: a simple font follows its table's code size",
        "            if wide and sizes == {1}:\n                font.size = 1",
        "            if sizes == {2}:\n                font.size = 2\n            if wide and sizes == {1}:\n                font.size = 1",
    ),
    (
        "pdf: a named encoding is not read",
        "        named = entry if isinstance(entry, Name) else None",
        "        named = None",
    ),
    (
        "pdf: a base encoding is not read",
        '            named = self.get(entry.get("BaseEncoding"))',
        "            named = None",
    ),
    (
        "pdf: named characters are kept outside the budget",
        "            if isinstance(changes, list) and self.keep(256 + len(changes)):",
        "            if isinstance(changes, list):",
    ),
    (
        "pdf: a list of named characters is counted as 256 whatever its length",
        "            if isinstance(changes, list) and self.keep(256 + len(changes)):",
        "            if isinstance(changes, list) and self.keep(256):",
    ),
    (
        "pdf: named characters change the table every font shares",
        "                font.table, code = dict(base), 0",
        "                font.table, code = base, 0",
    ),
    (
        "pdf: named characters all land on one code",
        'or ("" if item[:1] == "." else None)\n                        code += 1',
        'or ("" if item[:1] == "." else None)',
    ),
    (
        "pdf: a code among the names is not read",
        "                    elif type(item) is int:\n                        code = item",
        "                    elif type(item) is int:\n                        pass",
    ),
    (
        "pdf: a wide font's listed widths are kept outside the budget",
        "                if not self.keep(len(second)):\n                    return\n",
        "",
    ),
    (
        "pdf: a wide font's listed widths start one code late",
        "                    font.widths[first + step] = width + 0",
        "                    font.widths[first + step + 1] = width + 0",
    ),
    (
        "pdf: a run of one width is kept whole",
        "                last = min(second, first + 255)  # a long run of one width: its first codes",
        "                last = second",
    ),
    (
        "pdf: a run of one width is kept outside the budget",
        "                if not self.keep(max(0, last - first + 1)):\n                    return\n",
        "",
    ),
    (
        "pdf: a run of one width ends one code early",
        "                for code in range(first, last + 1):",
        "                for code in range(first, last):",
    ),
    (
        "pdf: a string in a table is read as entries",
        '            elif kind == "string":\n                _text, pos = literal(data, pos)\n            elif kind == "open" and mode',
        '            elif kind == "open" and mode',
    ),
    (
        "pdf: entries outside a begin and its end are read",
        '                mode = token[5:] if token[:5] == b"begin" else None',
        '                mode = token[5:] if token[:5] == b"begin" else mode',
    ),
    (
        "pdf: a listed range is not read",
        '            elif kind == "open" and mode == b"bfrange" and len(held) == 2:\n                listed = []',
        "            elif False:\n                listed = []",
    ),
    (
        "pdf: the code sizes of a table are not read",
        '                if mode == b"codespacerange":\n                    sizes.add(len(value))',
        '                if mode == b"codespacerange":\n                    pass',
    ),
    (
        "pdf: single entries of a table are outside the budget",
        "                    if not self.keep():\n                        break\n                    font.chars[",
        "                    font.chars[",
    ),
    (
        "pdf: ranges of a table are outside the budget",
        "                    if not self.keep():\n                        break\n                    low, high",
        "                    low, high",
    ),
    (
        "pdf: a listed range is longer than it says",
        "                listed = listed[: max(0, high - low + 1)]\n",
        "",
    ),
    (
        "pdf: a listed range is outside the budget",
        "                if not self.keep(len(listed)):\n                    break\n",
        "",
    ),
    (
        "pdf: a listed range starts one code late",
        "                    font.chars[low + step] = _utf16(value)",
        "                    font.chars[low + step + 1] = _utf16(value)",
    ),
    (
        "pdf: the ranges are not sorted",
        "        font.ranges.sort(key=lambda entry: entry[0])\n",
        "",
    ),
    (
        "pdf: only a page's own resources count",
        '            node = self.get(node.get("Parent"))',
        "            node = None",
    ),
    (
        "pdf: the resources above come before a page's own",
        '            found = self.get(node.get("Resources"))\n            if isinstance(found, dict):\n                return found\n            node = self.get(node.get("Parent"))',
        '            above = self.get(node.get("Parent"))\n            found = self.resources(above) if isinstance(above, dict) and not isinstance(above.get("Parent"), Ref) else None\n            found = found or self.get(node.get("Resources"))\n            if isinstance(found, dict):\n                return found\n            node = above',
    ),
    (
        "pdf: the first root named is the root",
        "        top = self.one(int(root[-1])) if root else None",
        "        top = self.one(int(root[0])) if root else None",
    ),
    (
        "pdf: a node of the tree is walked each time it is named",
        "                if ref.num in seen:\n                    continue\n                seen.add(ref.num)",
        "                seen.add(ref.num)",
    ),
    (
        "pdf: the kids are walked last to first",
        "                todo.extend(reversed(kids))",
        "                todo.extend(kids)",
    ),
    (
        "pdf: pages without a limit",
        "            if len(pages) >= MAX_PAGES or len(todo) > MAX_OBJECTS:",
        "            if len(todo) > MAX_OBJECTS:",
    ),
    (
        "pdf: the cut at the pages' limit is silent",
        "                self.whole = self.whole and not todo\n                break\n        if pages:",
        "                break\n        if pages:",
    ),
    (
        "pdf: a file without its tree is called whole",
        "        if pages:\n            return pages\n        self.whole = False\n",
        "        if pages:\n            return pages\n",
    ),
    (
        "pdf: a file without its tree has no pages",
        "        for found in _PAGE.finditer(self.raw):\n            yield self.enclosing(found.start())",
        "        for found in []:\n            yield self.enclosing(found.start())",
    ),
    (
        "pdf: packed pages of a file without its tree are not found",
        "            for found in _PAGE.finditer(self.packs[pack]):",
        "            for found in []:",
    ),
    (
        "pdf: a page found twice is read twice",
        "            node = self.one(num) if num not in seen else None",
        "            node = self.one(num)",
    ),
    (
        "pdf: anything that names the page type is a page",
        '            if isinstance(node, dict) and node.get("Type") == "Page":',
        "            if isinstance(node, dict):",
    ),
    (
        "pdf: pages of a file without its tree have no limit",
        "                if len(pages) >= MAX_PAGES:\n                    break\n        return pages",
        "        return pages",
    ),
    (
        "pdf: only one content stream of a page is read",
        '        if not isinstance(listed, list):\n            listed = [page.get("Contents")]',
        '        listed = [page.get("Contents")]',
    ),
    (
        "pdf: a broken content stream is a fault of the page",
        "            except FAULTS:\n                self.whole = self.whole and ref is None",
        "            except ZeroDivisionError:\n                self.whole = self.whole and ref is None",
    ),
    (
        "pdf: the streams of one page have no cap together",
        "            if size > MAX_STREAM:\n                self.whole = False\n                break\n",
        "",
    ),
    (
        "pdf: the cut of a page's streams is silent",
        "            if size > MAX_STREAM:\n                self.whole = False\n",
        "            if size > MAX_STREAM:\n",
    ),
    (
        "pdf: a page's streams are joined without a break",
        '        return b"\\n".join(parts)',
        '        return b"".join(parts)',
    ),
    (
        "pdf: values before a step have no cap",
        "                if operands > MAX_OPERANDS:  # no drawing step takes so many: dropped\n                    del stack[:], marks[:]\n                    continue\n",
        "",
    ),
    (
        "pdf: a closing bracket with nothing open is a fault",
        '                elif kind == "close" and marks:',
        '                elif kind == "close":',
    ),
    (
        "pdf: the clock is not asked among the steps",
        "            if not steps % TICK:  # at every TICK values too: one step may hold many\n                doc.tick()\n",
        "",
    ),
    (
        "pdf: the next-line steps stay on the line",
        "                        lx, ly, x = lx - lead * c, ly - lead * d, 0.0\n                    if font",
        "                        pass\n                    if font",
    ),
    (
        "pdf: text without a font is not shown",
        "                    if font is None:\n                        font = Font()\n",
        "",
    ),
    (
        "pdf: only the last string of a step is shown",
        '                    for item in stack[-1] if op == b"TJ" else stack[-1:]:',
        "                    for item in stack[-1:]:",
    ),
    (
        "pdf: a gap inside a step moves nothing",
        "                            x -= item / 1000.0 * size * th",
        "                            pass",
    ),
    (
        "pdf: a move along the line is not counted",
        "lx, ly, x = lx + along * a + up * c, ly",
        "lx, ly, x = lx + up * c, ly",
    ),
    (
        "pdf: a move across the lines is not counted",
        "ly + along * b + up * d, 0.0",
        "ly + along * b, 0.0",
    ),
    (
        "pdf: a move does not scale with the text",
        "ly + along * b + up * d, 0.0",
        "ly + along * b + up, 0.0",
    ),
    (
        "pdf: TD does not set the leading",
        '                    if op == b"TD":\n                        lead = -up\n',
        "",
    ),
    (
        "pdf: the text's matrix sets no scale",
        "                    turn, x = (a, b, c, d), 0.0",
        "                    turn, x = (1.0, 0.0, 0.0, 1.0), 0.0",
    ),
    (
        "pdf: the text's matrix sets no place",
        "                    a, b, c, d, lx, ly = (value + 0.0 for value in stack[-6:])",
        "                    a, b, c, d, _x, _y = (value + 0.0 for value in stack[-6:])",
    ),
    (
        "pdf: turned text has no scale",
        "        long, tall = math.hypot(ax, ay), math.hypot(cx, cy)",
        "        long, tall = abs(ax), abs(cy)",
    ),
    (
        "pdf: T* stays on the line",
        '                    lx, ly, x = lx - lead * c, ly - lead * d, 0.0\n                elif op == b"Tf"',
        '                    pass\n                elif op == b"Tf"',
    ),
    (
        "pdf: the font is not changed",
        "                    font, size = doc.font(resources, stack[-2]), stack[-1] + 0.0",
        "                    size = stack[-1] + 0.0",
    ),
    (
        "pdf: a new block of text keeps the old place",
        "                    a, b, c, d = turn = (1.0, 0.0, 0.0, 1.0)\n                    lx = ly = x = 0.0",
        "                    pass",
    ),
    (
        "pdf: character spacing is not read",
        "                    tc = stack[-1] + 0.0",
        "                    tc = 0.0",
    ),
    (
        "pdf: word spacing is not read",
        "                    tw = stack[-1] + 0.0",
        "                    tw = 0.0",
    ),
    (
        "pdf: the horizontal scale is not read",
        "                    th = stack[-1] / 100.0",
        "                    th = 1.0",
    ),
    (
        "pdf: TL sets no leading",
        '                elif op == b"TL":\n                    lead = stack[-1] + 0.0',
        '                elif op == b"TL":\n                    pass',
    ),
    (
        "pdf: the page's matrix moves nothing",
        "self.ctm = _turned([value + 0.0 for value in stack[-6:]], self.ctm)",
        "self.ctm = _turned([value + 0.0 for value in stack[-6:-2]] + [0, 0], self.ctm)",
    ),
    (
        "pdf: the page's matrix scales nothing",
        "self.ctm = _turned([value + 0.0 for value in stack[-6:]], self.ctm)",
        "self.ctm = _turned([1.0, 0.0, 0.0, 1.0] + stack[-2:], self.ctm)",
    ),
    (
        "pdf: the page's matrix is not saved",
        "                    if len(self.saved) < 64:\n                        self.saved.append((self.ctm, font, size, tc, tw, th, lead, rise))\n                    else:\n                        self.unsaved += 1",
        "                    pass",
    ),
    (
        "pdf: the page's saved states have no bound",
        "                    if len(self.saved) < 64:",
        "                    if True:",
    ),
    (
        "pdf: the page's saved states one more than their bound",
        "                    if len(self.saved) < 64:",
        "                    if len(self.saved) < 65:",
    ),
    (
        "pdf: the page's matrix is not restored",
        "                        self.ctm, font, size, tc, tw, th, lead, rise = self.saved.pop()",
        "                        _m, font, size, tc, tw, th, lead, rise = self.saved.pop()",
    ),
    (
        "pdf: a restore with nothing saved is a fault of another kind",
        "                    elif len(self.saved) > floor:  #",
        "                    elif True:  #",
    ),
    (
        "pdf: forms are not read",
        '                elif op == b"Do":',
        '                elif op == b"no form":',
    ),
    (
        "pdf: an image among the steps is read as steps",
        "                    pos = after.end() if after else len(data)",
        "                    pass",
    ),
    (
        "pdf: an image never ended is read as steps",
        "                    pos = after.end() if after else len(data)",
        "                    pos = after.end() if after else pos",
    ),
    (
        "pdf: a step with the wrong values is a fault of the page",
        "            except FAULTS:\n                pass\n            del stack[:], marks[:]",
        "            except ZeroDivisionError:\n                pass\n            del stack[:], marks[:]",
    ),
    (
        "pdf: the values of a step stay for the next",
        "            del stack[:], marks[:]\n            operands = 0",
        "            operands = 0",
    ),
    (
        "pdf: the count of values is never started again",
        "            del stack[:], marks[:]\n            operands = 0",
        "            del stack[:], marks[:]",
    ),
    (
        "pdf: a page's text has no cap",
        "            if self.length > MAX_TEXT:  # `text_of` says that the text was cut\n                break\n",
        "",
    ),
    (
        "pdf: codes shown are not counted",
        "        self.shown += count\n",
        "",
    ),
    (
        "pdf: codes without a character are not counted for the page",
        "        self.missed += missed\n",
        "",
    ),
    (
        "pdf: the first text of a page gets a break",
        "            if self.last is not None:  # an empty",
        '            if self.last is None:\n                self.out.append("(first)")\n            else:  # an empty',
    ),
    (
        "pdf: no line ever breaks",
        "        if abs(up) > 0.6 * high and not",
        "        if False and not",
    ),
    (
        "pdf: a raised figure breaks the line",
        "        if abs(up) > 0.6 * high and not",
        "        if abs(up) > 0.3 * high and not",
    ),
    (
        "pdf: a line a little lower does not break",
        "        if abs(up) > 0.6 * high and not",
        "        if abs(up) > 1.0 * high and not",
    ),
    (
        "pdf: only text that moves down breaks the line",
        "        if abs(up) > 0.6 * high and not",
        "        if -up > 0.6 * high and not",
    ),
    (
        "pdf: no gap is a space",
        "        elif along > 0.2 * wide or along < -high:",
        "        elif False:",
    ),
    (
        "pdf: a small gap is a space",
        "        elif along > 0.2 * wide or",
        "        elif along > 0.1 * wide or",
    ),
    (
        "pdf: a wider gap is no space",
        "        elif along > 0.2 * wide or",
        "        elif along > 0.3 * wide or",
    ),
    (
        "pdf: text set far back gets no space",
        " or along < -high:",
        ":",
    ),
    (
        "pdf: the text's length is not counted",
        "            self.length += len(text) + 1\n",
        "",
    ),
    (
        "pdf: character spacing moves nothing",
        "size) + count * tc + spaces * tw) * th",
        "size) + spaces * tw) * th",
    ),
    (
        "pdf: word spacing moves nothing",
        "size) + count * tc + spaces * tw) * th",
        "size) + count * tc) * th",
    ),
    (
        "pdf: the horizontal scale moves nothing",
        "size) + count * tc + spaces * tw) * th",
        "size) + count * tc + spaces * tw)",
    ),
    (
        "pdf: a shown string moves nothing",
        "        return move\n",
        "        return 0.0\n",
    ),
    (
        "pdf: the size of the text is not scaled",
        "wide, high = abs(size) * long or 1.0, abs(size) * tall or 1.0",
        "wide, high = abs(size) or 1.0, abs(size) or 1.0",
    ),
    (
        "pdf: any placed drawing is read as a form",
        '        if not isinstance(doc.get(ref), dict) or doc.get(ref).get("Subtype") != "Form":\n            return\n',
        "",
    ),
    (
        "pdf: forms nest without a limit",
        "        if depth >= MAX_FORMS:\n            doc.whole = False\n            return\n",
        "",
    ),
    (
        "pdf: the cut of nested forms is silent",
        "        if depth >= MAX_FORMS:\n            doc.whole = False\n",
        "        if depth >= MAX_FORMS:\n",
    ),
    (
        "pdf: forms nest one level less",
        "        if depth >= MAX_FORMS:",
        "        if depth >= MAX_FORMS - 1:",
    ),
    (
        "pdf: a form uses the page's resources, not its own",
        "own if isinstance(own, dict) else resources, depth + 1, state)",
        "resources, depth + 1, state)",
    ),
    (
        "pdf: a form without resources has none",
        "own if isinstance(own, dict) else resources, depth + 1, state)",
        "own if isinstance(own, dict) else {}, depth + 1, state)",
    ),
    (
        "pdf: forms do not count their depth",
        "else resources, depth + 1, state)",
        "else resources, depth, state)",
    ),
    (
        "pdf: a form's matrix stays for the page",
        "        self.ctm, self.unsaved = saved, unsaved",
        "        self.unsaved = unsaved",
    ),
    (
        "pdf: a locked file is read",
        "    if _LOCKED.search(raw):\n        raise Locked()\n",
        "",
    ),
    (
        "pdf: a broken page ends the run",
        "        except FAULTS:\n            doc.whole = False\n        joined",
        "        except ZeroDivisionError:\n            doc.whole = False\n        joined",
    ),
    (
        "pdf: a broken page is silent",
        "        except FAULTS:\n            doc.whole = False\n        joined",
        "        except FAULTS:\n            pass\n        joined",
    ),
    (
        "pdf: what is no character is kept",
        "text.translate(_CLEANED)",
        "text",
    ),
    (
        "pdf: white space is not folded",
        '        lines = (" ".join(line.split()) for line in joined.split("\\n"))',
        '        lines = (line for line in joined.split("\\n"))',
    ),
    (
        "pdf: empty lines are kept",
        '        texts.append("\\n".join(line for line in lines if line))',
        '        texts.append("\\n".join(line for line in lines))',
    ),
    (
        "pdf: the text of all pages has no cap",
        "        if length > MAX_TEXT:\n            doc.whole = False\n            break\n",
        "",
    ),
    (
        "pdf: the cut of the text is silent",
        "        if length > MAX_TEXT:\n            doc.whole = False\n            break\n",
        "        if length > MAX_TEXT:\n            break\n",
    ),
    (
        "pdf: fonts without a table are called whole",
        "    if missed * 2 > shown:\n        doc.whole = False\n",
        "",
    ),
    (
        "pdf: half the codes missed is not whole",
        "    if missed * 2 > shown:",
        "    if missed * 2 >= shown:",
    ),
    (
        "pdf: empty pages at the end are kept",
        "    while texts and not texts[-1]:\n        texts.pop()\n",
        "",
    ),
    (
        "pdf: no form feed between pages",
        '    text = "\\n\\f\\n".join(texts) if shows',
        '    text = "\\n".join(texts) if shows',
    ),
    (
        "pdf: the text is returned past its cap",
        "    return text[:MAX_TEXT], len(pages), doc.whole",
        "    return text, len(pages), doc.whole",
    ),
    (
        "pdf: the pages are not counted",
        "    return text[:MAX_TEXT], len(pages), doc.whole",
        "    return text[:MAX_TEXT], len(texts), doc.whole",
    ),
    (
        "pdf: a broken pack is a fault",
        "packed its newer form\n        except FAULTS:",
        "packed its newer form\n        except ZeroDivisionError:",
    ),
    (
        "pdf: packed objects do not count among the objects",
        "                if len(self.where) + len(self.packed) >= MAX_OBJECTS:\n                    self.whole = False\n                    break\n",
        "",
    ),
    (
        "pdf: the cut of packed objects is silent",
        "                if len(self.where) + len(self.packed) >= MAX_OBJECTS:\n                    self.whole = False\n",
        "                if len(self.where) + len(self.packed) >= MAX_OBJECTS:\n",
    ),
    (
        "pdf: a packed object's place is not from the first",
        "                self.packed[inner] = (num, first + offset)",
        "                self.packed[inner] = (num, offset)",
    ),
    (
        "pdf: a pack's bytes are not kept",
        "            self.packs[num] = data\n",
        "",
    ),
    (
        "pdf: a reference is not followed",
        "        return self.one(value.num) if isinstance(value, Ref) else value",
        "        return value",
    ),
    (
        "pdf: a length past the file is asked for",
        "        if type(length) is int and 0 <= length <= len(raw) and _END.match(raw, start + length):",
        "        if type(length) is int and 0 <= length and _END.match(raw, start + length):",
    ),
    (
        "pdf: a length before the file is asked for",
        "        if type(length) is int and 0 <= length <= len(raw) and _END.match(raw, start + length):",
        "        if type(length) is int and length <= len(raw) and _END.match(raw, start + length):",
    ),
    (
        "pdf: bytes used as they lie in the file are outside the budget",
        "        if not packed and not self.spend(len(data)):",
        "        if False:",
    ),
    (
        "pdf: the cut of a spent budget is silent",
        "            self.whole = False\n            self.inflated = MAX_INFLATED\n",
        "            self.inflated = MAX_INFLATED\n",
    ),
    (
        "pdf: what does not fit leaves the budget open",
        "            self.inflated = MAX_INFLATED\n            return False",
        "            return False",
    ),
    (
        "pdf: what is spent is not counted",
        "        self.inflated += size\n        self.values += values\n",
        "        self.values += values\n",
    ),
    (
        "pdf: the values parsed are not counted",
        "        self.inflated += size\n        self.values += values\n",
        "        self.inflated += size\n",
    ),
    (
        "pdf: the values parsed have no budget",
        " or self.values + values > MAX_VALUES:",
        ":",
    ),
    (
        "pdf: the values' budget is one larger",
        " or self.values + values > MAX_VALUES:",
        " or self.values + values > MAX_VALUES + 1:",
    ),
    (
        "pdf: an object's values are not counted",
        "        if not self.spend(pos - start, count):",
        "        if not self.spend(pos - start):",
    ),
    (
        "pdf: a stream dict is read past the run's budgets",
        "        found = self.read((None, start), raw, start)",
        "        found = parse(raw, start)",
    ),
    (
        "pdf: a string is built of parts",
        "    out, depth, at, size, view = bytearray(), 1, pos, len(data), memoryview(data)",
        "    out, depth, at, size, view = [], 1, pos, len(data), memoryview(data)",
    ),
    (
        "pdf: the codes of a string are all held at once",
        "else ((data[at] << 8) | data[at + 1] for at in pairs)",
        "else [(data[at] << 8) | data[at + 1] for at in pairs]",
    ),
    (
        "pdf: the codes counted are those read, not all",
        "        count = len(data) if self.size == 1 else len(pairs)",
        "        count = len(out)",
    ),
    (
        "pdf: the budget is one byte larger",
        "        if self.inflated + size > MAX_INFLATED or",
        "        if self.inflated + size > MAX_INFLATED + 1 or",
    ),
    (
        "pdf: an object's bytes are not weighed",
        "        if not self.spend(pos - start, count):  # by its bytes and its values: both are held\n            return None\n",
        "",
    ),
    (
        "pdf: objects are read on once the budget is spent",
        "        if self.inflated >= MAX_INFLATED:  # the budget spent: no object is read\n            self.whole = False\n            return None\n",
        "",
    ),
    (
        "pdf: streams are read on once the budget is spent",
        '        if self.inflated >= MAX_INFLATED:\n            self.whole = False\n            raise Malformed("the run\'s budget is spent")\n        start = self.where',
        "        start = self.where",
    ),
    (
        "pdf: a count of an object stream written as a string is worked out",
        "            if type(count) is not int:  # a number as the file writes it, never worked out here\n                return\n            for at in range(count):",
        "            for at in range(int(count)):",
    ),
    (
        "pdf: the nodes visited in the tree are not bounded",
        "            if visited > MAX_OBJECTS:  # inline nodes are not in `seen`: they may name themselves",
        "            if False:",
    ),
    (
        "pdf: the nodes visited are cut silently",
        "            if visited > MAX_OBJECTS:  # inline nodes are not in `seen`: they may name themselves\n                self.whole = False\n",
        "            if visited > MAX_OBJECTS:  # inline nodes are not in `seen`: they may name themselves\n",
    ),
    (
        "pdf: a node named twice counts twice",
        "                seen.add(ref.num)\n            visited += 1\n",
        "                seen.add(ref.num)\n                visited += 1\n            visited += 1\n",
    ),
    (
        "pdf: one TJ step reads on past the text's room",
        "                        if self.length > MAX_TEXT:  # within one step too\n                            break\n",
        "",
    ),
    (
        "pdf: unpacked bytes are counted twice",
        "            packed = True\n",
        "",
    ),
    (
        "pdf: a code's many characters are read without end",
        "            if made > room:  # a table may give a code many characters\n                break\n",
        "",
    ),
    (
        "pdf: the characters of a string are not counted",
        "            made += len(shown)\n",
        "",
    ),
    (
        "pdf: a string is read with room for any text",
        "font.read(data, MAX_TEXT - self.length)",
        "font.read(data, MAX_TEXT)",
    ),
    (
        "pdf: a font written in place is kept by nothing",
        "        key = (True, ref.num) if isinstance(ref, Ref) else (False, id(ref))",
        "        key = (True, ref.num) if isinstance(ref, Ref) else (False, None)",
    ),
    (
        "pdf: a font written in place does not hold its dict",
        "        self.fonts[key] = (font, ref)  # the dict is held, so that its place names no other",
        "        self.fonts[key] = (font, None)",
    ),
    (
        "pdf: the tree is walked on past what the file can hold",
        "            if len(pages) >= MAX_PAGES or len(todo) > MAX_OBJECTS:",
        "            if len(pages) >= MAX_PAGES:",
    ),
    (
        "pdf: the walk stops one name early",
        "            if len(pages) >= MAX_PAGES or len(todo) > MAX_OBJECTS:",
        "            if len(pages) >= MAX_PAGES or len(todo) >= MAX_OBJECTS:",
    ),
    (
        "pdf: a tree cut at its limit with nothing left is not whole",
        "                self.whole = self.whole and not todo\n",
        "                self.whole = False\n",
    ),
    (
        "pdf: the packed objects of a pack are not put in order",
        "            starts = sorted(inside[pack])",
        "            starts = inside[pack]",
    ),
    # #653: a broken object is read once and spends what was read of it; time is asked for
    (
        "pdf: a broken place is read again",
        "        if place in self.broken:\n            return None\n",
        "",
    ),
    (
        "pdf: a broken place is not remembered",
        "            self.broken.add(place)\n",
        "",
    ),
    (
        "pdf: what was read of a broken object is not spent",
        '            self.spend(stop - start if stop is not None else 0, getattr(fault, "values", 0) + 1)\n',
        "",
    ),
    (
        "pdf: a broken object's values are not counted",
        'getattr(fault, "values", 0) + 1)',
        "1)",
    ),
    (
        "pdf: a broken object counts one value fewer",
        'getattr(fault, "values", 0) + 1)',
        'getattr(fault, "values", 0))',
    ),
    (
        "pdf: a broken object's bytes are not weighed",
        "            self.spend(stop - start if stop is not None else 0,",
        "            self.spend(0,",
    ),
    (
        "pdf: a fault does not say where it stopped",
        '            raise Unparsed("too many values", pos, count)',
        '            raise Malformed("too many values")',
    ),
    (
        "pdf: a fault does not say how many values it read",
        '            raise Unparsed("too many values", pos, count)',
        '            raise Unparsed("too many values", pos)',
    ),
    (
        "pdf: packed objects that share broken bytes are each read",
        "            found = self.read((pack, start), self.packs[pack], start)",
        "            found = self.read((num, start), self.packs[pack], start)",
    ),
    (
        "pdf: a place in a pack is taken for the same place of the file",
        "            found = self.read((pack, start), self.packs[pack], start)",
        "            found = self.read((None, start), self.packs[pack], start)",
    ),
    (
        "pdf: an object stream's index reads on past an entry that is not two numbers",
        "                if type(inner) is not int or type(offset) is not int:  # the index ends here\n                    self.whole = False\n                    break\n",
        "                if type(inner) is not int or type(offset) is not int:\n                    continue\n",
    ),
    (
        "pdf: an object stream's index that ends early is silent",
        "                if type(inner) is not int or type(offset) is not int:  # the index ends here\n                    self.whole = False\n",
        "                if type(inner) is not int or type(offset) is not int:\n",
    ),
    (
        "pdf: an object stream's index does not ask the clock",
        "                if not at % TICK:\n                    self.tick()\n",
        "",
    ),
    (
        "pdf: the clock is asked at steps only, not at the values before them",
        "            steps += 1\n            if not steps % TICK:  # at every TICK values too",
        '            steps += kind == "word"\n            if kind == "word" and not steps % TICK:  # at every TICK values too',
    ),
    (
        "pdf: an empty string is read by its font",
        "        if data:\n            text, width, count, spaces, missed = font.read(",
        "        if True:\n            text, width, count, spaces, missed = font.read(",
    ),
    (
        "pdf: a form is looked up once the budget is spent",
        "        if doc.inflated >= MAX_INFLATED:  # the budget spent: no form is read, nor looked up\n            doc.whole = False\n            return\n",
        "",
    ),
    (
        "pdf: a form not looked up for the spent budget is silent",
        "        if doc.inflated >= MAX_INFLATED:  # the budget spent: no form is read, nor looked up\n            doc.whole = False\n",
        "        if doc.inflated >= MAX_INFLATED:  # the budget spent: no form is read, nor looked up\n",
    ),
    (
        "pdf: a plain string ends at a bracket that opens",
        "    if found is not None and data[found.start()] == 0x29:  # no bracket and no escape inside",
        "    if found is not None:  # no bracket and no escape inside",
    ),
    (
        "pdf: a fault has an __init__ of its own, which slows every raise",
        "    at, values = None, 0  # no `__init__` of its own",
        "    def __init__(self, *args):\n        super().__init__(*args)\n\n    at, values = None, 0  # no",
    ),
    (
        "pdf: a fault of parse does not say where it stopped",
        '            raise Unparsed("not an object", pos, count)',
        '            raise Malformed("not an object")',
    ),
    # #656: a list of parts shared by many pages is walked within the budget and the clock
    (
        "pdf: the entries of a page's parts are not counted",
        "            if not self.spend(0, 1):  # each entry walked counts: a list shared by many pages\n                break  # is walked again for each of them\n",
        "",
    ),
    (
        "pdf: the entries of a page's parts do not ask the clock",
        "            if not at % TICK:\n                self.tick()\n            if not self.spend(0, 1):",
        "            if not self.spend(0, 1):",
    ),
    # ---- the 2026-12-22 pass: figures kept apart, fonts of signs, turned pages
    (
        "pdf: a lost character is left out",
        "                    shown = LOST if table is None else _BLANK.get(code, LOST)",
        '                    shown = ""',
    ),
    (
        "pdf: a character without a known name is left out",
        'glyph(item) or ("" if item[:1] == "." else None)',
        "glyph(item)",
    ),
    (
        "pdf: a tab or a line's end is a lost character",
        "LOST if table is None else _BLANK.get(code, LOST)",
        "LOST",
    ),
    (
        "pdf: lost characters alone are a text",
        'shows = any(line.strip(LOST + " \\n") for line in texts)',
        "shows = any(texts)",
    ),
    (
        "pdf: Symbol read as Windows' (mu is m)",
        "            if font.symbol:\n                base = _SYMBOL\n            elif",
        "            if",
    ),
    (
        "pdf: Symbol keeps the encoding a file claims",
        "        if base in (_STANDARD, _WINDOWS):\n            font.table",
        "        if True:\n            font.table",
    ),
    (
        "pdf: Word's codes of Symbol are not read",
        '            elif self.symbol and "',
        '            elif False and "',
    ),
    (
        "pdf: a tick of a picture font is a figure",
        '                base = {32: " "}',
        "                pass",
    ),
    (
        "pdf: Adobe's dash is a plus-minus",
        'base = _STANDARD if kind in ("Type1", "MMType1") else _WINDOWS',
        "base = _WINDOWS",
    ),
    (
        "pdf: a raised form of a figure is the figure",
        "    if form[:3] in _FORMS and label in _DIGITS:",
        "    if False:",
    ),
    (
        "pdf: a broken width costs the characters",
        "        with contextlib.suppress(FAULTS):  # a broken width costs places, never characters\n            self.measure(font, entry, wide)",
        "        self.measure(font, entry, wide)",
    ),
    (
        "pdf: a font's own scale is not read",
        'if self.get(entry.get("Subtype")) == "Type3":',
        "if False:",
    ),
    (
        "pdf: a stream that ends early is whole",
        "packer.unconsumed_tail or not packer.eof:",
        "packer.unconsumed_tail:",
    ),
    (
        "pdf: a part that is not there is not said",
        "                self.whole = self.whole and ref is None  # a page may have no steps at all\n",
        "",
    ),
    (
        "pdf: an older object hides the newer one kept packed",
        "                    del self.where[inner]",
        "                    pass",
    ),
    (
        "pdf: a newer object is hidden by an older pack",
        "self.where.get(inner, self.where[num]) < self.where[num]",
        "inner in self.where",
    ),
    (
        "pdf: the font is not put back",
        "                        self.ctm, font, size, tc",
        "                        self.ctm, _f, size, tc",
    ),
    (
        "pdf: a form puts back what the page kept",
        "floor = len(self.saved) if depth else 0",
        "floor = 0",
    ),
    (
        "pdf: a form leaves its own kept states",
        "        if depth:\n            del self.saved[floor:]\n",
        "",
    ),
    (
        "pdf: states past the bound are not counted",
        "                        self.unsaved += 1",
        "                        pass",
    ),
    (
        "pdf: a form does not take the text's state over",
        "= state or (None,",
        "= (None,",
    ),
    (
        "pdf: a form's own matrix is not read",
        "        if isinstance(matrix, list) and len(matrix) == 6:",
        "        if False:",
    ),
    (
        "pdf: text turned another way is on the line",
        "                elif way[0] * self.way[0] + way[1] * self.way[1] < 0.9:",
        "                elif False:",
    ),
    (
        "pdf: turned text does not know what is up",
        "                up = dy * way[0] - dx * way[1]",
        "                up = dy",
    ),
    (
        "pdf: a page turned over has up for down",
        "                if ax * cy - ay * cx < 0:",
        "                if False:",
    ),
    (
        "pdf: a size below 0 is upside down",
        "            sign = -1.0 if size < 0 else 1.0",
        "            sign = 1.0",
    ),
    (
        "pdf: text drawn twice is read twice",
        "                if self.again(text, x, y, high):",
        "                if False:",
    ),
    (
        "pdf: the same figure further on is read once",
        "<= 0.12 * high",
        "<= 0.6 * high",
    ),
    (
        "pdf: another figure in its place is dropped",
        "            and text == self.last[0]\n",
        "",
    ),
    (
        "pdf: a raised figure of the same size is the next digit",
        "        return last.isdigit() and text[0].isdigit() and level and",
        "        return False and",
    ),
    (
        "pdf: a figure raised only a little is the next digit",
        "0.1 * self.high < up < self.high",
        "0.15 * self.high < up < self.high",
    ),
    (
        "pdf: a figure raised high breaks the line",
        "0.1 * self.high < up < self.high",
        "0.1 * self.high < up < 0.7 * self.high",
    ),
    (
        "pdf: a raised figure a little on is a new word",
        "up < self.high and abs(along) <= 0.6 * wide",
        "up < self.high and abs(along) <= 0.3 * wide",
    ),
    (
        "pdf: two figures that touch are one number",
        "        elif figures and (",
        "        elif False and (",
    ),
    (
        "pdf: a lower figure is the next digit",
        "(abs(up) > (0.1 if small or larger else 0.17) * high or over or left)",
        "(over or left)",
    ),
    (
        "pdf: a smaller figure is the next digit",
        "(0.1 if small or larger else",
        "(0.1 if larger else",
    ),
    (
        "pdf: a larger figure is the next digit",
        "(0.1 if small or larger else",
        "(0.1 if small else",
    ),
    (
        "pdf: a figure over another is the next digit",
        " or over or left)",
        " or left)",
    ),
    (
        "pdf: a fraction is a power",
        "    text = _FRACTION.sub(",
        '    text = re.compile("(?!)").sub(',
    ),
    (
        "pdf: the whole number runs into its fraction",
        '(m[1] and m[1] + " ", m[2]',
        "(m[1], m[2]",
    ),
    (
        "pdf: a stroke of the line's size ends the fraction",
        'text.strip() not in ("/", "\\u2044")',
        "True",
    ),
    (
        "pdf: two figures one above the other are on one line",
        "not (stroke and abs(up)",
        "not (self.base and abs(up)",
    ),
    (
        "pdf: a stroke under a high figure breaks the line",
        "and not (stroke and abs(up) < 0.8 * self.base)",
        "and True",
    ),
    (
        "pdf: a sign's height does not count under a figure",
        "        if under and self.sunk >",
        "        if self.high and self.sunk >",
    ),
    # ---- after the review of 2026-12-22
    (
        "pdf: a power that is a fraction reads as a mixed number",
        "if under and self.sunk > 0.1 * self.base and self.lift - self.sunk < 0.2 * self.base:",
        "if under:",
    ),
    (
        "pdf: a fraction inside a power reads as a mixed number",
        " and self.lift - self.sunk < 0.2 * self.base:",
        ":",
    ),
    (
        "pdf: a fraction after a letter is no power",
        "(\\d|(?<![\\w)\\]]))%s ?",
        "(\\d?)%s ?",
    ),
    (
        "pdf: a dash of the line's size is a power's sign",
        "last.isdigit() and text[0].isdigit() and level",
        "last.isdigit() and level",
    ),
    (
        "pdf: a word a little high and apart is a power",
        "level and abs(along) <= 0.2 * wide",
        "level and abs(along) <= 0.3 * wide",
    ),
    (
        "pdf: a smaller dash a little high is a power's sign",
        "            return 0.15 * self.high < up < 0.7 * self.high",
        "            return 0.1 * self.high < up < 0.7 * self.high",
    ),
    (
        "pdf: figures not quite level are two numbers",
        "else 0.17) * high",
        "else 0.1) * high",
    ),
    (
        "pdf: a figure not quite level is a power",
        "and 0.17 * self.high < up < 0.6",
        "and 0.15 * self.high < up < 0.6",
    ),
    (
        "pdf: a width not told parts a number",
        "over = math.hypot(x - begun_x, y - begun_y) < 0.2 * wide * len(said)",
        "over = dx * way[0] + dy * way[1] < -0.3 * wide",
    ),
    (
        "pdf: a figure after a fraction is its last",
        " or over or left)",
        " or over)",
    ),
    (
        "pdf: a date after a note is a fraction",
        '(\\d{1,2})(?!\\d|%s?/)"',
        '(\\d{1,2})(?!\\d|%s{99})"',
    ),
    (
        "pdf: text a little high beside a word is a power",
        "        if small and joins:",
        "        if small:",
    ),
    (
        "pdf: a mass number after a comma is a power",
        '        if last == "," and not before.isdigit():',
        "        if False:",
    ),
    (
        "pdf: a figure after a full stop is its decimal",
        'last in ")]%.,"',
        'last in ")]%"',
    ),
    (
        "pdf: figures drawn close are two numbers",
        "< 0.2 * wide * len(said)",
        "< 0.45 * wide * len(said)",
    ),
    (
        "pdf: text after an empty string is lost",
        "            if self.last is not None:  # an empty",
        "            if self.end is not None:  # an empty",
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

# the sites the learner's account lacks (issue #598), and the line that names them at `start`
NOT_ALLOWED_INVERSIONS = [
    (
        "not allowed: a name that runs on is cut down to a shorter host",
        '{1,253})(?=$|[ \\t`,;)])"',
        '{1,253})(?![A-Za-z0-9.:/@-])"',
    ),
    (
        "not allowed: `not reached` counted too",
        're.compile(r"\\bnot[ \\t]+allowed:[ \\t]*`?',
        're.compile(r"\\bnot[ \\t]+(?:allowed|reached):[ \\t]*`?',
    ),
    (
        "not allowed: never reported",
        '    if not_allowed["count"]:  # issue #598',
        "    if False:  # issue #598",
    ),
    (
        "not allowed: not kept for start",
        '            plan["prepared"] = dict(plan["prepared"], fetch_not_allowed=not_allowed)\n',
        "            pass\n",
    ),
    (
        "not allowed: the learner told of a host the plugin does not list",
        "        entry = listed_entry(h, listed) if isinstance(h, str)",
        "        entry = h if isinstance(h, str)",
    ),
    (
        "not allowed: with no list to read, every host named",
        "        entry = listed_entry(h, listed) if isinstance(h, str)",
        "        entry = (listed_entry(h, listed) if listed else h) if isinstance(h, str)",
    ),
    (
        "not allowed: any text named to the learner",
        " if isinstance(h, str) and REFUSED_HOST_RE.match(h) else None",
        " if isinstance(h, str) else None",
    ),
]

# the plugin's list read for that line: the gate's list only while nothing is there (#598)
WEBSITES_INVERSIONS = [
    (
        "not allowed: a `www.` host named as its bare entry",
        '        elif host in (entry, "www." + entry):\n            return host',
        '        elif host in (entry, "www." + entry):\n            return entry',
    ),
    (
        "not allowed: a tree's bare name named as `*.name`",
        "            if host == entry[2:]:\n                return host",
        "            if host == entry[2:]:\n                return entry",
    ),
    (
        "not allowed: a tree's bare name not on the list",
        "            if host == entry[2:]:\n                return host\n",
        "",
    ),
    (
        "not allowed: an unreadable list falls back to the gate's",
        "        if not os.path.lexists(path):",
        "        if not websites_entries(path):",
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


# The sections of a page (issue #927): conditions of `scripts/page_sections.py`, then those of the
# reader that keep a page and mark its headings, places and links.
SECTION_INVERSIONS = [
    (
        "sections: a passage parts a table",
        "            if self.size(first, last) <= WHOLE:\n                yield first",
        "            if self.size(first, last) <= 0:\n                yield first",
    ),
    (
        "sections: a table that goes on has no head",
        "        kept += range(first, min(head + 1, piece.first))\n",
        "",
    ),
    (
        "sections: a table that goes on has no lines before it",
        "        kept = [row for row in range(first - 3, first) if row >= unit.first]\n",
        "        kept = []\n",
    ),
    (
        "sections: a table that goes on has no group",
        "        kept += groups[-1:]\n",
        "",
    ),
    (
        "sections: a cell from above is not given",
        "            for row in reversed(rows) if cell == T.ABOVE else ():",
        "            for row in ():",
    ),
    (
        "sections: a table's head is its first rows whatever it says",
        "                self.table[1] = len(self.lines) - 1",
        "                self.table[1] = None",
    ),
    (
        "sections: linked notes are left out",
        "            out.notes[(start, end) if table or listed else self.whole_note(start, end, most)] = 1",
        "            pass",
    ),
    (
        "sections: notes told by a sign are left out",
        "            out.notes.setdefault(span, several if several > 1 or sure else 0)",
        "            pass",
    ),
    (
        "sections: several notes of one sign are one",
        "        for line, sure in away:\n",
        "        for line, sure in away[:1]:\n",
    ),
    (
        "sections: several notes are not said to be",
        '            which if several > 1 else "",',
        '            "",',
    ),
    (
        "sections: many notes of one sign are not named",
        "            out.others.update((self.at[line], True) for line, _sure in away)\n            return",
        "            return",
    ),
    (
        "sections: a sign without a note is not said to be",
        "            (out.doubt if own else out.unsigned)[sign] = where\n",
        "            out.doubt.update({sign: where} if own else {})\n",
    ),
    (
        "sections: a power is a sign without a note",
        "        return sorted(sign for sign in out if not is_power(shape(sign[1]), *sign[2:]))",
        "        return sorted(out)",
    ),
    (
        "sections: two letters are one sign",
        "        if apart and any(",
        "        if False and any(",
    ),
    (
        "sections: a range of signs is its ends",
        "            if 0 < last - first < 20:",
        "            if False:",
    ),
    (
        "sections: notes in one line are the first alone",
        '            if lead.style in ("^", "*"):  # `^a Not',
        "            if False:  # `^a Not",
    ),
    (
        "sections: a note that holds its sign alone is its words",
        "        while end < last and end - start < 3:",
        "        while False:",
    ),
    (
        "sections: references are followed",
        "        if listed and (heading or _PAPER.search(text)):",
        "        if False:",
    ),
    (
        "sections: references are not named",
        "            out.cites[self.at[start]] = True\n            return",
        "            return",
    ),
    (
        "sections: a heading that begins as references do is one",
        'r"|citations|cited literature)(?:\\s*\\(\\d+\\))?\\W*\\Z",',
        'r"|citations|cited literature)\\b",',
    ),
    (
        "sections: a linked table is only named",
        "        if heading and _SHOWN.match(unit.title):",
        "        if False:",
    ),
    (
        "sections: a linked section is not named",
        "            out.others[self.at[start]] = True",
        "            pass",
    ),
    (
        "sections: the next section of notes is left out",
        "                if size <= AROUND:\n                    self.add(at)",
        "                if size <= AROUND:\n                    pass",
    ),
    (
        "sections: another section's notes are taken",
        "        found = [at for at in self.noted if around.issuperset(self.above[at])]",
        "        found = list(self.noted)",
    ),
    (
        "sections: the first passage is left out",
        "                    printed.add(sections.of[piece.unit][0])",
        "                    pass",
    ),
    (
        "sections: the passages beside are left out",
        "            for number in sections.beside(hit):\n                self.add(number)",
        "            pass",
    ),
    (
        "sections: the other passages are not named",
        "                rest.update((n, True) for n in sections.of[at])",
        "                pass",
    ),
    (
        "sections: a short section comes alone",
        "            near, rest = sections.siblings(hit)",
        "            near, rest = [], []",
    ),
    (
        "sections: the sections beside a short one are not named",
        "            self.others.update((number, True) for number in rest)",
        "            pass",
    ),
    (
        "sections: a long section comes with those beside it",
        " or self.size(piece.first, piece.last) > SMALL:",
        ":",
    ),
    (
        "sections: a short section comes with a long heading's all",
        "            if size > AROUND:\n",
        "            if False:\n",
    ),
    (
        "sections: subsections are left out",
        "                if along:\n                    self.add(number)",
        "                if along:\n                    pass",
    ),
    (
        "sections: subsections too long to come along are not named",
        "                if along:\n                    self.add(number)\n                else:\n                    self.left[number] = True",
        "                if along:\n                    self.add(number)",
    ),
    (
        "sections: the lines under the headings above are left out",
        "                    self.add(number, over=True)",
        "                    pass",
    ),
    (
        "sections: what has no room is not named",
        "            self.left[number] = True\n            return False",
        "            return False",
    ),
    (
        "sections: a section after a box is the box's",
        "        if not sure or len(self.lines) - now.first < 2:",
        "        if True:",
    ),
    (
        "sections: a heading alone in its element loses its text",
        "        if not sure or len(self.lines) - now.first < 2:",
        "        if not sure:",
    ),
    (
        "sections: the rest of a section after a box is left out",
        "                if len(sections.of[at]) == 1:\n                    self.add(",
        "                if False:\n                    self.add(",
    ),
    (
        "sections: a section that may hold another's rest is not named",
        "                outer.rest.append(inner)",
        "                pass",
    ),
    (
        "sections: a box is no part of the section it stands in",
        "                if unit.under is not None:",
        "                if False:",
    ),
    (
        "sections: what is struck out ends with the line",
        "        if self.open_at[first]:\n            text = ",
        "        if False:\n            text = ",
    ),
    (
        "sections: a heading struck out is not said to be",
        '        struck = "(struck out) " if title and self.open_at[self.units[at].first] else ""',
        '        struck = ""',
    ),
    (
        "sections: what is struck out does not say that it goes on",
        "        if self.open_at[last + 1]:",
        "        if False:",
    ),
    (
        "sections: a sign in a long paragraph is of its first line",
        "                    end += len(word[0]) + (1 if end else 0)",
        "                    end = 0",
    ),
    (
        "sections: a section longer than a passage is cut",
        "        whole = WHOLE if unit.headed or self.pdf else PASSAGE",
        "        whole = PASSAGE // 40",
    ),
    (
        "sections: what has no room is printed",
        "        if len(text) + 2 > self.room:\n            return False\n",
        "",
    ),
    (
        "sections: words of several sections are found in one",
        "                if not all(word.within(over) for word in missing):\n                    continue\n",
        "",
    ),
    (
        "sections: words of the headings above do not count",
        "                if not all(word.within(over) for word in missing):\n",
        "                if True:\n",
    ),
    (
        "sections: words of the headings above are enough",
        "            if not any(here):\n                continue\n",
        "",
    ),
    (
        "sections: a number is found in a longer one",
        '    after = r"(?!\\d)(?![.,]\\d)" if word[-1].isdigit() else ""',
        '    after = ""',
    ),
    (
        "sections: a number is found behind a point",
        '        before += r"(?<!\\d[.,])"',
        "        pass",
    ),
    (
        "sections: a word is found inside another",
        '    before = r"(?<![^\\W_])" if word[0].isalnum() else ""',
        '    before = ""',
    ),
    (
        "sections: a word parted by a dash is not found",
        "        return bool(self.joined and self.joined.search(joined))",
        "        return False",
    ),
    (
        "sections: a search that failed is said of the page",
        '        ". This does not show that the page lacks the fact: it may use other words, another "',
        '        ". The page lacks the fact: it does not use other words, another "',
    ),
    (
        "sections: a page read in part is not said to be",
        "    if part:\n",
        "    if False:\n",
    ),
    (
        "sections: a fault in the markup costs the page",
        "        except Exception:  # noqa: BLE001 - a fault in the markup costs the headings, not the page\n            pass",
        "        except ZeroDivisionError:\n            pass",
    ),
    (
        "sections: a page without text is not said to be",
        ' or ["[page %d shows no text]" % number]',
        "",
    ),
    (
        "sections: a line of the section's own list is its note",
        "        if at and any(sure and line > max(at) for line, sure in own):",
        "        if at and own:",
    ),
    (
        "sections: one of a list with a star before each is a note",
        "                lead.sure = False  # one of a list",
        "                lead.sure = True  # one of a list",
    ),
    (
        "sections: a row of a table that begins with a sign is its note",
        "            if lead.row or self.is_references(number):",
        "            if self.is_references(number):",
    ),
    (
        "sections: a line before the sign is its note",
        "any(sure and line > max(at) for",
        "any(sure for",
    ),
    (
        "sections: a note that is not sure is not said to be",
        "        if several > 1 or not away[0][1]:",
        "        if False:",
    ),
    (
        "sections: a line of a list is surely the note",
        '            "a note" if several else "perhaps a note",',
        '            "a note",',
    ),
    (
        "sections: a number taken for a reference is not said to be",
        "                out.maybe[sign] = True\n",
        "                pass\n",
    ),
    (
        "sections: a link taken for a reference is not said to be",
        "            out.maybe.update((sign, True) for sign in signs)\n",
        "",
    ),
    (
        "sections: a limit among the references is one of them",
        " and dated and not _LIMIT.search(plain(text)):",
        " and dated:",
    ),
    (
        "sections: a paragraph among the references is one of them",
        "        if listed and item and dated",
        "        if listed and dated",
    ),
    (
        "sections: any figure after a unit is a power",
        '    if text in ("2", "3") and _SQUARED.search(before):',
        "    if text.isdigit() and _SQUARED.search(before):",
    ),
    (
        "sections: a figure after hours is a power",
        "[cdkmn\\u00b5\\u03bc]?m|s|sec|[rRI",
        "[cdkmn\\u00b5\\u03bc]?m|s|sec|h|[rRI",
    ),
    (
        "sections: any figure after 10 is a power",
        "    return bool(_TIMES.search(before) or _COUNTED.match(after))",
        "    return True",
    ),
    (
        "sections: a charge is a sign without a note",
        "        return bool(_CHEMICAL.search(before))",
        "        return False",
    ),
    (
        "sections: a raised letter of Unicode is none",
        "    return text if text.isascii() else _HIGH_RUN.sub(high, text)",
        "    return text",
    ),
    (
        "sections: another form of a star is none",
        "    text = _SAME_ONE.sub(lambda found: _SAME[found[0]], text)\n",
        "",
    ),
    (
        "sections: a sign that is not known is dropped",
        '(?![0-9a-zA-Z])|[^\\s^|\\0]{1,12})" % (_ITEM, _ITEM)',
        '(?![0-9a-zA-Z]))" % (_ITEM, _ITEM)',
    ),
    (
        "sections: words that are raised are many signs",
        "        return [text[:20]]",
        "        pass",
    ),
    (
        "sections: a linked sign settles the same sign without a link",
        "                before, after = text[:at], text[at + len(shown) :]\n                text = before",
        '                before, after = text[:at], text[at + len(shown) :].replace(shown, "")\n                text = before',
    ),
    (
        "sections: the sign of a heading above is not followed",
        "        for head in heads:",
        "        for head in ():",
    ),
    (
        "sections: a section's note is that of the heading above",
        "        points = self.sections.points(spans)\n        for head in heads:",
        "        points = self.sections.points(spans + heads)\n        for head in ():",
    ),
    (
        "sections: a heading that is cut is not said to be",
        '(title[:most].rstrip() + "..." if len(title) > most else title)',
        "title[:most]",
    ),
    (
        "sections: a heading above that is cut is not named",
        "            if len(sections.units[up].title) > NAME:",
        "            if False:",
    ),
    (
        "sections: headings further above are not said to be there",
        '["..."] * (len(path) > 5)',
        "[]",
    ),
    (
        "sections: a note ends where a list in it begins",
        "            if end + 1 in self.list_end:",
        "            if False:",
    ),
    (
        "sections: a note ends with its line",
        "            elif end + 1 in self.breaks or",
        "            elif",
    ),
    (
        "sections: a note in an item of a list is its first line",
        "        end = max(end, min(self.item_end.get(start, end), last))\n",
        "",
    ),
    (
        "sections: the next note is a part of this one",
        "            if new and lead and self.follows(lead, new):",
        "            if False:",
    ),
    (
        "sections: a list in a note is the next note",
        "            if new and lead and self.follows(lead, new):",
        "            if new:",
    ),
    (
        "sections: a note in broken lines is its first",
        "self.wrapped and end - start < 4",
        "False",
    ),
    (
        "sections: a note that is cut is not said to be",
        "        if (first, last) in sections.cut_notes:",
        "        if False:",
    ),
    (
        "sections: the section of a note is not named",
        "        self.others[at] = True  # what else its section says\n",
        "",
    ),
    (
        "sections: two frames in a row break the chain",
        "for unit in self.before_it(outer)]",
        "for unit in [outer]]",
    ),
    (
        "sections: a box after a frame breaks the chain",
        "        for unit in self.before_it(outer)[1:]:",
        "        for unit in ():",
    ),
    (
        "sections: the other sections are not named",
        '; the rest is section " + numbers(rest, most) if rest else ""',
        '" if rest else ""',
    ),
    (
        "sections: headings not listed are not named",
        ' are not listed here: section %s]"\n',
        ' are not listed here%.0s]"\n',
    ),
    (
        "sections: limits elsewhere are not quoted",
        "        end.insert(0, limits.text(min(quotes, limit - used)))",
        "        pass",
    ),
    (
        "sections: a kidney is no limit",
        "limit, about = _LIMIT.search(low), _ABOUT.search(low)",
        "limit, about = _LIMIT.search(low), None",
    ),
    (
        "sections: what stands under Contraindications is no limit",
        "        if not (limit or about) and topic is None or not",
        "        if not (limit or about) or not",
    ),
    (
        "sections: a heading that is a limit is not quoted",
        "            text, topic = unit.title, None\n",
        "            return None\n",
    ),
    (
        "sections: limits on another drug are quoted first",
        "            order = (-self.shared(line), weak,",
        "            order = (0, weak,",
    ),
    (
        "sections: limits there is no room for are not named",
        '        if rest:\n            out.append(\n                "[The room',
        '        if False:\n            out.append(\n                "[The room',
    ),
    (
        "sections: a struck limit is one in force",
        '            struck = "(struck out) " if self.sections.open_at[line] else ""',
        '            struck = ""',
    ),
    (
        "sections: a cut limit does not say how many more there are",
        '    return out + (" (%d more in this line)" % more if more else "")',
        "    return out",
    ),
    (
        "sections: a quoted line is not said to be cut",
        '    out += " ..." * (last < len(parts) - 1 and not out.endswith("..."))\n',
        "",
    ),
    (
        "sections: a limit among the references is not quoted",
        "        if sections.is_references(line) and (",
        "        if sections.is_references(line) or (",
    ),
    (
        "sections: references are quoted as limits",
        "        if sections.is_references(line) and (",
        "        if False and (",
    ),
    (
        "sections: a limit does not say whose it is",
        "        path = (sections.above[at] + [at])[-2:]",
        "        path = [at]",
    ),
    (
        "sections: a sentence in broken lines is quoted to the line's end",
        '                text += " " + more\n',
        "                break\n",
    ),
    (
        "sections: a line is quoted as often as it stands there",
        "            if (title, text) in seen:",
        "            if False:",
    ),
    (
        "sections: a page printed whole does not say which sign has no note",
        "        printed.unsigned = {",
        "        printed.others = {",
    ),
]
KEPT_INVERSIONS = [
    (
        "sections: a heading in a cell parts a table",
        '            out.append(_HEAD_MARK.sub("", part))',
        "            out.append(part)",
    ),
    (
        "sections: a deletion without an end goes on for ever",
        "        self.end_strike(self.deleted.pop()[1])",
        "        self.deleted.pop()",
    ),
    (
        "sections: a link that is a sign alone is looked up as a sign too",
        "        elif _LINK_SIGN.match(text) and not given:",
        "        elif False:",
    ),
    (
        "sections: a box ends nowhere",
        '        if len(self.heads) > heads and self.put(HEAD, self.heads, ["back", now, sure]) and sure:',
        "        if False:",
    ),
    (
        "sections: a heading in a box ends the section around it",
        "        for name, _heads, now in reversed(self.holders[-50:]):",
        "        for name, _heads, now in ():",
    ),
    (
        "sections: a damaged kept page is shown",
        '        return kept if kept["sum"] == kept_sum(kept) else None',
        "        return kept",
    ),
    (
        "sections: the host of a kept page is not judged again",
        '        if kept and gate.judge("https://%s/" % host_in(kept["line"]), hosts)[0]:',
        "        if kept:",
    ),
    (
        "sections: a kept page of a refused address is shown",
        "    return gate.judge(asked, hosts)[0] if form is None else form[1] is not None",
        "    return True",
    ),
    (
        "sections: a kept page of any age is shown",
        '        if not 0 <= now - kept["at"] < KEPT_HOURS * 3600 or not',
        "        if not",
    ),
    (
        "sections: a kept page of another address is shown",
        ' or kept["asked"] != asked:',
        ":",
    ),
    (
        "sections: a kept page of another form is shown",
        '        if kept["form"] != KEPT_FORM or kept',
        "        if kept",
    ),
    (
        "sections: any line of a kept page is printed",
        ' or not KEPT_LINE.match(kept["line"]):',
        ":",
    ),
    (
        "sections: a kept page is asked for all the same",
        "        if kept and gate.judge(",
        "        if False and gate.judge(",
    ),
    (
        "sections: a kept page is not said to be kept",
        'kept["line"] + " (kept)"',
        'kept["line"]',
    ),
    (
        "sections: --keep is judged by nobody",
        "        why = out_refusal(path, gate, env)\n        if not why and not os.path.lexists(folder):",
        "        why = None\n        if not why and not os.path.lexists(folder):",
    ),
    (
        "sections: a sign parts a number",
        '    return settled_round_marks("".join(parser.parts)), parser.heads',
        '    return settled("".join(parser.parts)), parser.heads',
    ),
    (
        "sections: a line of signs alone is a line of its cell",
        '            text += "; " + line if shown and any_shown else line',
        '            text += "; " + line if text else line',
    ),
    (
        "sections: --out and --find together",
        "        if args.out and (args.find or args.section):",
        "        if False:",
    ),
    (
        "sections: any link is a sign",
        '            self.put(REF, self.refs, ["sup", sign if here else "", targets, text])',
        '            self.put(REF, self.refs, ["sup", sign, targets, text])',
    ),
    (
        "sections: a link in a raised part is a sign without a link",
        "            self.raised[-1][2].append((start, len(self.parts), sign, targets))",
        "            pass",
    ),
    (
        "sections: a raised part in a link is two signs",
        "            self.around[-1][4] = True",
        "            pass",
    ),
    (
        "sections: lists and new lines are not marked",
        "_PARTS.get(name)):",
        "None):",
    ),
    (
        "sections: an item of a list of references is none",
        '        item = bool(self.held.get("li")) or',
        "        item = False or",
    ),
]


# The site check (issue #596). Each is one condition of `scripts/check_sites.py`.
CHECK_INVERSIONS = [
    (
        "check: a site's error status is no answer",
        "    except urllib.error.HTTPError as error:  # 3xx, 4xx, 5xx: the site answered\n        error.close()\n        return ALLOWED",
        "    except urllib.error.HTTPError as error:  # 3xx, 4xx, 5xx: the site answered\n        error.close()\n        return NO_ANSWER",
    ),
    (
        "check: any fault is missing",
        "        return MISSING if proxy_refused(error) else NO_ANSWER",
        "        return MISSING",
    ),
    (
        "check: no fault is missing",
        "        return MISSING if proxy_refused(error) else NO_ANSWER",
        "        return NO_ANSWER",
    ),
    (
        "check: either mark of a refusal is enough",
        '    return bool(re.search(r"\\b(403|407)\\b", text)) and "unnel" in text',
        '    return bool(re.search(r"\\b(403|407)\\b", text)) or "unnel" in text',
    ),
    (
        "check: any tunnel fault is a refusal",
        '    return bool(re.search(r"\\b(403|407)\\b", text)) and "unnel" in text',
        '    return "unnel" in text',
    ),
    (
        "check: 407 not a refusal",
        '    return bool(re.search(r"\\b(403|407)\\b", text)) and "unnel" in text',
        '    return bool(re.search(r"\\b(403)\\b", text)) and "unnel" in text',
    ),
    (
        "check: a GET in place of a HEAD",
        '    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": agent})',
        '    request = urllib.request.Request(url, headers={"User-Agent": agent})',
    ),
    (
        "check: no User-Agent",
        '    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": agent})',
        '    request = urllib.request.Request(url, method="HEAD")',
    ),
    ("check: redirects followed", "    handlers = [no_redirect]\n", "    handlers = []\n"),
    (
        "check: the proxies given ignored",
        "    if proxies is not None:\n        handlers.append(urllib.request.ProxyHandler(proxies))\n",
        "",
    ),
    (
        "check: the gate not asked",
        "        if url is None or not gate.judge(url, hosts)[0]:",
        "        if url is None:",
    ),
    (
        "check: the gate's answer inverted",
        "        if url is None or not gate.judge(url, hosts)[0]:",
        "        if url is None or gate.judge(url, hosts)[0]:",
    ),
    (
        "check: a check host outside its tree kept",
        '        if host is not None and not host.endswith("." + name):\n            host = None  # a check host outside the tree checks nothing of it\n',
        "",
    ),
    (
        "check: a check host need not lie under the tree's dot",
        '        if host is not None and not host.endswith("." + name):',
        "        if host is not None and not host.endswith(name):",
    ),
    (
        "check: a tree without a check host asked through its www. host",
        "        host = gate.normalise_host(mark.group(1)) if mark else None",
        '        host = gate.normalise_host(mark.group(1)) if mark else "www." + name',
    ),
    (
        "check: the dot form is not a tree",
        '        tree = entry.startswith("*.") or entry.startswith(".")',
        '        tree = entry.startswith("*.")',
    ),
    (
        "check: a trailing dot kept",
        '        if name is None or entry.endswith("."):',
        "        if name is None:",
    ),
    (
        "check: a tree named as a plain host",
        '        found.append(("*." + name, host))',
        "        found.append((name, host))",
    ),
    (
        "check: the hash leaves out the check hosts",
        '    text = "\\n".join("%s %s" % (entry, host) for entry, host in entries)',
        '    text = "\\n".join("%s" % (entry,) for entry, host in entries)',
    ),
    (
        "check: the hash cut shorter",
        '    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]',
        '    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]',
    ),
    (
        "check: the gate's list before the learner's",
        'LIST_NAMES = ("allowed_websites.txt", "fetch_hosts.txt")',
        'LIST_NAMES = ("fetch_hosts.txt", "allowed_websites.txt")',
    ),
    (
        "check: a list of any size",
        '    if len(data) > limit:\n        raise ValueError("list too large")\n',
        "",
    ),
    (
        "check: a list that is no plain file",
        '    if not stat.S_ISREG(os.stat(path).st_mode):  # never a pipe: reading could hang\n        raise ValueError("list is not a regular file")\n',
        "",
    ),
    (
        "check: a missing host not on its own line",
        '    lines = ["missing: " + entry for entry in missing]\n',
        "    lines = []\n",
    ),
    (
        "check: no answer not reported apart",
        '    lines += ["no answer: " + entry for entry in silent]\n',
        "",
    ),
    (
        "check: the summary does not name the missing",
        '    for label, names in (("missing", missing), ("no answer", silent), ("not checked", unchecked)):',
        '    for label, names in (("no answer", silent), ("not checked", unchecked)):',
    ),
    (
        "check: no word when no proxy",
        '    if not proxy and not missing:\n        summary += " (%s)" % NO_PROXY\n',
        "",
    ),
    (
        "check: the no-proxy word even when hosts are missing",
        "    if not proxy and not missing:",
        "    if not proxy:",
    ),
    (
        "check: no answer counted as allowed",
        "    allowed = sum(1 for _entry, got in results if got == ALLOWED)",
        "    allowed = sum(1 for _entry, got in results if got in (ALLOWED, NO_ANSWER))",
    ),
    (
        "check: no answer fails the check",
        '    return EXIT_MISSING if record["missing"] else EXIT_ALL',
        '    return EXIT_MISSING if record["missing"] or record["no_answer"] else EXIT_ALL',
    ),
    (
        "check: a missing host passes the check",
        '    return EXIT_MISSING if record["missing"] else EXIT_ALL',
        "    return EXIT_ALL",
    ),
    ("check: no last resort", "        signal.alarm(2 * DEADLINE)\n", "        pass\n"),
    (
        "check: a deadline past the issue's",
        "DEADLINE = 30  # seconds for the whole check",
        "DEADLINE = 60  # seconds for the whole check",
    ),
    (
        "check: a fault in asking counts as allowed",
        "    except Exception:\n        box.append(NO_ANSWER)",
        "    except Exception:\n        box.append(ALLOWED)",
    ),
    (
        "check: a host still waiting counts as allowed",
        "    return [(entry, outcomes.get(at, NO_ANSWER)) for at, (entry, _host) in enumerate(entries)]",
        "    return [(entry, outcomes.get(at, ALLOWED)) for at, (entry, _host) in enumerate(entries)]",
    ),
    (
        "check: one host at a time",
        "        while todo and len(running) < WORKERS:",
        "        while todo and len(running) < 1:",
    ),
    (
        "check: a host's threads hold the program",
        "            worker = threading.Thread(target=one, args=(asker, url, timeout, box), daemon=True)",
        "            worker = threading.Thread(target=one, args=(asker, url, timeout, box), daemon=False)",
    ),
    (
        "check: a host's wait bounds each read only",
        "            elif time.monotonic() - started >= wait:  # the whole request, not each read only\n                running.remove(job)\n",
        "",
    ),
    (
        "check: the clock read before the answers, not after",
        (
            "        for job in list(running):\n"
            "            at, box, started = job\n"
            "            if box:\n"
            "                outcomes[at] = box[0]\n"
            "                running.remove(job)\n"
            "            elif time.monotonic() - started >= wait:  # the whole request, not each read only\n"
            "                running.remove(job)\n"
            "        now = time.monotonic()  # read after the answers: time may have passed in reading them\n"
        ),
        (
            "        now = time.monotonic()\n"
            "        for job in list(running):\n"
            "            at, box, started = job\n"
            "            if box:\n"
            "                outcomes[at] = box[0]\n"
            "                running.remove(job)\n"
            "            elif time.monotonic() - started >= wait:  # the whole request, not each read only\n"
            "                running.remove(job)\n"
        ),
    ),
    ("check: a host asked after the deadline", "        if now >= end:\n            break\n", ""),
    (
        "check: a host's timeout not bounded by the time left",
        "            timeout = max(0.1, min(wait, end - now))",
        "            timeout = wait",
    ),
    (
        "check: an answer's outcome dropped",
        "            if box:\n                outcomes[at] = box[0]\n",
        "            if box:\n                pass\n",
    ),
    (
        "check: an error's answer left open",
        "        error.close()\n        return ALLOWED",
        "        return ALLOWED",
    ),
    (
        "check: a dangling link passed over for the gate's list",
        "        if os.path.lexists(path):",
        "        if os.path.exists(path):",
    ),
    (
        "check: check: matched inside a word",
        'CHECK = re.compile(r"(?<![\\w-])check:\\s*([A-Za-z0-9.-]+)")',
        'CHECK = re.compile(r"check:\\s*([A-Za-z0-9.-]+)")',
    ),
    (
        "check: ALL_PROXY counted as a proxy for https",
        '    return bool(proxies.get("https"))',
        '    return bool(proxies.get("https") or proxies.get("all"))',
    ),
    (
        "check: any proxy counted",
        '    return bool(proxies.get("https"))',
        "    return bool(proxies)",
    ),
    (
        "check: urllib's proxies not read",
        "    proxies = urllib.request.getproxies() if proxies is None else proxies",
        "    proxies = {} if proxies is None else proxies",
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
        source = ["tests/test_fetch_source.py", "tests/test_fetch_papers.py"]
        open_ += run(copy, SOURCE, SOURCE_INVERSIONS, source)
        open_ += run(copy, SOURCE, PAPER_INVERSIONS, source[::-1])
        open_ += run(copy, SECTIONS, SECTION_INVERSIONS, ["tests/test_page_sections.py"])
        open_ += run(copy, SOURCE, KEPT_INVERSIONS, ["tests/test_page_sections.py"])
        open_ += run(copy, PDF, PDF_INVERSIONS, ["tests/test_pdf_text.py"])
        open_ += run(copy, PREPARED, COUNT_INVERSIONS, ["tests/test_fetch_refused.py"])
        open_ += run(copy, TESTING, NOTE_INVERSIONS, ["tests/test_fetch_refused.py"])
        not_allowed = ["tests/test_fetch_not_allowed.py"]
        open_ += run(copy, PREPARED, NOT_ALLOWED_INVERSIONS, not_allowed)
        open_ += run(copy, WEBSITES, WEBSITES_INVERSIONS, not_allowed)
        open_ += run(copy, CHECK, CHECK_INVERSIONS, ["tests/test_check_sites.py"])
    every = (
        GATE_INVERSIONS
        + SOURCE_INVERSIONS
        + PAPER_INVERSIONS
        + SECTION_INVERSIONS
        + KEPT_INVERSIONS
        + PDF_INVERSIONS
        + COUNT_INVERSIONS
        + NOTE_INVERSIONS
        + NOT_ALLOWED_INVERSIONS
        + WEBSITES_INVERSIONS
        + CHECK_INVERSIONS
    )
    total = sum(1 for name, _, _ in every if ONLY in name)
    print("%d inversions, %d not caught" % (total, len(open_)))
    return 1 if open_ else 0


if __name__ == "__main__":
    sys.exit(main())
