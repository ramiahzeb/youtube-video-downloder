const form = document.querySelector("#lookup-form");
const input = document.querySelector("#video-url");
const message = document.querySelector("#message");
const results = document.querySelector("#results");
const thumbnail = document.querySelector("#thumbnail");
const videoTitle = document.querySelector("#video-title");
const duration = document.querySelector("#duration");
const formatCount = document.querySelector("#format-count");
const formatList = document.querySelector("#format-list");
const qualityPills = document.querySelector("#quality-pills");
const submitButton = form.querySelector("button");
const tabs = document.querySelectorAll(".tab");

let currentUrl = "";
let currentFormats = [];
let activeFilter = "all";

const typeLabels = {
  video_with_audio: "Video + Audio",
  video_only: "Video only",
  audio_only: "Audio only",
};

function setLoading(isLoading) {
  submitButton.disabled = isLoading;
  submitButton.classList.toggle("is-loading", isLoading);
}

function showMessage(text) {
  message.textContent = text;
  message.classList.remove("hidden");
}

function hideMessage() {
  message.textContent = "";
  message.classList.add("hidden");
}

function showEmptyState(text) {
  formatList.innerHTML = `<div class="empty-state">${text}</div>`;
}

function renderQualityPills(qualities) {
  qualityPills.innerHTML = "";
  qualities.forEach((quality) => {
    const pill = document.createElement("span");
    pill.textContent = quality;
    qualityPills.appendChild(pill);
  });

  const audioPill = document.createElement("span");
  audioPill.textContent = "Audio only";
  qualityPills.appendChild(audioPill);
}

function formatCodecLabel(format) {
  const video = format.vcodec === "none" ? "No video" : format.vcodec;
  const audio = format.acodec === "none" ? "No audio" : format.acodec;
  return `${video} / ${audio}`;
}

function recommendedBadge(format) {
  if (!format.isRecommended) {
    return "";
  }

  return `<span class="recommend-badge">Recommended</span>`;
}

function mergeHint(format) {
  if (format.willMergeAudio) {
    return `<div class="merge-hint">Downloads as merged MP4 with best audio</div>`;
  }

  if (format.type === "video_with_audio") {
    return `<div class="merge-hint">Ready as a single video file</div>`;
  }

  return `<div class="merge-hint">Audio-only download</div>`;
}

function renderFormats() {
  const visibleFormats = currentFormats.filter((format) => {
    return activeFilter === "all" || format.type === activeFilter;
  });

  formatList.innerHTML = "";

  if (!visibleFormats.length) {
    showEmptyState("No formats match this filter.");
    return;
  }

  visibleFormats.forEach((format) => {
    const row = document.createElement("article");
    row.className = "format-row";

    row.innerHTML = `
      <div>
        <div class="quality-name">${format.quality}</div>
        ${recommendedBadge(format)}
        <div class="format-details">${format.extension}${format.fps ? ` &middot; ${format.fps} fps` : ""}</div>
      </div>
      <div>
        <span class="type-badge ${format.type}">${typeLabels[format.type]}</span>
        ${mergeHint(format)}
        <div class="format-codecs">${formatCodecLabel(format)}</div>
      </div>
      <div class="format-details">${format.size}<br />Format ${format.formatId}</div>
      <button class="download-button" type="button" data-format-id="${format.formatId}">
        ${format.type === "audio_only" ? "Download audio" : "Download MP4"}
      </button>
    `;

    formatList.appendChild(row);
  });
}

function renderVideo(data) {
  currentFormats = data.formats;
  thumbnail.src = data.thumbnail || "";
  thumbnail.alt = data.title ? `${data.title} thumbnail` : "Video thumbnail";
  videoTitle.textContent = data.title;
  duration.textContent = `Duration: ${data.duration}`;
  formatCount.textContent = `${data.formats.length} formats`;

  renderQualityPills(data.qualities);
  renderFormats();
  results.classList.remove("hidden");
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "Request failed.");
  }
  return payload;
}

function filenameFromDisposition(disposition) {
  if (!disposition) {
    return "download.mp4";
  }

  const match = disposition.match(/filename="?([^"]+)"?/i);
  return match ? match[1] : "download.mp4";
}

async function errorFromResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const payload = await response.json();
    return payload.error || "Download failed.";
  }

  return "Download failed.";
}

async function downloadSelectedFormat(formatId) {
  const response = await fetch("/api/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url: currentUrl, formatId }),
  });

  if (!response.ok) {
    throw new Error(await errorFromResponse(response));
  }

  const blob = await response.blob();
  const downloadUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = downloadUrl;
  link.download = filenameFromDisposition(response.headers.get("content-disposition"));
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(downloadUrl);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  currentUrl = input.value.trim();

  hideMessage();
  results.classList.add("hidden");
  setLoading(true);

  try {
    const data = await postJson("/api/info", { url: currentUrl });
    renderVideo(data);
  } catch (error) {
    showMessage(error.message);
  } finally {
    setLoading(false);
  }
});

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    activeFilter = tab.dataset.filter;
    tabs.forEach((item) => item.classList.toggle("active", item === tab));
    renderFormats();
  });
});

formatList.addEventListener("click", async (event) => {
  const button = event.target.closest(".download-button");
  if (!button) {
    return;
  }

  const originalText = button.textContent.trim();
  button.disabled = true;
  button.textContent = "Preparing...";
  hideMessage();

  try {
    await downloadSelectedFormat(button.dataset.formatId);
  } catch (error) {
    showMessage(error.message);
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
});
