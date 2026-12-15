# SPDX-License-Identifier: MIT
# ruff: noqa: E501 - each inversion holds source text exactly as it stands, on one line
"""The inversion check for the fetch gate (issue #555): every condition the gate and the
refused-fetch count rest on is inverted or removed, one at a time, and the tests must then fail.

    python3 tests/fetch_gate_inversions.py

Not a test module (pytest does not collect it): it rewrites a source file for each run and puts
it back, so it must not run beside other tests. It prints one line per inversion and exits 1 if
any is not caught ("SURVIVED") or no longer applies to the source ("NOT APPLIED")."""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
GATE = ROOT / "plugins" / "clinical-cme" / "hooks" / "fetch_gate.py"
PREPARED = (
    ROOT / "plugins" / "clinical-cme" / "skills" / "clinical-cme" / "scripts" / "cme_engine"
) / "prepared.py"

# (what is inverted, the text as it stands, the text it becomes)
GATE_INVERSIONS = [
    (
        "helper check inverted",
        '    if not is_helper(payload.get("agent_type")):\n        return None',
        '    if is_helper(payload.get("agent_type")):\n        return None',
    ),
    (
        "helper check removed",
        '    if not is_helper(payload.get("agent_type")):\n        return None\n',
        "",
    ),
    ("tool check dropped", 'or payload.get("tool_name") != "WebFetch"', ""),
    ("event check dropped", 'payload.get("hook_event_name") != "PreToolUse" or ', ""),
    (
        "bare-name helper: any plugin prefix",
        "name = agent_type[len(prefix) :] if agent_type.startswith(prefix) else agent_type",
        "name = agent_type.split(':')[-1]",
    ),
    (
        "dot boundary -> suffix match",
        'return any(".".join(parts[i:]) in hosts for i in range(len(parts) - 1))',
        "return any(host.endswith(h) for h in hosts)",
    ),
    (
        "listed inverted",
        "    if listed(host, hosts):\n        return True",
        "    if not listed(host, hosts):\n        return True",
    ),
    (
        "exact only (no parent)",
        'return any(".".join(parts[i:]) in hosts for i in range(len(parts) - 1))',
        "return host in hosts",
    ),
    (
        "userinfo allowed",
        '    if "@" in authority:\n        return None, "userinfo"\n',
        '    authority = authority.rsplit("@", 1)[-1]\n',
    ),
    ("any port allowed", 'if colon and port != "443":', "if colon and not port.isdigit():"),
    (
        "http allowed",
        'if url[:8].lower() != "https://":\n        return None, "scheme"\n    authority = re.split(r"[/?#]", url[8:], maxsplit=1)[0]',
        'if "://" not in url:\n        return None, "scheme"\n    authority = re.split(r"[/?#]", url.split("://",1)[1], maxsplit=1)[0]',
    ),
    ("scheme case-sensitive", 'url[:8].lower() != "https://"', 'url[:8] != "https://"'),
    ("backslash allowed", ' or "\\\\" in url', ""),
    ("non-ascii/space allowed", "if not _PRINTABLE.match(url) or", "if"),
    ("length cap dropped", '    if len(url) > MAX_URL:\n        return None, "length"\n', ""),
    (
        "ip literal: last label digits ok",
        '_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\\Z")',
        '_LAST_LABEL = re.compile(r"[a-z0-9-]{1,63}\\Z")',
    ),
    (
        "bracket host check dropped",
        '    if authority.startswith("["):\n        return None, "host"\n',
        "",
    ),
    ("single label ok", "    if len(labels) < 2:\n        return None\n", ""),
    ("no lower-casing", "    host = text.lower()", "    host = text"),
    ("trailing dot kept", '    if host.endswith("."):\n        host = host[:-1]\n', ""),
    (
        "all trailing dots stripped",
        '    if host.endswith("."):\n        host = host[:-1]\n',
        '    host = host.rstrip(".")\n',
    ),
    (
        "label rule loosened",
        '_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\Z")',
        '_LABEL = re.compile(r"[^.]+\\Z")',
    ),
    ("deny -> no decision", '    return "deny", REFUSAL % why', "    return None"),
    (
        "deny -> ask",
        '"permissionDecision": kind,',
        '"permissionDecision": "ask" if kind == "deny" else kind,',
    ),
    (
        "fault -> exit 2",
        '    except BaseException:  # any fault must end as "no decision", never as a block\n        return 0',
        "    except BaseException:\n        sys.exit(2)",
    ),
    (
        "fault -> allow",
        '    except BaseException:  # any fault must end as "no decision", never as a block\n        return 0',
        "    except BaseException:\n        stdout.write(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow', 'permissionDecisionReason': 'x'}}))\n        return 0",
    ),
    (
        "missing list -> empty list (deny all)",
        "    hosts, _bad = read_hosts(os.path.join(os.path.dirname(os.path.abspath(__file__)), HOSTS_NAME))",
        "    try:\n        hosts, _bad = read_hosts(os.path.join(os.path.dirname(os.path.abspath(__file__)), HOSTS_NAME))\n    except Exception:\n        hosts = frozenset()",
    ),
    (
        "additions fault not caught",
        "        except (OSError, ValueError):\n            pass",
        "        except KeyError:\n            pass",
    ),
    ("additions ignored", "            hosts = hosts | mine", "            hosts = hosts"),
    ("additions replace shipped", "            hosts = hosts | mine", "            hosts = mine"),
    (
        "wildcard line accepted",
        "        host = normalise_host(entry)",
        "        host = normalise_host(entry.lstrip('*.'))",
    ),
    ("log writes path", '                host or "-",', "                str(url),"),
    (
        "log failure propagates",
        "    except Exception:  # the log must never change a decision\n        return\n",
        "    except KeyError:\n        return\n",
    ),
    (
        "log cap dropped",
        "        if os.path.exists(path) and os.path.getsize(path) >= LOG_LIMIT:\n            return\n",
        "",
    ),
    (
        "refusal echoes the address",
        '    return "deny", REFUSAL % why',
        '    return "deny", REFUSAL % (why + " " + str(url))',
    ),
    (
        "input over the cap answered",
        "    if len(data) > MAX_INPUT:\n        return\n",
        "    if len(data) > MAX_INPUT:\n        stdout.write('x')\n        return\n",
    ),
    (
        "env names shipped list",
        "os.path.join(os.path.dirname(os.path.abspath(__file__)), HOSTS_NAME)",
        "os.path.join(env.get('CLAUDE_PLUGIN_ROOT', '') and os.path.join(env['CLAUDE_PLUGIN_ROOT'], 'hooks') or os.path.dirname(os.path.abspath(__file__)), HOSTS_NAME)",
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


def run(path, inversions, tests):
    original = path.read_text(encoding="utf-8")
    open_ = []
    try:
        for name, old, new in inversions:
            if original.count(old) != 1:
                print("NOT APPLIED", name)
                open_.append(name)
                continue
            path.write_text(original.replace(old, new), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests],
                cwd=str(ROOT),
                capture_output=True,
            )
            caught = result.returncode != 0
            print("caught     " if caught else "SURVIVED   ", name)
            if not caught:
                open_.append(name)
    finally:
        path.write_text(original, encoding="utf-8")
    return open_


def main():
    open_ = run(GATE, GATE_INVERSIONS, ["tests/test_fetch_gate.py"])
    open_ += run(PREPARED, COUNT_INVERSIONS, ["tests/test_fetch_refused.py"])
    total = len(GATE_INVERSIONS) + len(COUNT_INVERSIONS)
    print("%d inversions, %d not caught" % (total, len(open_)))
    return 1 if open_ else 0


if __name__ == "__main__":
    sys.exit(main())
