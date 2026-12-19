const defaultRepository = "youssefladjimi2009-prog/Zera";
const sourceRepository = inferSourceRepository();
const sourceRepositoryUrl = `https://github.com/${sourceRepository}`;
const releasesUrl = `${sourceRepositoryUrl}/releases`;

function inferSourceRepository() {
  const owner = window.location.hostname.match(/^([^.]+)\.github\.io$/i)?.[1];
  const project = window.location.pathname.split("/").filter(Boolean)[0];
  if (owner && project) return `${owner}/${decodeURIComponent(project)}`;
  return defaultRepository;
}

const platforms = {
  windows: {
    tab: "tab-windows",
    label: "WINDOWS · 64-BIT",
    title: "Download Zera for Windows",
    release: "Release history",
    description: "Check for the Windows installer in the latest published release, or follow the source steps below.",
    caveat: "Downloads come from GitHub Releases. Open release details to check the version and published checksums.",
    commands: [
      "git clone https://github.com/youssefladjimi2009-prog/Zera.git",
      "cd Zera",
      "py -3.14 -m venv .venv",
      ".\\.venv\\Scripts\\python.exe -m pip install --upgrade pip",
      ".\\.venv\\Scripts\\python.exe setup.py",
      ".\\.venv\\Scripts\\python.exe main.py",
    ],
    note: "The setup script installs dependencies and browser runtimes. Source setup keeps the command name <code>jarvis</code>; the assistant's display name is Zera.",
  },
  macos: {
    tab: "tab-macos",
    label: "MACOS · TERMINAL",
    title: "Download Zera for macOS",
    description: "When a build is available, choose the Apple silicon or Intel archive. Source setup is available below.",
    release: "Release history",
    caveat: "macOS downloads include separate Apple silicon and Intel apps. These builds are unsigned and may show a Gatekeeper warning.",
    commands: [
      "git clone https://github.com/youssefladjimi2009-prog/Zera.git",
      "cd Zera",
      "python3.14 -m venv .venv",
      ".venv/bin/python -m pip install --upgrade pip",
      ".venv/bin/python setup.py",
      ".venv/bin/python main.py",
    ],
    note: "Allow Accessibility and Screen Recording in macOS Settings only if you use the related computer-control or capture features. Safari automation can optionally install WebKit.",
  },
  linux: {
    tab: "tab-linux",
    label: "LINUX · BASH",
    title: "Download Zera for Linux",
    description: "Check for the Linux x86_64 archive in the latest published release, or follow the source steps below.",
    release: "Release history",
    caveat: "The Linux archive targets x86_64. Desktop automation works best on X11/Xorg; Wayland restricts cross-app controls.",
    commands: [
      "git clone https://github.com/youssefladjimi2009-prog/Zera.git",
      "cd Zera",
      "python3.14 -m venv .venv",
      ".venv/bin/python -m pip install --upgrade pip",
      ".venv/bin/python setup.py",
      ".venv/bin/python main.py",
    ],
    note: "Optional system tools provide volume (pactl), brightness (brightnessctl), reminders (systemd-run or at) and URL opening (xdg-open).",
  },
};

function updateRepositoryLinks() {
  const oldRepositoryUrl = "https://github.com/youssefladjimi2009-prog/Zera";
  for (const link of document.querySelectorAll('a[href^="https://github.com/"]')) {
    if (link.href.startsWith(oldRepositoryUrl)) {
      link.href = link.href.replace(oldRepositoryUrl, sourceRepositoryUrl);
    }
  }
  for (const platform of Object.values(platforms)) {
    platform.commands = platform.commands.map((command) => command
      .replace("https://github.com/youssefladjimi2009-prog/Zera.git", `${sourceRepositoryUrl}.git`)
      .replace("cd Zera", `cd ${sourceRepository.split("/").at(-1)}`));
  }
  document.getElementById("release-link").href = releasesUrl;
}

