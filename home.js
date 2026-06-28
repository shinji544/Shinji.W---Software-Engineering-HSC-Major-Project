let currentTab = "pending";
let browseItems = [];
let currentTypeFilter = "";
let currentItemType = "lost";
let taggedEmails = [];
let currentUserEmail = null;

document.addEventListener("DOMContentLoaded", async () => {
  const res = await fetch("/api/session");
  const data = await res.json();
  currentUserEmail = data.email;

  loadPendingItems();
  initTagInput();
});

function switchTab(tab) {
  currentTab = tab;
  document.getElementById("tab-pending").classList.toggle("active", tab === "pending");
  document.getElementById("tab-browse").classList.toggle("active", tab === "browse");
  document.getElementById("panel-pending").classList.toggle("hidden", tab !== "pending");
  document.getElementById("panel-browse").classList.toggle("hidden", tab !== "browse");
  if (tab === "pending") loadPendingItems();
  else loadBrowseItems();
}

async function loadPendingItems() {
  const grid = document.getElementById("pending-grid");
  grid.innerHTML = '<div class="loading">Loading your items…</div>';
  try {
    const res = await fetch("/api/my-items");
    if (res.status === 401) { window.location.href = "/"; return; }
    const items = await res.json();
    renderPendingCards(items);
  } catch {
    grid.innerHTML = '<div class="empty-state">Failed to load items. Please refresh.</div>';
  }
}

function renderPendingCards(items) {
  const grid = document.getElementById("pending-grid");
  if (!items.length) {
    grid.innerHTML = '<div class="empty-state">You haven\'t reported any items yet.<br>Use the button below to report a missing item.</div>';
    return;
  }
  grid.innerHTML = items.map(item => `
    <div class="item-card">
      <div class="card-image">
        ${item.image_url
          ? `<img src="${escHtml(item.image_url)}" alt="${escHtml(item.name)}"
               onerror="this.parentElement.innerHTML='<span class=card-image-placeholder>${escHtml(item.name)}</span>'" />`
          : `<span class="card-image-placeholder">${escHtml(item.name)}</span>`}
      </div>
      <div class="card-body">
        <div class="card-title">${escHtml(item.name)}</div>
        <div class="card-tags">
          <span class="tag tag-category">${escHtml(item.category)}</span>
          <span class="tag tag-${item.type}">${cap(item.type)}</span>
        </div>
        <div class="card-desc">${escHtml(item.description)}</div>
        <div class="card-meta">
          <div class="card-meta-row">${iconPin()} ${escHtml(item.location)}</div>
          <div class="card-meta-row">${iconCal()} ${formatDate(item.date_reported)}</div>
        </div>
        ${item.tags && item.tags.length
          ? `<div class="card-tags" style="margin-top:4px;">
               ${item.tags.map(e => `<span class="tag-badge">${iconTag()} ${escHtml(e)}</span>`).join("")}
             </div>`
          : ""}
      </div>
      <div class="card-footer">
        ${statusBanner(item.status)}
        ${actionButtons(item)}
      </div>
    </div>
  `).join("");
}

function statusBanner(status) {
  if (status === "pending") return `
    <div class="status-banner status-pending">
      <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="10" cy="10" r="7"/><polyline points="10,6 10,10 13,12"/>
      </svg>Pending
    </div>`;
  if (status === "found") return `
    <div class="status-banner status-found">
      <div style="display:flex;align-items:center;gap:6px;">
        <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.5">
          <circle cx="10" cy="10" r="7"/><polyline points="6,10 9,13 14,7"/>
        </svg>Found!
      </div>
      <span class="status-found-sub">Claim at the office</span>
    </div>`;
  if (status === "claimed") return `<div class="status-banner status-claimed">✓ Claimed</div>`;
  return "";
}

function actionButtons(item) {
  if (item.status === "pending") return `
    <button class="card-action-btn" onclick="updateStatus(${item.id}, 'found')">
      <svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.5">
        <circle cx="10" cy="10" r="7"/><polyline points="6,10 9,13 14,7"/>
      </svg>MARK AS FOUND
    </button>
    <button class="card-action-btn danger" onclick="deleteItem(${item.id})">DELETE</button>`;
  if (item.status === "found") return `
    <button class="card-action-btn" onclick="updateStatus(${item.id}, 'claimed')">MARK AS CLAIMED</button>
    <button class="card-action-btn danger" onclick="deleteItem(${item.id})">DELETE</button>`;
  if (item.status === "claimed") return `
    <button class="card-action-btn danger" onclick="deleteItem(${item.id})">DELETE</button>`;
  return "";
}

async function updateStatus(itemId, newStatus) {
  const res = await fetch(`/api/items/${itemId}/status`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: newStatus })
  });
  const data = await res.json();
  if (data.success) loadPendingItems();
  else alert(data.message || "Failed to update status.");
}

