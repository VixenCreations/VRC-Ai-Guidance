"""Collect this repository's GitHub traffic (clones, views, referrers, popular pages), release downloads and stars into a running history, and write the badge files the README shows."""

import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"


def get(path, token):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "traffic-stats",
    })
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def get_all(path, token):
    out, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        batch = get("%s%sper_page=100&page=%d" % (path, sep, page), token)
        out.extend(batch)
        if len(batch) < 100:
            return out
        page += 1


def short(n):
    if n >= 1000000:
        return ("%.1fM" % (n / 1e6)).replace(".0M", "M")
    if n >= 1000:
        return ("%.1fk" % (n / 1e3)).replace(".0k", "k")
    return str(n)


def write_json(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def badge(out, name, label, n, color):
    write_json(os.path.join(out, name + ".json"), {"schemaVersion": 1, "label": label, "message": short(n), "color": color})


def month_rows(hist):
    months = {}
    for kind in ("clones", "views"):
        for day, v in hist[kind].items():
            m = months.setdefault(day[:7], {"clones": 0, "cloners": 0, "views": 0, "visitors": 0})
            m[kind] += v["count"]
            m["cloners" if kind == "clones" else "visitors"] += v["uniques"]
    return sorted(months.items())


def write_readme(out, repo, hist, totals, today):
    lines = [
        "# Traffic stats for %s" % repo,
        "",
        "The `Traffic stats` workflow on `main` updates this branch once a day. GitHub keeps traffic data for 14 days only, so this branch keeps the history from 14 days before the first run.",
        "",
        "- **Downloads:** %d (git clones %d, release files %d). Downloads of the ZIP from the Code button are not counted: GitHub does not report them." % (totals["downloads"], totals["clones"], totals["release"]),
        "- **Views:** %d" % totals["views"],
        "- **Stars:** %d" % totals["stars"],
        "- **Last update:** %s (UTC)" % today,
        "",
        "Unique cloners and visitors are GitHub's daily counts added together, so one person on two days counts twice.",
        "",
        "**Setup, once:** clones and views need a repository secret named `TRAFFIC_TOKEN`. Make a fine-grained personal access token for this repository only, with Administration set to Read-only and nothing else, and add it under Settings, Secrets and variables, Actions. Release downloads and stars need no token.",
        "",
        "| Month | Clones | Unique cloners | Views | Unique visitors |",
        "|---|---|---|---|---|",
    ]
    for month, m in month_rows(hist):
        lines.append("| %s | %d | %d | %d | %d |" % (month, m["clones"], m["cloners"], m["views"], m["visitors"]))
    lines += [
        "",
        "Files: `history.json` (every day and every release file), `referrers.json` and `paths.json` (GitHub's last 14 days), and one badge file per number.",
        "",
    ]
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, help="folder of the traffic-stats branch")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""), help="owner/name; default GITHUB_REPOSITORY")
    a = ap.parse_args()
    if not a.repo:
        sys.exit("No repository: pass --repo owner/name or set GITHUB_REPOSITORY.")
    os.makedirs(a.out, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN", "")
    traffic_token = os.environ.get("TRAFFIC_TOKEN", "")
    repo = "/repos/" + a.repo
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()

    hist_path = os.path.join(a.out, "history.json")
    hist = {}
    if os.path.exists(hist_path):
        with open(hist_path, encoding="utf-8") as f:
            hist = json.load(f)
    for key in ("clones", "views", "release_downloads", "stars"):
        hist.setdefault(key, {})

    if traffic_token:
        try:
            for kind in ("clones", "views"):
                data = get("%s/traffic/%s?per=day" % (repo, kind), traffic_token)
                for day in data.get(kind, []):
                    hist[kind][day["timestamp"][:10]] = {"count": day["count"], "uniques": day["uniques"]}
            write_json(os.path.join(a.out, "referrers.json"), get(repo + "/traffic/popular/referrers", traffic_token))
            write_json(os.path.join(a.out, "paths.json"), get(repo + "/traffic/popular/paths", traffic_token))
        except urllib.error.HTTPError as e:
            print("::error::GitHub refused the traffic request (HTTP %d). TRAFFIC_TOKEN needs read access to this repository's Administration permission." % e.code)
            return 1
    else:
        print("::warning::TRAFFIC_TOKEN is not set, so clones and views were not collected. Add a fine-grained token for this repository with Administration set to Read-only as the repository secret TRAFFIC_TOKEN.")

    releases = get_all(repo + "/releases", token)
    assets = {"%s/%s" % (r["tag_name"], f["name"]): f["download_count"] for r in releases for f in r.get("assets", [])}
    info = get(repo, token)
    hist["assets"] = assets
    hist["release_downloads"][today] = sum(assets.values())
    hist["stars"][today] = info.get("stargazers_count", 0)

    totals = {
        "clones": sum(v["count"] for v in hist["clones"].values()),
        "views": sum(v["count"] for v in hist["views"].values()),
        "release": sum(assets.values()),
        "stars": info.get("stargazers_count", 0),
    }
    totals["downloads"] = totals["clones"] + totals["release"]

    write_json(hist_path, hist)
    badge(a.out, "downloads", "downloads", totals["downloads"], "blue")
    badge(a.out, "clones", "clones", totals["clones"], "blue")
    badge(a.out, "views", "views", totals["views"], "informational")
    badge(a.out, "release-downloads", "release downloads", totals["release"], "blue")
    write_readme(a.out, a.repo, hist, totals, today)
    print("downloads %d (clones %d, release files %d), views %d, stars %d" % (totals["downloads"], totals["clones"], totals["release"], totals["views"], totals["stars"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
