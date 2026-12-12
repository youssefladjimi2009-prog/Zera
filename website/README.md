# Zera Website

Static, dependency-free landing page for the Zera desktop assistant. All page assets are stored locally in this folder; the platform tabs and copy buttons work without a backend.

## Preview locally

From the repository root, run:

```powershell
py -m http.server 8000
```

Then open `http://localhost:8000/website/` in a browser. Stop the server with `Ctrl+C`.

## Publish with GitHub Pages

After the cross-platform Release workflow finishes successfully on `main`, `.github/workflows/website.yml` deploys the `website/` folder. In repository settings, set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. For a repository named `Zera`, the project site URL is `https://<your-github-username>.github.io/Zera/`. The page derives its repository links from that GitHub Pages URL, so release and source links follow the account that hosts it.

The release workflow publishes `Zera-Windows-Setup.exe` for Windows, `Zera-macOS-arm64.zip` and `Zera-macOS-x86_64.zip` for macOS, and `Zera-Linux-x86_64.tar.gz` for Linux x86_64. The site links directly to those stable asset names through GitHub's latest-release download URLs. macOS packages are not signed or notarized yet.