async function deleteItem(itemId) {
  if (!confirm("Are you sure you want to delete this item report?")) return;
  const res = await fetch(`/api/items/${itemId}`, { method: "DELETE" });
  const data = await res.json();
  if (data.success) loadPendingItems();
  else alert(data.message || "Failed to delete item.");
}

async function loadBrowseItems() {
  const grid = document.getElementById("browse-grid");
  grid.innerHTML = '<div class="loading">Loading items…</div>';
  try {
    const res = await fetch("/api/items");
    browseItems = await res.json();
    renderBrowseCards(browseItems);
  } catch {
    grid.innerHTML = '<div class="empty-state">Failed to load items. Please refresh.</div>';
  }
}

function filterBrowse() {
  const search = document.getElementById("searchInput").value.toLowerCase();
  const category = document.getElementById("categoryFilter").value;
  const filtered = browseItems.filter(item => {
    const matchSearch = !search ||
      item.name.toLowerCase().includes(search) ||
      item.description.toLowerCase().includes(search) ||
      item.location.toLowerCase().includes(search);
    const matchCat = !category || item.category === category;
    const matchType = !currentTypeFilter || item.type === currentTypeFilter;
    return matchSearch && matchCat && matchType;
  });
  renderBrowseCards(filtered);
}

function setTypeFilter(type, btn) {
  currentTypeFilter = type;
  document.querySelectorAll(".toggle-btn").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  filterBrowse();
}

function renderBrowseCards(items) {
  const grid = document.getElementById("browse-grid");
  const count = document.getElementById("resultsCount");
  count.textContent = `Showing ${items.length} item${items.length !== 1 ? "s" : ""}`;

  if (!items.length) {
    grid.innerHTML = '<div class="empty-state">No items match your search.</div>';
    return;
  }

  grid.innerHTML = items.map(item => {
    const isTaggedMe = item.tagged_me;
    return `
      <div class="browse-card ${isTaggedMe ? "tagged-me" : ""}"
           onclick="openDetail(${item.id})" style="cursor:pointer;">
        ${isTaggedMe ? `<div class="tagged-me-banner">
          <svg width="13" height="13" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>
          </svg>
          YOU HAVE BEEN TAGGED IN THIS ITEM
        </div>` : ""}
        <div class="browse-card-header">
          <div class="browse-card-title">${escHtml(item.name)}</div>
          <span class="tag tag-${item.type}">${item.type}</span>
        </div>
        <div class="card-tags" style="margin-bottom:10px;">
          <span class="tag tag-category">${escHtml(item.category)}</span>
        </div>
        <div class="card-desc" style="margin-bottom:10px;">${escHtml(item.description)}</div>
        <div class="card-meta">
          <div class="card-meta-row">${iconPin()} ${escHtml(item.location)}</div>
          <div class="card-meta-row">${iconCal()} ${formatDate(item.date_reported)}</div>
        </div>
        ${item.tags && item.tags.length
          ? `<div class="card-tags" style="margin-top:8px;">
               ${item.tags.map(e => `<span class="tag-badge">${iconTag()} ${escHtml(e)}</span>`).join("")}
             </div>`
          : ""}
      </div>`;
  }).join("");
}

async function openDetail(itemId) {
  const res = await fetch(`/api/items/${itemId}`);
  if (!res.ok) return;
  const item = await res.json();

  document.getElementById("detailName").textContent = item.name;

  document.getElementById("detailTags").innerHTML = `
    <span class="tag tag-category">${escHtml(item.category)}</span>
    <span class="tag tag-${item.type}" style="margin-left:4px;">${cap(item.type)}</span>`;

  const imgEl = document.getElementById("detailImage");
  imgEl.innerHTML = item.image_url
    ? `<img src="${escHtml(item.image_url)}" alt="${escHtml(item.name)}"
         onerror="this.parentElement.textContent='No image available'" />`
    : "No image available";

  document.getElementById("detailCategory").textContent = item.category;
  document.getElementById("detailLocation").textContent = item.location;
  document.getElementById("detailDate").textContent = formatDate(item.date_reported);
  document.getElementById("detailStatus").textContent = cap(item.status);
  document.getElementById("detailDescription").textContent = item.description;
  document.getElementById("detailReporter").textContent = item.contact_email;
  document.getElementById("detailContactName").textContent = item.contact_name || "—";
  document.getElementById("detailTaggedUsers").textContent =
    item.tags && item.tags.length ? item.tags.join(", ") : "None";

  document.getElementById("detailOverlay").classList.remove("hidden");
}

function closeDetail() {
  document.getElementById("detailOverlay").classList.add("hidden");
}

function closeDetailOutside(e) {
  if (e.target === document.getElementById("detailOverlay")) closeDetail();
}

function openModal() {
  document.getElementById("modalOverlay").classList.remove("hidden");
  document.getElementById("modalDate").value = getTodayDateString();
  document.getElementById("modalError").textContent = "";
}

function closeModal() {
  document.getElementById("modalOverlay").classList.add("hidden");
  resetModal();
}

function closeModalOutside(e) {
  if (e.target === document.getElementById("modalOverlay")) closeModal();
}