const tabs = [...document.querySelectorAll(".platform-tab")];
const panel = document.getElementById("install-panel");
const copyButton = document.getElementById("copy-command");
const copyStatus = document.getElementById("copy-status");
let selectedPlatform = "windows";
let releaseState = "checking";
const availableAssets = new Map();

function updateDownloads() {
  const buttons = [...document.querySelectorAll(`#download-${selectedPlatform} [data-asset]`)];
  let count = 0;
  for (const button of buttons) {
    const url = availableAssets.get(button.dataset.asset);
    button.hidden = !url;
    if (url) {
      button.href = url;
      count += 1;
    } else {
      button.removeAttribute("href");
    }
  }
  for (const name of Object.keys(platforms)) {
    document.getElementById(`download-${name}`).hidden = name !== selectedPlatform || count === 0;
  }
  const status = document.getElementById("download-status");
  status.hidden = count > 0;
  status.textContent = releaseState === "checking" ? "Checking published builds…"
    : releaseState === "error" ? "Build availability could not be checked. View release history or use the source steps below."
    : "No published build for this platform yet. View release history or use the source steps below.";
}

async function checkPublishedBuilds() {
  try {
    const response = await fetch(`https://api.github.com/repos/${sourceRepository}/releases/latest`);
    if (response.status === 404) {
      releaseState = "empty";
    } else {
      if (!response.ok) throw new Error("Release lookup failed");
      const release = await response.json();
      for (const asset of release.assets || []) {
        if (asset.name && asset.browser_download_url) {
          availableAssets.set(asset.name, asset.browser_download_url);
        }
      }
      releaseState = "ready";
    }
  } catch {
    releaseState = "error";
  }
  updateDownloads();
}

function selectPlatform(name) {
  const info = platforms[name];
  if (!info) return;
  selectedPlatform = name;
  for (const tab of tabs) {
    const selected = tab.dataset.platform === name;
    tab.classList.toggle("active", selected);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
  }
  panel.setAttribute("aria-labelledby", info.tab);
  document.getElementById("platform-eyebrow").textContent = info.label;
  document.getElementById("platform-title").textContent = info.title;
  document.getElementById("platform-description").textContent = info.description;
  const releaseLink = document.getElementById("release-link");
  releaseLink.textContent = `${info.release} ↗`;
  releaseLink.href = releasesUrl;
  for (const platformName of Object.keys(platforms)) {
    document.getElementById(`download-${platformName}`).hidden = platformName !== name;
  }
  updateDownloads();
  document.getElementById("install-commands").textContent = info.commands.join("\n");
  document.getElementById("platform-note").innerHTML = info.note;
  const caveat = document.getElementById("platform-caveat");
  caveat.firstChild.textContent = `${info.caveat} `;
  copyStatus.textContent = "";
}

for (const tab of tabs) {
  tab.addEventListener("click", () => selectPlatform(tab.dataset.platform));
  tab.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const current = tabs.findIndex((item) => item === document.activeElement);
    const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
      : (current + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length;
    tabs[next].focus();
    selectPlatform(tabs[next].dataset.platform);
  });
}

copyButton.addEventListener("click", async () => {
  const commands = platforms[selectedPlatform].commands.join("\n");
  try {
    await navigator.clipboard.writeText(commands);
    copyStatus.textContent = "Commands copied.";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(document.getElementById("install-commands"));
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    copyStatus.textContent = "Select and copy the highlighted commands.";
  }
});

const menuToggle = document.querySelector(".menu-toggle");
const nav = document.getElementById("primary-nav");
menuToggle.addEventListener("click", () => {
  const open = menuToggle.getAttribute("aria-expanded") !== "true";
  menuToggle.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
});
nav.addEventListener("click", (event) => {
  if (event.target.closest("a")) {
    menuToggle.setAttribute("aria-expanded", "false");
    nav.classList.remove("open");
  }
});

document.getElementById("year").textContent = String(new Date().getFullYear());
updateRepositoryLinks();
selectPlatform("windows");
checkPublishedBuilds();
