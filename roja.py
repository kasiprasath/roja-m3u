"""Convert authorized catalogue exports to private Extended M3U files."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qsl, urlsplit

IST = timezone(timedelta(hours=5, minutes=30), "IST")
FILES = ("roja_all.m3u", "roja_tamil.m3u", "roja_hls.m3u")
OUTPUT = Path("playlists")
EXTINF = re.compile(r'#EXTINF:-1 tvg-id="([^"]+)" tvg-name="([^"]+)" group-title="([^"]+)",(.+)')


def catalogue(path):
    body = path.read_text(encoding="utf-8-sig").lstrip()
    if body.startswith("HTTP/"):
        body = body.partition("\n\n")[2]
    rows = json.loads(body)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty JSON array")
    seen = set()
    missing = duplicates = 0
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Expected object at channel {index}")
        for key in ("id", "name", "category"):
            value = row.get(key)
            if key == "id" and type(value) is int:
                value = str(value)
            if not isinstance(value, str) or not value.strip() or '"' in value or not value.isprintable():
                raise ValueError(f"Invalid {key} at channel {index}")
            row[key] = value
        duplicates += row["id"] in seen
        seen.add(row["id"])
        url = row.get("stream_url")
        if not isinstance(url, str) or not url.strip():
            missing += 1
            continue
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https", "rtmp", "rtmps") or not parts.hostname
                or not url.isprintable() or re.search(r"\s", url)):
            raise ValueError(f"Invalid URL at channel {index}")
        fmt = str(row.get("format") or "").strip().lower()
        row["format"] = fmt or ("hls" if parts.path.lower().endswith(".m3u8") else "unknown")
    print(f"Missing URLs: {missing} | Duplicate IDs: {duplicates}")
    if missing or duplicates:
        raise ValueError("Fix catalogue errors before regenerating")
    return rows


def expiry(url):
    for key, value in parse_qsl(urlsplit(url).query):
        if key.lower() in {"e", "exp", "expires", "expiry"} and value.isdecimal():
            try:
                stamp = int(value)
                if stamp >= 10**12:
                    stamp /= 1000
                return datetime.fromtimestamp(stamp, IST)
            except (OverflowError, OSError, ValueError):
                continue
    return None


def report_expiry(urls):
    counts = Counter(map(expiry, urls))
    unknown = counts.pop(None, 0)
    now = datetime.now(IST)
    for when, count in sorted(counts.items()):
        status = "WARNING: expired" if when <= now else "Expires"
        print(f"{status} {when:%Y-%m-%d %H:%M:%S %Z} ({count} channels)")
    if unknown:
        print(f"Unknown expiration for {unknown} channels")


def validate(content, rows):
    lines = content.splitlines()
    if lines[:1] != ["#EXTM3U"] or len(lines) != 1 + 2 * len(rows):
        raise ValueError("Invalid M3U header or channel count")
    for index, row in enumerate(rows):
        tag, url = lines[2 * index + 1:2 * index + 3]
        match = EXTINF.fullmatch(tag)
        expected = (row["id"], row["name"], row["category"], row["name"])
        if not match or match.groups() != expected or url != row["stream_url"]:
            raise ValueError(f"M3U mismatch at channel {index + 1}")


def render(rows):
    lines = ["#EXTM3U"]
    for row in rows:
        lines.append('#EXTINF:-1 tvg-id="{id}" tvg-name="{name}" group-title="{category}",{name}'.format_map(row))
        lines.append(row["stream_url"])
    content = "\n".join(lines) + "\n"
    validate(content, rows)
    return content


def generate(path, directory=OUTPUT):
    rows = catalogue(path)
    for field in ("category", "format"):
        print(field, dict(Counter(row[field] for row in rows)))
    report_expiry(row["stream_url"] for row in rows)
    groups = (rows, [r for r in rows if r["category"].strip().lower() == "tamil"],
              [r for r in rows if r["format"] == "hls"])
    contents = [render(group) for group in groups]
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, group, content in zip(FILES, groups, contents):
        with NamedTemporaryFile(dir=directory, delete=False) as temp:
            temp.write(content.encode("utf-8"))
        os.replace(temp.name, directory / name)
        print(f"{name}: {len(group)}")


class PlaylistHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Avoid logging request paths and client identifiers.
        pass

    def do_HEAD(self):
        self.serve_playlist(False)

    def do_GET(self):
        self.serve_playlist(True)

    def serve_playlist(self, include_body):
        name = self.path[1:]
        path = OUTPUT / name
        if self.path != "/" + name or name not in FILES or path.is_symlink():
            self.send_error(404)
            return
        try:
            data = path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/x-mpegurl; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.end_headers()
        if include_body:
            self.wfile.write(data)


def serve(bind, port):
    networks = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
    address = IPv4Address(bind)
    if not any(address in IPv4Network(net) for net in networks):
        raise ValueError("Bind to loopback, LAN or a private VPN address")
    for name in FILES:
        path = OUTPUT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsafe {name}. Run generate first.")
    report_expiry((OUTPUT / FILES[0]).read_text(encoding="utf-8").splitlines()[2::2])
    with ThreadingHTTPServer((bind, port), PlaylistHandler) as server:
        for name in FILES:
            print(f"http://{bind}:{server.server_port}/{name}")
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate").add_argument("response", type=Path)
    http = commands.add_parser("serve")
    http.add_argument("--bind", default="127.0.0.1")
    http.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "generate":
            generate(args.response)
        else:
            serve(args.bind, args.port)
    except (ValueError, OSError, OverflowError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