function resetModal() {
  ["modalName", "modalDescription", "modalContactName", "modalImageUrl"].forEach(id => {
    document.getElementById(id).value = "";
  });
  document.getElementById("modalCategory").selectedIndex = 0;
  document.getElementById("modalLocation").selectedIndex = 0;
  document.getElementById("modalError").textContent = "";
  taggedEmails = [];
  renderTagChips();
  setItemType("lost");
}

function setItemType(type) {
  currentItemType = type;
  document.getElementById("typeLost").classList.toggle("active", type === "lost");
  document.getElementById("typeFound").classList.toggle("active", type === "found");
}

async function submitReport() {
  const name = document.getElementById("modalName").value.trim();
  const category = document.getElementById("modalCategory").value;
  const description = document.getElementById("modalDescription").value.trim();
  const location = document.getElementById("modalLocation").value;
  const date_reported = document.getElementById("modalDate").value;
  const contact_name = document.getElementById("modalContactName").value.trim();
  const image_url = document.getElementById("modalImageUrl").value.trim();
  const error = document.getElementById("modalError");

  if (!name || !category || !description || !location || !date_reported) {
    error.textContent = "Please fill in all required fields.";
    return;
  }

  const res = await fetch("/api/items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      type: currentItemType,
      name, category, description, location,
      date_reported, contact_name,
      image_url: image_url || "",
      tags: taggedEmails
    })
  });

  const data = await res.json();
  if (data.success) {
    closeModal();
    if (currentTab === "pending") loadPendingItems();
    else loadBrowseItems();
  } else {
    error.textContent = data.message || "Failed to submit report.";
  }
}

function initTagInput() {
  const input = document.getElementById("tagInput");
  const dropdown = document.getElementById("tagDropdown");
  const wrap = document.getElementById("tagInputWrap");

  wrap.addEventListener("click", () => input.focus());

  let debounceTimer;
  input.addEventListener("input", () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => searchUsers(input.value), 250);
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      const val = input.value.trim().toLowerCase();
      if (val) addTag(val);
    }
    if (e.key === "Backspace" && input.value === "" && taggedEmails.length) {
      taggedEmails.pop();
      renderTagChips();
    }
    if (e.key === "Escape") {
      dropdown.classList.add("hidden");
    }
  });

  document.addEventListener("click", (e) => {
    if (!wrap.contains(e.target) && !dropdown.contains(e.target)) {
      dropdown.classList.add("hidden");
    }
  });
}

async function searchUsers(q) {
  const dropdown = document.getElementById("tagDropdown");
  if (q.length < 2) { dropdown.classList.add("hidden"); return; }

  const res = await fetch(`/api/users/search?q=${encodeURIComponent(q)}`);
  const emails = await res.json();

  const filtered = emails.filter(e => !taggedEmails.includes(e));

  if (!filtered.length) { dropdown.classList.add("hidden"); return; }

  dropdown.innerHTML = filtered.map(email =>
    `<div class="tag-dropdown-item" onclick="addTag('${escHtml(email)}')">${escHtml(email)}</div>`
  ).join("");
  dropdown.classList.remove("hidden");
}

function addTag(email) {
  email = email.toLowerCase().trim();
  if (!email || taggedEmails.includes(email)) return;
  taggedEmails.push(email);
  renderTagChips();
  document.getElementById("tagInput").value = "";
  document.getElementById("tagDropdown").classList.add("hidden");
}

function removeTag(email) {
  taggedEmails = taggedEmails.filter(e => e !== email);
  renderTagChips();
}

function renderTagChips() {
  document.getElementById("tagChips").innerHTML = taggedEmails.map(email =>
    `<span class="tag-chip">
      ${escHtml(email)}
      <button class="tag-chip-remove" onclick="removeTag('${escHtml(email)}')" type="button">×</button>
    </span>`
  ).join("");
}

function escHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function cap(str) { return str.charAt(0).toUpperCase() + str.slice(1); }
function getTodayDateString() { return new Date().toISOString().split("T")[0]; }
function formatDate(dateStr) {
  if (!dateStr) return "";
  const [y, m, d] = dateStr.split("-");
  return `${d}/${m}/${y}`;
}
function iconPin() {
  return `<svg width="13" height="13" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2">
    <path d="M10 2a6 6 0 016 6c0 4-6 10-6 10S4 12 4 8a6 6 0 016-6z"/><circle cx="10" cy="8" r="2"/>
  </svg>`;
}
function iconCal() {
  return `<svg width="13" height="13" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2">
    <rect x="3" y="4" width="14" height="13" rx="2"/><line x1="3" y1="8" x2="17" y2="8"/>
    <line x1="7" y1="2" x2="7" y2="6"/><line x1="13" y1="2" x2="13" y2="6"/>
  </svg>`;
}
function iconTag() {
  return `<svg width="11" height="11" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.5">
    <path d="M12 2L2 7l10 5 10-5-10-5z"/>
  </svg>`;
}