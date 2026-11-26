#!/usr/bin/env python3
"""
generate-index-html.py

Fetches the file tree of igiteam/shlist from GitHub, keeps only bash scripts,
and writes a self-contained index.html (a static version of TreeGit).

Environment:
  GITHUB_TOKEN   optional; raises the API rate limit if set.
  TARGET_REPO    optional; defaults to igiteam/shlist.
"""

import json
import os
import sys
import urllib.request
import urllib.error

# ----------------------------- configuration ------------------------------

OWNER, REPO = (os.environ.get("TARGET_REPO", "igiteam/shlist").split("/", 1) + [None])[:2]
if not REPO:
    OWNER, REPO = "igiteam", "shlist"

API = "https://api.github.com"
PREVIEW = "https://htmlpreview.github.io/?"
RAW = "https://raw.githubusercontent.com/"

# Only show these extensions (bash scripts).
BASH_EXTS = (".sh", ".bash", ".command", ".zsh")

OUTPUT = "index.html"


# ----------------------------- GitHub helpers -----------------------------

def gh(url: str):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "treegit-static-generator",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        sys.exit(f"GitHub API error {e.code} for {url}\n{body}")
    except urllib.error.URLError as e:
        sys.exit(f"Network error for {url}: {e.reason}")


def fetch_tree(owner: str, repo: str):
    info = gh(f"{API}/repos/{owner}/{repo}")
    branch = info.get("default_branch") or "main"
    tree = gh(f"{API}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1")
    return branch, tree


def keep_bash_only(nodes):
    kept = []
    for n in nodes or []:
        path = n.get("path", "")
        typ = n.get("type")
        if typ == "blob":
            if path.lower().endswith(BASH_EXTS):
                kept.append({"path": path, "type": "file"})
        elif typ == "tree":
            # keep directory; descendants are filtered independently
            kept.append({"path": path, "type": "dir"})
    return kept


# ----------------------------- HTML template ------------------------------

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__TITLE__</title>

<meta name="description" content="Browse the bash scripts in __OWNER__/__REPO__ as a file tree.">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f5f5f5" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#161b22" media="(prefers-color-scheme: dark)">

<meta property="og:type" content="website">
<meta property="og:title" content="__TITLE__">
<meta property="og:description" content="Browse the bash scripts in __OWNER__/__REPO__ as a file tree.">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="__TITLE__">
<meta name="twitter:description" content="Browse the bash scripts in __OWNER__/__REPO__ as a file tree.">

