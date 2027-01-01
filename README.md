# ROJA M3U

Convert a fresh authorized ROJA catalogue export to UTF-8 Extended M3U and serve it privately to JTV. Python 3.10+ with the standard library is sufficient. The TV connects directly to the provider for playback.

## Windows

1. Install [Python for Windows](https://www.python.org/downloads/windows/). Download the source ZIP from GitHub, extract it and open PowerShell in the folder containing `roja.py`.
2. Save the complete response as `catalogue.txt` in Downloads. Use a UTF-8 JSON array or an HTTP response with a blank line before the decoded JSON body. The request capture is unnecessary.
3. Run these commands. For a dry run, substitute `sample.json` for the Downloads path. Its example.invalid addresses are placeholders.

```powershell
py -3 -m unittest -v
py -3 roja.py generate "$env:USERPROFILE\Downloads\catalogue.txt"
ipconfig
```

4. Find the IPv4 address of your active Wi-Fi or Ethernet adapter. Replace the example IP below with that address.

```powershell
py -3 roja.py serve --bind 192.168.1.50 --port 8000
```

If you already have the generated files, place all three inside a folder called `playlists` beside the script and start at step 4. Keep the PC awake and PowerShell open. Ctrl+C stops the server. Running `serve` without a bind address limits access to the PC itself.

## Android TV

Connect to the same trusted private network. In JTV add a custom M3U playlist, give it a name and paste **one** printed URL. Leave User-Agent blank unless your provider specifies a value. Save and refresh the playlist.

| Selection | Example URL |
|---|---|
| All | http://192.168.1.50:8000/roja_all.m3u |
| Tamil | http://192.168.1.50:8000/roja_tamil.m3u |
| HLS | http://192.168.1.50:8000/roja_hls.m3u |

If the TV cannot connect, check that the PC address still matches, the router allows communication between devices and the Windows firewall permits inbound TCP 8000 from the TV on the Private profile. A DHCP reservation keeps the URL stable. If the list loads but playback fails, check expiry, provider account and device restrictions, and player format support.

## Refresh and validation

Run the generate command again in a second terminal from the same folder with a fresh authorized response. Refresh JTV after generation completes. The server reads each playlist on demand. Generation and server startup print expiration times in IST (UTC+05:30) and warn about expired entries. Numeric Unix timestamps in e, exp, expires or expiry are recognized in seconds or milliseconds. Unknown expiry means the converter could not determine the time. Only the provider can issue new signed links.

Each source object supplies id, name, category and stream_url. The converter writes tvg-id, tvg-name, group-title, the display name and the unchanged URL in input order. It matches TAMIL and HLS case-insensitively using category and format respectively. Only a missing or empty format triggers inference from a .m3u8 path. A filtered list with no matches has just the header.

The console shows counts by category, format and file. Missing URLs, repeated IDs, invalid metadata (including double quotes or line breaks) or M3U validation errors stop generation before replacing files. Each file is replaced atomically. After an interrupted write, rerun generation to refresh the whole set.

## Free private hosting

- **Trusted LAN** uses your existing PC. HTTP is unencrypted and anyone who can reach the port can download the signed URLs. Restrict the firewall to the TV's IP. Keep port forwarding disabled. The server exposes only the three playlist paths.
- **Private VPN** works across networks. Install Tailscale on the host and a supported Android TV device, sign in to the same private network, restrict access to the TV and bind to the PC's Tailscale IPv4 address. Use the resulting 100.x address in JTV. Traffic travels inside the encrypted tunnel. The PC must stay online. [Personal plan](https://tailscale.com/pricing) · [Android setup](https://tailscale.com/kb/1019/install-android)
- **GitHub** can distribute the converter and synthetic examples. Public raw URLs and public Pages expose file contents. Private repository downloads require authentication that a URL and User-Agent alone cannot reliably provide. Keep access tokens out of URLs. [GitHub Pages availability](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) · [Repository download authentication](https://docs.github.com/en/rest/repos/contents#get-repository-content)

Store responses and playlists privately outside shared or synced folders. Git ignores everything except the source, tests, synthetic sample, README and ignore rules. Review staged changes before pushing and never force-add private files.
