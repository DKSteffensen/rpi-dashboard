#!/usr/bin/env python3
"""Add the v0.3 LAN guard to the Pi's Caddyfile (docs/v0.3-design.md, Artifact 2 "Pi Caddy: LAN guard").

Usage:
    caddy-lan-guard.py --dry-run INPUT      print the new file to stdout
    caddy-lan-guard.py INPUT OUTPUT         write the new file to OUTPUT (never to INPUT)

Each of the two sites becomes: its site options (tls, log, named matchers, ...)
unchanged, then one `route { }` holding the @lan_blocked matcher, `respond
@lan_blocked 403` and every existing handler directive, unchanged and in Caddy's
effective order. Inside `route` Caddy runs directives in the written order, while
at site level it sorts them, so the script refuses if the file's order differs
from Caddy's, or if anything needs a judgement call. On any refusal: exit 1,
a reason on stderr, nothing written. Stdlib only; runs on the Pi as root.
"""
import os
import sys

PROD = "dashboard.dakrist.dev"
STAGING = "test.dashboard.dakrist.dev"

# Caddy's default directive order (https://caddyserver.com/docs/caddyfile/directives#directive-order).
HANDLER_ORDER = [
    "tracing", "map", "vars", "fs", "root", "log_append", "skip_log", "log_skip", "log_name", "header",
    "copy_response_headers", "request_body", "redir", "method", "rewrite", "uri", "try_files", "basic_auth",
    "forward_auth", "request_header", "encode", "push", "intercept", "templates", "invoke", "handle", "handle_path", "route", "abort",
    "error", "copy_response", "respond", "metrics", "reverse_proxy", "php_fastcgi", "file_server",
    "acme_server",
]
# Site-level options that aren't handlers: they stay outside the route.
SITE_OPTIONS = {"tls", "log", "bind"}

TAILSCALE_AND_LOCAL = "100.64.0.0/10 fd7a:115c:a1e0::/48 127.0.0.1/8 ::1"


class Refuse(Exception):
    pass


def strip_comment(line):
    """The line without a trailing # comment (a # starts a comment at a token start)."""
    out = []
    for i, ch in enumerate(line):
        if ch == "#" and (i == 0 or line[i - 1].isspace()):
            break
        out.append(ch)
    return "".join(out).strip()


def parse_items(lines):
    """Split lines (one level) into items: (first_line, [body lines], [leading comments]).

    A line whose code ends with "{" opens a block that runs to its matching "}" line.
    """
    items, comments, i = [], [], 0
    while i < len(lines):
        raw = lines[i]
        code = strip_comment(raw)
        if not code:
            if raw.strip():
                comments.append(raw.strip())
            i += 1
            continue
        if code == "}":
            raise Refuse(f"unbalanced '}}' at: {raw.strip()}")
        if code.endswith("{"):
            depth, j, body = 1, i + 1, []
            while j < len(lines):
                c = strip_comment(lines[j])
                if c == "}":
                    depth -= 1
                    if depth == 0:
                        break
                elif c.endswith("{"):
                    depth += 1
                body.append(lines[j])
                j += 1
            if depth != 0:
                raise Refuse(f"unclosed block: {code}")
            items.append((code, body, comments))
            i = j + 1
        else:
            items.append((code, None, comments))
            i += 1
        comments = []
    if comments:
        items.append((None, None, comments))
    return items


def render(item, depth):
    """An item re-indented with tabs, content unchanged."""
    first, body, comments = item
    pad = "\t" * depth
    out = [pad + c for c in comments]
    if first is None:
        return out
    out.append(pad + first)
    if body is not None:
        for sub in parse_items(body):
            out += render(sub, depth + 1)
        out.append(pad + "}")
    return out


def guard_lines(prod):
    lines = ["@lan_blocked {", "\tnot remote_ip " + TAILSCALE_AND_LOCAL]
    if prod:
        lines += ["\tnot {", "\t\tremote_ip 192.168.0.168", "\t\tmethod POST", "\t\tpath /api/boot/bs", "\t}"]
    lines += ["}", "respond @lan_blocked 403"]
    return lines


