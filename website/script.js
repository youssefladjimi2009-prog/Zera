const defaultRepository = "youssefladjimi2009-prog/Zera";
const sourceRepository = inferSourceRepository();
const sourceRepositoryUrl = `https://github.com/${sourceRepository}`;
const latestReleaseUrl = `${sourceRepositoryUrl}/releases/latest`;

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
    release: "Release details",
    description: "Download the official Setup.exe installer. It will always point to the latest GitHub Release for this project.",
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
    description: "Choose the Apple silicon or Intel app archive. Unzip it and move Zera.app to Applications. Source setup is available below.",
    release: "View source on GitHub",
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
    description: "The portable archive targets Linux x86_64. Extract it, then open the folder and run ./run-zera.sh. Source setup is available below.",
    release: "View source on GitHub",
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
  const windowsDownload = document.querySelector("#download-windows .download-button");
  if (windowsDownload) {
    const installer = "Zera-Windows-Setup.exe";
    windowsDownload.href = `${latestReleaseUrl}/download/${installer}`;
  }
}

const tabs = [...document.querySelectorAll(".platform-tab")];
const panel = document.getElementById("install-panel");
const copyButton = document.getElementById("copy-command");
const copyStatus = document.getElementById("copy-status");
let selectedPlatform = "windows";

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
  releaseLink.href = name === "windows" ? latestReleaseUrl : sourceRepositoryUrl;
  for (const platformName of Object.keys(platforms)) {
    document.getElementById(`download-${platformName}`).hidden = platformName !== name;
  }
  document.getElementById("release-link").href = name === "windows" ? latestReleaseUrl : sourceRepositoryUrl;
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