<style>
  :root { color-scheme: light dark; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 13px; line-height: 1.5;
    background: #fff; color: #111;
  }

  #bar {
    position: sticky; top: 0; z-index: 10;
    background: #f5f5f5; border-bottom: 1px solid #ddd;
    padding: 6px 8px; display: flex; gap: 8px; align-items: center;
    font-size: 12px; overflow-x: auto; overflow-y: hidden;
    white-space: nowrap; -webkit-overflow-scrolling: touch; scrollbar-width: thin;
  }
  #bar > * { flex: 0 0 auto; }
  #bar input {
    font: inherit; padding: 3px 6px; border: 1px solid #bbb;
    border-radius: 3px; flex: 1 1 480px; min-width: 180px;
  }
  #bar button {
    font: inherit; padding: 3px 10px; border: 1px solid #bbb;
    background: #fff; cursor: pointer; border-radius: 3px; white-space: nowrap;
  }
  #bar button:hover { background: #eee; }
  #bar button:disabled { opacity: 0.4; cursor: default; background: #fff; }
  #bar button:disabled:hover { background: #fff; }
  #bar button.flash { background: #238636; border-color: #2ea043; color: #fff; }

  @media (prefers-color-scheme: dark) {
    body { background: #0d1117; color: #e6edf3; }
    #bar { background: #161b22; border-color: #30363d; }
    #bar input { background: #0d1117; color: #e6edf3; border-color: #30363d; }
    #bar button { background: #21262d; color: #e6edf3; border-color: #30363d; }
    #bar button:hover { background: #30363d; }
    #bar button:disabled { background: #21262d; }
    #bar button:disabled:hover { background: #21262d; }
    #status { color: #8b949e; }
    #tree .folder { color: #58a6ff; }
    #tree .file { color: #e6edf3; }
    .dim { color: #6e7681; }
  }

  #status { padding: 6px 8px; color: #666; }
  #tree { padding: 0 8px 40px; white-space: pre; }
  #tree .folder { color: #0550ae; }
  #tree .file { color: #111; }
  #tree a { color: inherit; text-decoration: none; }
  #tree a:hover { text-decoration: underline; }
  #tree .row { display: inline-block; padding: 0 2px; cursor: pointer; }
  #tree .row.selected { text-decoration: underline; text-underline-offset: 2px; }
  .dim { color: #999; }
</style>
</head>
<body>

<div id="bar">
  <input id="filter" type="text" placeholder="Filter scripts…" />
  <button id="toggle">Links: off</button>
  <button id="copyRaw" disabled>Copy Raw</button>
  <button id="openRaw" disabled>Open Raw</button>
</div>
<div id="status"></div>
<div id="tree"></div>

<script>
(function () {
  "use strict";

  const OWNER = __OWNER_JSON__;
  const REPO = __REPO_JSON__;
  const BRANCH = __BRANCH_JSON__;
  const FILES = __FILES_JSON__;   // [{path, type}]

  const RAW = "https://raw.githubusercontent.com/";
  const GH = "https://github.com/";

  const filterEl = document.getElementById("filter");
  const toggleBtn = document.getElementById("toggle");
  const copyRawBtn = document.getElementById("copyRaw");
  const openRawBtn = document.getElementById("openRaw");
  const statusEl = document.getElementById("status");
  const treeEl = document.getElementById("tree");

  let linksOn = false;
  let selectedPath = null;
  let selectedIsDir = false;
  let filterText = "";

  function setStatus(msg) { statusEl.textContent = msg || ""; }

  function rawFileUrl(path) {
    return RAW + OWNER + "/" + REPO + "/" + BRANCH + "/" + encodeURIComponent(path).replace(/%2F/g, "/");
  }
  function ghBlobUrl(path) {
    return GH + OWNER + "/" + REPO + "/blob/" + BRANCH + "/" + encodeURIComponent(path).replace(/%2F/g, "/");
  }

  function setRawButtons(enabled) {
    copyRawBtn.disabled = !enabled;
    openRawBtn.disabled = !enabled;
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", "");
      ta.style.position = "fixed"; ta.style.top = "-1000px"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  function flash(btn, text) {
    const orig = btn.textContent;
    btn.textContent = text; btn.classList.add("flash");
    setTimeout(function () { btn.textContent = orig; btn.classList.remove("flash"); }, 1200);
  }

  function buildTree(items) {
    const root = { name: "", type: "dir", children: {} };
    items.forEach(function (it) {
      const parts = it.path.split("/");
      let node = root;
      parts.forEach(function (part, i) {
        if (!node.children[part]) {
          node.children[part] = {
            name: part,
            type: (i === parts.length - 1) ? it.type : "dir",
            children: {}
          };
        }
        node = node.children[part];
      });
    });
    return root;
  }

  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function matchesFilter(path) {
    if (!filterText) return true;
    return path.toLowerCase().indexOf(filterText) !== -1;
  }

  function render() {
    const root = buildTree(FILES);
    const out = [];

    function walk(node, depth, prefixPath) {
      const names = Object.keys(node.children).sort(function (a, b) {
        const ca = node.children[a], cb = node.children[b];
        if (ca.type !== cb.type) return ca.type === "dir" ? -1 : 1;
        return a.localeCompare(b);
      });

      names.forEach(function (name, idx) {
        const child = node.children[name];
        const isLast = idx === names.length - 1;
        const fullPath = prefixPath ? prefixPath + "/" + name : name;

        // If a filter is active, hide dirs with no matching descendants.
        if (filterText) {
          const anyMatch = FILES.some(function (f) {
            return f.path.indexOf(fullPath) === 0 && matchesFilter(f.path);
          });
          if (!anyMatch) return;
        }

        const indent = "  ".repeat(depth);
        const branchChar = depth === 0 ? "" : (isLast ? "└─ " : "├─ ");

        const label = child.type === "dir"
          ? '<span class="folder">' + escapeHtml(name) + "/</span>"
          : '<span class="file">' + escapeHtml(name) + "</span>";

        const rowClass = "row" + (selectedPath === fullPath ? " selected" : "");
        const dataAttr = ' data-path="' + escapeHtml(fullPath) + '" data-isdir="' + (child.type === "dir" ? "1" : "0") + '"';

        let inner = label;
        if (linksOn) {
          const href = child.type === "dir" ? ghBlobUrl(fullPath).replace("/blob/", "/tree/") : ghBlobUrl(fullPath);
          inner = '<a href="' + href + '" target="_blank" rel="noopener noreferrer">' + label + "</a>";
        }

        out.push(indent + branchChar + '<span class="' + rowClass + '"' + dataAttr + ">" + inner + "</span>");

        if (child.type === "dir" && Object.keys(child.children).length) {
          walk(child, depth + 1, fullPath);
        }
      });
    }

    walk(root, 0, "");
    treeEl.innerHTML = out.join("\n") || '<span class="dim">(no scripts match)</span>';
  }

  treeEl.addEventListener("click", function (e) {
    const row = e.target.closest(".row");
    if (!row) return;
    const path = row.getAttribute("data-path");
    const isDir = row.getAttribute("data-isdir") === "1";

    if (linksOn && e.target.tagName === "A") {
      selectedPath = path; selectedIsDir = isDir;
      highlightSelected();
      return;
    }

    if (selectedPath === path) { selectedPath = null; selectedIsDir = false; }
    else { selectedPath = path; selectedIsDir = isDir; }
    highlightSelected();
  });

  function highlightSelected() {
    treeEl.querySelectorAll(".row.selected").forEach(function (el) {
      el.classList.remove("selected");
    });
    if (selectedPath) {
      treeEl.querySelectorAll(".row").forEach(function (el) {
        if (el.getAttribute("data-path") === selectedPath) el.classList.add("selected");
      });
    }
    setRawButtons(!!selectedPath && !selectedIsDir);
  }

  function currentRawTarget() {
    if (selectedPath && !selectedIsDir) return rawFileUrl(selectedPath);
    return null;
  }

  copyRawBtn.addEventListener("click", async function () {
    const t = currentRawTarget();
    if (!t) return;
    const ok = await copyText(t);
    if (ok) flash(copyRawBtn, "Copied!");
    else window.prompt("Copy this URL:", t);
  });

  openRawBtn.addEventListener("click", function () {
    const t = currentRawTarget();
    if (!t) return;
    window.open(t, "_blank", "noopener,noreferrer");
  });

  toggleBtn.addEventListener("click", function () {
    linksOn = !linksOn;
    toggleBtn.textContent = "Links: " + (linksOn ? "on" : "off");
    render();
  });

  filterEl.addEventListener("input", function () {
    filterText = filterEl.value.trim().toLowerCase();
    render();
  });

  setStatus(FILES.length + " scripts in " + OWNER + "/" + REPO + " (" + BRANCH + ")");
  render();
})();
</script>
</body>
</html>
"""


# ----------------------------- main ---------------------------------------

def main():
    branch, tree = fetch_tree(OWNER, REPO)

    files = keep_bash_only(tree.get("tree"))
    # Drop empty directories (dirs with no surviving bash descendants).
    file_paths = [f["path"] for f in files if f["type"] == "file"]
    files = [
        f for f in files
        if f["type"] == "file" or any(p.startswith(f["path"] + "/") for p in file_paths)
    ]
    files.sort(key=lambda f: f["path"])

    title = f"{REPO} — bash scripts"

    html = (HTML_TEMPLATE
            .replace("__TITLE__", title)
            .replace("__OWNER__", OWNER)
            .replace("__REPO__", REPO)
            .replace("__OWNER_JSON__", json.dumps(OWNER))
            .replace("__REPO_JSON__", json.dumps(REPO))
            .replace("__BRANCH_JSON__", json.dumps(branch))
            .replace("__FILES_JSON__", json.dumps(files, separators=(",", ":"))))

    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(html)

    truncated = " (truncated)" if tree.get("truncated") else ""
    print(f"Wrote {OUTPUT}: {len(files)} items "
          f"({len(file_paths)} bash scripts) from {OWNER}/{REPO}@{branch}{truncated}")


if __name__ == "__main__":
    main()