def contains(items, word):
    for first, body, _ in items:
        if first and word in first.split():
            return True
        if body is not None and contains(parse_items(body), word):
            return True
    return False


def rewrite_site(address, body):
    items = parse_items(body)
    if contains(items, "@lan_blocked"):
        raise Refuse(f"{address}: already has @lan_blocked (guard installed?)")
    options, handlers = [], []
    for item in items:
        first = item[0]
        if first is None:
            options.append(item)
            continue
        name = first.split()[0]
        if name == "import":
            raise Refuse(f"{address}: has an import; not handled")
        if name == "route":
            raise Refuse(f"{address}: already has a route block; not handled")
        if name in SITE_OPTIONS or name.startswith("@"):
            options.append(item)
        elif name in HANDLER_ORDER:
            handlers.append(item)
        else:
            raise Refuse(f"{address}: can't classify directive '{name}'")
    names = [h[0].split()[0] for h in handlers]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise Refuse(f"{address}: more than one '{', '.join(dupes)}' directive; Caddy's order between them is a judgement call")
    effective = sorted(names, key=HANDLER_ORDER.index)
    if effective != names:
        raise Refuse(f"{address}: file order {names} differs from Caddy's order {effective}")
    out = [address + " {"]
    for item in options:
        out += render(item, 1)
    out.append("\troute {")
    out += ["\t\t" + line for line in guard_lines(address == PROD)]
    for item in handlers:
        out += render(item, 2)
    out += ["\t}", "}"]
    return out


def rewrite(text):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    out, seen, i = [], [], 0
    while i < len(lines):
        raw = lines[i]
        code = strip_comment(raw)
        if not code:
            out.append(raw.rstrip())
            i += 1
            continue
        if raw[:1].isspace() or not code.endswith("{"):
            raise Refuse(f"unexpected top-level line: {raw.strip()}")
        address = code[:-1].strip()
        if address == "":
            raise Refuse("has a global options block; not handled")
        if address.startswith("("):
            raise Refuse(f"has a snippet {address}; not handled")
        if "," in address or len(address.split()) != 1:
            raise Refuse(f"site with more than one address: {address}")
        if "://" in address:
            raise Refuse(f"site address with a scheme: {address}; not handled")
        if address not in (PROD, STAGING):
            raise Refuse(f"unexpected site: {address}")
        depth, j = 1, i + 1
        while j < len(lines):
            c = strip_comment(lines[j])
            if c == "}":
                depth -= 1
            elif c.endswith("{"):
                depth += 1
            if depth == 0:
                break
            j += 1
        if depth != 0:
            raise Refuse(f"{address}: unclosed site block")
        seen.append(address)
        out += rewrite_site(address, lines[i + 1:j])
        i = j + 1
    if sorted(seen) != sorted([PROD, STAGING]):
        raise Refuse(f"expected exactly the sites {PROD} and {STAGING}, found {seen}")
    return "\n".join(out) + "\n"


def main(argv):
    dry = argv[:1] == ["--dry-run"]
    args = argv[1:] if dry else argv
    if (dry and len(args) != 1) or (not dry and len(args) != 2):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    src = args[0]
    if not dry and os.path.realpath(args[1]) == os.path.realpath(src):
        print("refused: OUTPUT must not be INPUT (the input is never modified)", file=sys.stderr)
        return 1
    try:
        with open(src) as f:
            new = rewrite(f.read())
    except (Refuse, OSError, UnicodeDecodeError) as e:
        print(f"refused, nothing written: {e}", file=sys.stderr)
        return 1
    if dry:
        sys.stdout.write(new)
        return 0
    try:
        with open(args[1], "x") as f:  # never overwrites
            f.write(new)
    except OSError as e:
        print(f"refused, nothing written: {e}", file=sys.stderr)
        return 1
    print(f"wrote {args[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
