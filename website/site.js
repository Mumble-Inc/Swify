// Public URL of the macOS release. Leave empty until a build is published.
const MACOS_DOWNLOAD_URL = "";

const link = document.getElementById("download-macos");
const note = document.getElementById("download-note");

if (MACOS_DOWNLOAD_URL) {
  link.href = MACOS_DOWNLOAD_URL;
  link.removeAttribute("aria-disabled");
  note.textContent = "macOS 13 or later. Swify never clicks or types for you.";
} else {
  link.setAttribute("aria-disabled", "true");
  link.removeAttribute("href");
  note.textContent = "macOS 13 or later. The download will appear here when a release is published.";
}
