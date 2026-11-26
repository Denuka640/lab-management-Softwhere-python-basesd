function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function initThemeToggle() {
    const btn = document.getElementById("btn-theme-toggle");
    if (!btn) return;

    const sunSvg = `<svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 sm:w-5 sm:h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3v1m0 16v1m8.66-10h-1M4.34 12h-1m15.07 6.07l-.7-.7M6.34 6.34l-.7-.7m12.73 0l-.7.7M6.34 17.66l-.7.7M16 12a4 4 0 11-8 0 4 4 0 018 0z"/></svg>`;
    const moonSvg = `<svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 sm:w-5 sm:h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z"/></svg>`;

    const syncIcon = () => {
        const isDark = document.documentElement.classList.contains("dark");
        btn.innerHTML = isDark ? sunSvg : moonSvg;
        btn.title = isDark ? "Switch to Light Mode" : "Switch to Dark Mode";
    };

    syncIcon();
    btn.addEventListener("click", () => {
        const isDark = document.documentElement.classList.toggle("dark");
        localStorage.setItem("labsync_theme", isDark ? "dark" : "light");
        syncIcon();
    });
}

function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const colors = {
        success: "bg-emerald-600 text-white border-emerald-700",
        error: "bg-red-600 text-white border-red-700",
        info: "bg-slate-800 dark:bg-slate-700 text-white border-slate-900 dark:border-slate-600",
        warning: "bg-amber-500 text-white border-amber-600",
    };
    const toast = document.createElement("div");
    toast.className = `px-4 py-3 rounded-xl shadow-lg border text-sm font-medium transition-opacity duration-300 ${colors[type] || colors.info}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.add("opacity-0");
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

async function apiFetch(url, options = {}) {
    const config = {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        credentials: "same-origin",
        ...options,
    };
    const res = await fetch(url, config);
    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : null;
    if (!res.ok) {
        const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
        throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return data;
}

function setupLogoutButton() {
    const btn = document.getElementById("btn-logout");
    if (!btn) return;
    btn.addEventListener("click", async () => {
        try {
            await apiFetch("/api/auth/logout", { method: "POST" });
            window.location.href = "/login";
        } catch (err) {
            showToast(err.message, "error");
        }
    });
}

function statusBadge(status) {
    const map = {
        pending: "bg-amber-100 dark:bg-amber-900/50 text-amber-800 dark:text-amber-200 border-amber-200 dark:border-amber-800",
        approved: "bg-emerald-100 dark:bg-emerald-900/50 text-emerald-800 dark:text-emerald-200 border-emerald-200 dark:border-emerald-800",
        rejected: "bg-red-100 dark:bg-red-900/50 text-red-800 dark:text-red-200 border-red-200 dark:border-red-800",
        cancelled: "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700",
    };
    const cls = map[status] || "bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300";
    return `<span class="inline-block px-2 py-0.5 rounded-full text-xs font-semibold border capitalize ${cls}">${escapeHtml(status)}</span>`;
}

async function setupPasswordModal() {
    const modal = document.getElementById("password-modal");
    if (!modal) return null;

    const title = document.getElementById("pw-modal-title");
    const subtitle = document.getElementById("pw-modal-subtitle");
    const errBox = document.getElementById("pw-modal-error");
    const currentGroup = document.getElementById("current-pw-group");
    const currentInput = document.getElementById("current-password");
    const newInput = document.getElementById("new-password");
    const confirmInput = document.getElementById("confirm-password");
    const closeBtn = document.getElementById("btn-close-pw-modal");
    const openBtn = document.getElementById("btn-open-pw-modal");
    const form = document.getElementById("change-password-form");

    let isMandatory = false;

    const openModal = (mandatory) => {
        isMandatory = mandatory;
        errBox.classList.add("hidden");
        form.reset();
        if (mandatory) {
            title.textContent = "Password Change Required";
            subtitle.textContent = "Your administrator requires you to set a new password before using the dashboard.";
            currentGroup.classList.add("hidden");
            currentInput.required = false;
            closeBtn.classList.add("hidden");
        } else {
            title.textContent = "Change Password";
            subtitle.textContent = "Enter your current password and choose a new password.";
            currentGroup.classList.remove("hidden");
            currentInput.required = true;
            closeBtn.classList.remove("hidden");
        }
        modal.classList.remove("hidden");
    };

    if (openBtn) {
        openBtn.addEventListener("click", () => openModal(false));
    }
    if (closeBtn) {
        closeBtn.addEventListener("click", () => {
            if (!isMandatory) modal.classList.add("hidden");
        });
    }

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        errBox.classList.add("hidden");
        if (newInput.value !== confirmInput.value) {
            errBox.textContent = "New password and confirmation do not match.";
            errBox.classList.remove("hidden");
            return;
        }
        try {
            await apiFetch("/api/auth/change-password", {
                method: "POST",
                body: JSON.stringify({
                    current_password: isMandatory ? null : currentInput.value,
                    new_password: newInput.value,
                }),
            });
            modal.classList.add("hidden");
            showToast("Password updated successfully.", "success");
            if (isMandatory) {
                window.location.reload();
            }
        } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove("hidden");
        }
    });

    try {
        const me = await apiFetch("/api/auth/me");
        if (me.must_change_password) {
            openModal(true);
        }
        return me;
    } catch {
        return null;
    }
}

async function initTimetablePage() {
    setupLogoutButton();

    const grid = document.getElementById("timetable-grid");
    const weekLabel = document.getElementById("week-range-label");
    const datePicker = document.getElementById("week-date-picker");
    const labSelect = document.getElementById("filter-lab");
    const batchSelect = document.getElementById("filter-batch");
    const btnPrev = document.getElementById("btn-prev-week");
    const btnCurr = document.getElementById("btn-curr-week");
    const btnNext = document.getElementById("btn-next-week");
    const btnClear = document.getElementById("btn-clear-filters");

    let currentRefDate = "";
    let prevWeekDate = "";
    let nextWeekDate = "";
    let todayDate = "";

    async function loadFilters() {
        try {
            const data = await apiFetch("/api/timetable/filters");
            data.labs.forEach((l) => {
                const opt = document.createElement("option");
                opt.value = l.lab_id;
                opt.textContent = `${l.lab_code} — ${l.lab_name}`;
                labSelect.appendChild(opt);
            });
            data.batches.forEach((b) => {
                const opt = document.createElement("option");
                opt.value = b.batch_id;
                opt.textContent = `${b.batch_code} — ${b.batch_name}`;
                batchSelect.appendChild(opt);
            });
        } catch (err) {
            showToast(err.message, "error");
        }
    }

    async function loadWeeklyTimetable(refDate = "") {
        const params = new URLSearchParams();
        if (refDate) params.set("ref_date", refDate);
        if (labSelect.value) params.set("lab_id", labSelect.value);
        if (batchSelect.value) params.set("batch_id", batchSelect.value);

        try {
            const data = await apiFetch(`/api/timetable/weekly?${params.toString()}`);
            currentRefDate = data.week_start;
            prevWeekDate = data.prev_week_date;
            nextWeekDate = data.next_week_date;
            todayDate = data.today_date;
            datePicker.value = refDate || data.week_start;
            weekLabel.textContent = `Week: ${data.week_start} (Mon) to ${data.week_end} (Sun)`;
            renderGrid(data.days, data.bookings_by_day);
        } catch (err) {
            showToast(err.message, "error");
        }
    }

    function renderGrid(days, bookingsByDay) {
        grid.innerHTML = "";
        days.forEach((day) => {
            const items = bookingsByDay[day.date] || [];
            const col = document.createElement("div");
            col.className = `rounded-xl border ${
                day.is_today
                    ? "border-indigo-400 dark:border-indigo-500 bg-indigo-50/40 dark:bg-indigo-950/20"
                    : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
            } shadow-sm flex flex-col min-h-[160px] xl:min-h-[260px]`;

            const headerHtml = `
                <div class="px-3 py-2.5 border-b ${
                    day.is_today
                        ? "border-indigo-200 dark:border-indigo-800 bg-indigo-50 dark:bg-indigo-950/50"
                        : "border-slate-100 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-800/60"
                } rounded-t-xl flex items-center justify-between">
                    <div>
                        <div class="text-xs font-bold uppercase tracking-wider ${day.is_today ? "text-indigo-700 dark:text-indigo-300" : "text-slate-700 dark:text-slate-200"}">${escapeHtml(day.day_name)}</div>
                        <div class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(day.short_date)}</div>
                    </div>
                    ${day.is_today ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-600 text-white">TODAY</span>' : ""}
                </div>
            `;

            let bodyHtml = "";
            if (items.length === 0) {
                bodyHtml = `<div class="flex-1 flex items-center justify-center p-4 text-xs text-slate-400 dark:text-slate-500 italic">No bookings</div>`;
            } else {
                bodyHtml = `<div class="p-2.5 space-y-2.5 flex-1">`;
                items.forEach((b) => {
                    const isPreset = b.booking_type === "preset";
                    const cardBorder = isPreset ? "border-l-indigo-600 dark:border-l-indigo-500" : "border-l-emerald-600 dark:border-l-emerald-500";
                    const badgeCls = isPreset
                        ? "bg-indigo-100 dark:bg-indigo-900/60 text-indigo-800 dark:text-indigo-200"
                        : "bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-200";
                    const badgeLabel = isPreset ? "Admin Preset" : "Approved Request";

                    bodyHtml += `
                        <div class="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 border-l-4 ${cardBorder} bg-white dark:bg-slate-800/90 shadow-xs">
                            <div class="flex items-center justify-between gap-1 mb-1">
                                <span class="text-xs font-bold text-slate-900 dark:text-white">${escapeHtml(b.start_time)} – ${escapeHtml(b.end_time)}</span>
                                <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${badgeCls}">${badgeLabel}</span>
                            </div>
                            <div class="text-xs font-semibold text-slate-800 dark:text-slate-100">${escapeHtml(b.lab_code)} · ${escapeHtml(b.lab_name)}</div>
                            <div class="text-xs text-slate-600 dark:text-slate-300 mt-0.5">${escapeHtml(b.batch_code)} · ${escapeHtml(b.batch_name)}</div>
                            <div class="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-2" title="${escapeHtml(b.purpose)}">${escapeHtml(b.purpose)}</div>
                        </div>
                    `;
                });
                bodyHtml += `</div>`;
            }

            col.innerHTML = headerHtml + bodyHtml;
            grid.appendChild(col);
        });
    }

    btnPrev.addEventListener("click", () => loadWeeklyTimetable(prevWeekDate));
    btnNext.addEventListener("click", () => loadWeeklyTimetable(nextWeekDate));
    btnCurr.addEventListener("click", () => loadWeeklyTimetable(todayDate));
    datePicker.addEventListener("change", () => {
        if (datePicker.value) loadWeeklyTimetable(datePicker.value);
    });
    labSelect.addEventListener("change", () => loadWeeklyTimetable(currentRefDate));
    batchSelect.addEventListener("change", () => loadWeeklyTimetable(currentRefDate));
    btnClear.addEventListener("click", () => {
        labSelect.value = "";
        batchSelect.value = "";
        loadWeeklyTimetable(todayDate);
    });

    await loadFilters();
    await loadWeeklyTimetable();
}

function initLoginPage() {
    const form = document.getElementById("login-form");
    const errBox = document.getElementById("login-error");

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        errBox.classList.add("hidden");
        const username = document.getElementById("username").value.trim();
        const password = document.getElementById("password").value;

        try {
            const data = await apiFetch("/api/auth/login", {
                method: "POST",
                body: JSON.stringify({ username, password }),
            });
            window.location.href = data.user.role === "admin" ? "/admin" : "/dashboard";
        } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove("hidden");
        }
    });
}

async function initUserDashboard() {
    setupLogoutButton();
    const me = await setupPasswordModal();
    if (me && me.must_change_password) return;

    const labSelect = document.getElementById("req-lab");
    const batchSelect = document.getElementById("req-batch");
    const reqDate = document.getElementById("req-date");
    const form = document.getElementById("user-request-form");
    const submitBtn = document.getElementById("btn-submit-request");
    const tbody = document.getElementById("my-bookings-tbody");
    const btnRefresh = document.getElementById("btn-refresh-my-bookings");

    reqDate.value = new Date().toISOString().split("T")[0];

    async function loadDropdowns() {
        const data = await apiFetch("/api/timetable/filters");
        labSelect.innerHTML = '<option value="">Select Lab...</option>';
        data.labs.forEach((l) => {
            labSelect.innerHTML += `<option value="${l.lab_id}">${escapeHtml(l.lab_code)} — ${escapeHtml(l.lab_name)}</option>`;
        });

        // Lock the batch dropdown to the batch rep's own assigned batch
        if (me && me.batch_id) {
            batchSelect.innerHTML = `<option value="${me.batch_id}" selected>${escapeHtml(me.batch_code)} — ${escapeHtml(me.batch_name)}</option>`;
        } else {
            batchSelect.innerHTML = '<option value="">No batch assigned (contact admin)</option>';
            submitBtn.disabled = true;
            submitBtn.classList.add("opacity-50", "cursor-not-allowed");
        }
    }

    async function loadMyBookings() {
        try {
            const rows = await apiFetch("/api/bookings/my");
            if (rows.length === 0) {
                tbody.innerHTML = `<tr><td colspan="7" class="py-8 text-center text-slate-400 dark:text-slate-500">No booking requests yet.</td></tr>`;
                return;
            }
            tbody.innerHTML = rows
                .map((b) => {
                    const cancelBtn =
                        b.status === "pending"
                            ? `<button data-cancel-id="${b.booking_id}" class="px-2.5 py-1 rounded-md bg-red-50 dark:bg-red-950/60 hover:bg-red-100 dark:hover:bg-red-900/60 text-red-700 dark:text-red-300 text-xs font-semibold">Cancel</button>`
                            : `<span class="text-xs text-slate-400 dark:text-slate-500">—</span>`;
                    return `
                        <tr class="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                            <td class="py-3 pr-3 whitespace-nowrap">
                                <div class="font-medium text-slate-900 dark:text-white">${escapeHtml(b.booking_date)}</div>
                                <div class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(b.start_time)} – ${escapeHtml(b.end_time)}</div>
                            </td>
                            <td class="py-3 pr-3">${escapeHtml(b.lab_code)}<div class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(b.lab_name)}</div></td>
                            <td class="py-3 pr-3">${escapeHtml(b.batch_code)}<div class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(b.batch_name)}</div></td>
                            <td class="py-3 pr-3 max-w-xs">${escapeHtml(b.purpose)}</td>
                            <td class="py-3 pr-3">${statusBadge(b.status)}</td>
                            <td class="py-3 pr-3 text-xs text-slate-500 dark:text-slate-400">${escapeHtml(b.admin_remarks || "—")}</td>
                            <td class="py-3 text-right">${cancelBtn}</td>
                        </tr>
                    `;
                })
                .join("");

            tbody.querySelectorAll("[data-cancel-id]").forEach((btn) => {
                btn.addEventListener("click", async () => {
                    const id = btn.getAttribute("data-cancel-id");
                    try {
                        await apiFetch(`/api/bookings/${id}/cancel`, { method: "POST" });
                        showToast("Request cancelled.", "info");
                        loadMyBookings();
                    } catch (err) {
                        showToast(err.message, "error");
                    }
                });
            });
        } catch (err) {
            showToast(err.message, "error");
        }
    }

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!me || !me.batch_id) {
            showToast("No batch assigned to your account.", "error");
            return;
        }
        try {
            await apiFetch("/api/bookings/request", {
                method: "POST",
                body: JSON.stringify({
                    lab_id: Number(labSelect.value),
                    batch_id: Number(me.batch_id),
                    booking_date: reqDate.value,
                    start_time: document.getElementById("req-start").value,
                    end_time: document.getElementById("req-end").value,
                    purpose: document.getElementById("req-purpose").value.trim(),
                }),
            });
            showToast("Booking request submitted for approval.", "success");
            form.reset();
            reqDate.value = new Date().toISOString().split("T")[0];
            loadMyBookings();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    btnRefresh.addEventListener("click", loadMyBookings);
    await loadDropdowns();
    await loadMyBookings();
}

async function initAdminDashboard() {
    setupLogoutButton();
    const me = await setupPasswordModal();
    if (me && me.must_change_password) return;

    const tabs = document.querySelectorAll(".admin-tab");
    const panels = document.querySelectorAll(".admin-panel");
    tabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            tabs.forEach((t) => {
                t.classList.remove("border-indigo-600", "dark:border-indigo-400", "text-indigo-600", "dark:text-indigo-400", "font-semibold");
                t.classList.add("border-transparent", "text-slate-600", "dark:text-slate-400", "font-medium");
            });
            tab.classList.add("border-indigo-600", "dark:border-indigo-400", "text-indigo-600", "dark:text-indigo-400", "font-semibold");
            tab.classList.remove("border-transparent", "text-slate-600", "dark:text-slate-400", "font-medium");
            const target = tab.getAttribute("data-tab");
            panels.forEach((p) => p.classList.toggle("hidden", p.id !== target));
        });
    });

    const remarksModal = document.getElementById("remarks-modal");
    const remarksTitle = document.getElementById("remarks-modal-title");
    const remarksDesc = document.getElementById("remarks-modal-desc");
    const remarksInput = document.getElementById("remarks-input");
    const remarksForm = document.getElementById("remarks-form");
    let pendingAction = null;

    document.getElementById("btn-close-remarks").addEventListener("click", () => {
        remarksModal.classList.add("hidden");
        pendingAction = null;
    });

    remarksForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!pendingAction) return;
        try {
            await apiFetch(pendingAction.url, {
                method: "POST",
                body: JSON.stringify({ admin_remarks: remarksInput.value.trim() || null }),
            });
            showToast(pendingAction.successMsg, "success");
            remarksModal.classList.add("hidden");
            pendingAction = null;
            loadAdminBookings();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    function openRemarksModal(title, desc, url, successMsg) {
        remarksTitle.textContent = title;
        remarksDesc.textContent = desc;
        remarksInput.value = "";
        pendingAction = { url, successMsg };
        remarksModal.classList.remove("hidden");
    }

    const bookingFilter = document.getElementById("admin-booking-filter");
    const bookingsTbody = document.getElementById("admin-bookings-tbody");
    const pendingBadge = document.getElementById("pending-badge");

    async function loadAdminBookings() {
        try {
            const allRows = await apiFetch("/api/bookings/admin/all");
            const pendingCount = allRows.filter((r) => r.status === "pending").length;
            if (pendingCount > 0) {
                pendingBadge.textContent = pendingCount;
                pendingBadge.classList.remove("hidden");
            } else {
                pendingBadge.classList.add("hidden");
            }

            const filterVal = bookingFilter.value;
            const rows = filterVal ? allRows.filter((r) => r.status === filterVal) : allRows;

            if (rows.length === 0) {
                bookingsTbody.innerHTML = `<tr><td colspan="8" class="py-8 text-center text-slate-400 dark:text-slate-500">No bookings match this filter.</td></tr>`;
                return;
            }

            bookingsTbody.innerHTML = rows
                .map((b) => {
                    let actions = `<span class="text-xs text-slate-400 dark:text-slate-500">—</span>`;
                    if (b.status === "pending") {
                        actions = `
                            <div class="flex justify-end gap-1.5">
                                <button data-approve="${b.booking_id}" class="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold">Approve</button>
                                <button data-reject="${b.booking_id}" class="px-2.5 py-1 rounded bg-red-600 hover:bg-red-700 text-white text-xs font-semibold">Reject</button>
                            </div>
                        `;
                    } else if (b.status === "approved") {
                        actions = `
                            <button data-revoke="${b.booking_id}" class="px-2.5 py-1 rounded bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 text-xs font-semibold">Revoke</button>
                        `;
                    }
                    const typeBadge =
                        b.booking_type === "preset"
                            ? `<span class="px-2 py-0.5 rounded text-xs font-semibold bg-indigo-100 dark:bg-indigo-900/60 text-indigo-800 dark:text-indigo-200">Preset</span>`
                            : `<span class="px-2 py-0.5 rounded text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">Request</span>`;
                    return `
                        <tr class="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                            <td class="py-3 pr-3 whitespace-nowrap">
                                <div class="font-medium text-slate-900 dark:text-white">${escapeHtml(b.booking_date)}</div>
                                <div class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(b.start_time)} – ${escapeHtml(b.end_time)}</div>
                            </td>
                            <td class="py-3 pr-3">${escapeHtml(b.lab_code)}</td>
                            <td class="py-3 pr-3">${escapeHtml(b.batch_code)}</td>
                            <td class="py-3 pr-3">${escapeHtml(b.requested_by_name)}</td>
                            <td class="py-3 pr-3">${typeBadge}</td>
                            <td class="py-3 pr-3 max-w-xs">
                                <div>${escapeHtml(b.purpose)}</div>
                                ${b.admin_remarks ? `<div class="text-xs text-slate-400 dark:text-slate-500 mt-0.5">Note: ${escapeHtml(b.admin_remarks)}</div>` : ""}
                            </td>
                            <td class="py-3 pr-3">${statusBadge(b.status)}</td>
                            <td class="py-3 text-right">${actions}</td>
                        </tr>
                    `;
                })
                .join("");

            bookingsTbody.querySelectorAll("[data-approve]").forEach((btn) => {
                btn.addEventListener("click", () => {
                    const id = btn.getAttribute("data-approve");
                    openRemarksModal("Approve Booking", "Confirm approval? Time conflicts are checked automatically.", `/api/bookings/${id}/approve`, "Booking approved.");
                });
            });
            bookingsTbody.querySelectorAll("[data-reject]").forEach((btn) => {
                btn.addEventListener("click", () => {
                    const id = btn.getAttribute("data-reject");
                    openRemarksModal("Reject Booking", "Provide an optional reason for rejection.", `/api/bookings/${id}/reject`, "Booking rejected.");
                });
            });
            bookingsTbody.querySelectorAll("[data-revoke]").forEach((btn) => {
                btn.addEventListener("click", () => {
                    const id = btn.getAttribute("data-revoke");
                    openRemarksModal("Revoke Approved Slot", "This will remove the booking from the public timetable.", `/api/bookings/${id}/revoke`, "Booking revoked.");
                });
            });
        } catch (err) {
            showToast(err.message, "error");
        }
    }

    bookingFilter.addEventListener("change", loadAdminBookings);
    document.getElementById("btn-refresh-admin-bookings").addEventListener("click", loadAdminBookings);

    const presetLab = document.getElementById("preset-lab");
    const presetBatch = document.getElementById("preset-batch");
    const presetDate = document.getElementById("preset-date");
    const userBatchSelect = document.getElementById("user-batch");
    presetDate.value = new Date().toISOString().split("T")[0];

    async function refreshBatchAndLabDropdowns() {
        const data = await apiFetch("/api/timetable/filters");
        presetLab.innerHTML = data.labs.map((l) => `<option value="${l.lab_id}">${escapeHtml(l.lab_code)} — ${escapeHtml(l.lab_name)}</option>`).join("");
        const batchOpts = data.batches.map((b) => `<option value="${b.batch_id}">${escapeHtml(b.batch_code)} — ${escapeHtml(b.batch_name)}</option>`).join("");
        presetBatch.innerHTML = batchOpts;

        const prevSelected = userBatchSelect.value;
        userBatchSelect.innerHTML = '<option value="">Select Batch...</option>' + batchOpts;
        if (prevSelected) userBatchSelect.value = prevSelected;
    }

    document.getElementById("admin-preset-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
            await apiFetch("/api/bookings/preset", {
                method: "POST",
                body: JSON.stringify({
                    lab_id: Number(presetLab.value),
                    batch_id: Number(presetBatch.value),
                    booking_date: presetDate.value,
                    start_time: document.getElementById("preset-start").value,
                    end_time: document.getElementById("preset-end").value,
                    purpose: document.getElementById("preset-purpose").value.trim(),
                }),
            });
            showToast("Preset slot scheduled and locked onto timetable.", "success");
            e.target.reset();
            presetDate.value = new Date().toISOString().split("T")[0];
            loadAdminBookings();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    const labForm = document.getElementById("lab-form");
    const labsTbody = document.getElementById("labs-tbody");
    function resetLabForm() {
        labForm.reset();
        document.getElementById("lab-id").value = "";
        document.getElementById("lab-capacity").value = 30;
        document.getElementById("lab-active").checked = true;
        document.getElementById("lab-form-title").textContent = "Add New Lab";
    }
    document.getElementById("btn-lab-reset").addEventListener("click", resetLabForm);

    async function loadLabs() {
        const labs = await apiFetch("/api/masters/labs");
        labsTbody.innerHTML = labs
            .map(
                (l) => `
            <tr class="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td class="py-2.5 pr-3 font-semibold">${escapeHtml(l.lab_code)}</td>
                <td class="py-2.5 pr-3">${escapeHtml(l.lab_name)}</td>
                <td class="py-2.5 pr-3">${l.capacity}</td>
                <td class="py-2.5 pr-3 text-slate-500 dark:text-slate-400">${escapeHtml(l.location || "—")}</td>
                <td class="py-2.5 pr-3">${l.is_active ? '<span class="text-emerald-700 dark:text-emerald-400 font-semibold text-xs">Active</span>' : '<span class="text-slate-400 dark:text-slate-500 text-xs">Inactive</span>'}</td>
                <td class="py-2.5 text-right space-x-2">
                    <button data-edit-lab='${escapeHtml(JSON.stringify(l))}' class="text-indigo-600 dark:text-indigo-400 hover:underline text-xs font-semibold">Edit</button>
                    <button data-del-lab="${l.lab_id}" class="text-red-600 dark:text-red-400 hover:underline text-xs font-semibold">Delete</button>
                </td>
            </tr>`
            )
            .join("");

        labsTbody.querySelectorAll("[data-edit-lab]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const l = JSON.parse(btn.getAttribute("data-edit-lab"));
                document.getElementById("lab-id").value = l.lab_id;
                document.getElementById("lab-code").value = l.lab_code;
                document.getElementById("lab-name").value = l.lab_name;
                document.getElementById("lab-capacity").value = l.capacity;
                document.getElementById("lab-location").value = l.location || "";
                document.getElementById("lab-active").checked = Boolean(l.is_active);
                document.getElementById("lab-form-title").textContent = `Edit Lab: ${l.lab_code}`;
            });
        });

        labsTbody.querySelectorAll("[data-del-lab]").forEach((btn) => {
            btn.addEventListener("click", async () => {
                if (!confirm("Delete this lab?")) return;
                try {
                    await apiFetch(`/api/masters/labs/${btn.getAttribute("data-del-lab")}`, { method: "DELETE" });
                    showToast("Lab deleted.", "info");
                    loadLabs();
                    refreshBatchAndLabDropdowns();
                } catch (err) {
                    showToast(err.message, "error");
                }
            });
        });
    }

    labForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("lab-id").value;
        const payload = {
            lab_code: document.getElementById("lab-code").value.trim(),
            lab_name: document.getElementById("lab-name").value.trim(),
            capacity: Number(document.getElementById("lab-capacity").value),
            location: document.getElementById("lab-location").value.trim(),
            is_active: document.getElementById("lab-active").checked,
        };
        try {
            await apiFetch(id ? `/api/masters/labs/${id}` : "/api/masters/labs", {
                method: id ? "PUT" : "POST",
                body: JSON.stringify(payload),
            });
            showToast(id ? "Lab updated." : "Lab created.", "success");
            resetLabForm();
            loadLabs();
            refreshBatchAndLabDropdowns();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    const batchForm = document.getElementById("batch-form");
    const batchesTbody = document.getElementById("batches-tbody");
    function resetBatchForm() {
        batchForm.reset();
        document.getElementById("batch-id").value = "";
        document.getElementById("batch-active").checked = true;
        document.getElementById("batch-form-title").textContent = "Add New Batch";
    }
    document.getElementById("btn-batch-reset").addEventListener("click", resetBatchForm);

    async function loadBatches() {
        const batches = await apiFetch("/api/masters/batches");
        batchesTbody.innerHTML = batches
            .map(
                (b) => `
            <tr class="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td class="py-2.5 pr-3 font-semibold">${escapeHtml(b.batch_code)}</td>
                <td class="py-2.5 pr-3">${escapeHtml(b.batch_name)}</td>
                <td class="py-2.5 pr-3 text-slate-500 dark:text-slate-400">${escapeHtml(b.department || "—")}</td>
                <td class="py-2.5 pr-3">${b.is_active ? '<span class="text-emerald-700 dark:text-emerald-400 font-semibold text-xs">Active</span>' : '<span class="text-slate-400 dark:text-slate-500 text-xs">Inactive</span>'}</td>
                <td class="py-2.5 text-right space-x-2">
                    <button data-edit-batch='${escapeHtml(JSON.stringify(b))}' class="text-indigo-600 dark:text-indigo-400 hover:underline text-xs font-semibold">Edit</button>
                    <button data-del-batch="${b.batch_id}" class="text-red-600 dark:text-red-400 hover:underline text-xs font-semibold">Delete</button>
                </td>
            </tr>`
            )
            .join("");

        batchesTbody.querySelectorAll("[data-edit-batch]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const b = JSON.parse(btn.getAttribute("data-edit-batch"));
                document.getElementById("batch-id").value = b.batch_id;
                document.getElementById("batch-code").value = b.batch_code;
                document.getElementById("batch-name").value = b.batch_name;
                document.getElementById("batch-dept").value = b.department || "";
                document.getElementById("batch-active").checked = Boolean(b.is_active);
                document.getElementById("batch-form-title").textContent = `Edit Batch: ${b.batch_code}`;
            });
        });

        batchesTbody.querySelectorAll("[data-del-batch]").forEach((btn) => {
            btn.addEventListener("click", async () => {
                if (!confirm("Delete this batch?")) return;
                try {
                    await apiFetch(`/api/masters/batches/${btn.getAttribute("data-del-batch")}`, { method: "DELETE" });
                    showToast("Batch deleted.", "info");
                    loadBatches();
                    refreshBatchAndLabDropdowns();
                } catch (err) {
                    showToast(err.message, "error");
                }
            });
        });
    }

    batchForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("batch-id").value;
        const payload = {
            batch_code: document.getElementById("batch-code").value.trim(),
            batch_name: document.getElementById("batch-name").value.trim(),
            department: document.getElementById("batch-dept").value.trim(),
            is_active: document.getElementById("batch-active").checked,
        };
        try {
            await apiFetch(id ? `/api/masters/batches/${id}` : "/api/masters/batches", {
                method: id ? "PUT" : "POST",
                body: JSON.stringify(payload),
            });
            showToast(id ? "Batch updated." : "Batch created.", "success");
            resetBatchForm();
            loadBatches();
            refreshBatchAndLabDropdowns();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    const userForm = document.getElementById("user-form");
    const usersTbody = document.getElementById("users-tbody");
    const usernameInput = document.getElementById("user-username");
    const userRoleSelect = document.getElementById("user-role");
    const userBatchGroup = document.getElementById("user-batch-group");
    const userPwInput = document.getElementById("user-password");
    const userPwLabel = document.getElementById("user-password-label");

    function syncUserBatchVisibility() {
        const isStandardUser = userRoleSelect.value === "user";
        userBatchSelect.required = isStandardUser;
        userBatchGroup.classList.toggle("opacity-50", !isStandardUser);
        userBatchSelect.disabled = !isStandardUser;
        if (!isStandardUser) {
            userBatchSelect.value = "";
        }
    }
    userRoleSelect.addEventListener("change", syncUserBatchVisibility);

    function resetUserForm() {
        userForm.reset();
        document.getElementById("user-id").value = "";
        usernameInput.disabled = false;
        userRoleSelect.value = "user";
        syncUserBatchVisibility();
        userPwInput.required = true;
        userPwLabel.textContent = "Initial Password (min 6 chars)";
        userPwInput.placeholder = "Required for new user";
        document.getElementById("user-active").checked = true;
        document.getElementById("user-form-title").textContent = "Add New User";
    }
    resetUserForm();
    document.getElementById("btn-user-reset").addEventListener("click", resetUserForm);

    async function loadUsers() {
        const users = await apiFetch("/api/masters/users");
        usersTbody.innerHTML = users
            .map((u) => {
                const isSelf = me && u.user_id === me.user_id;
                const batchLabel = u.batch_code ? escapeHtml(u.batch_code) : '<span class="text-slate-400 dark:text-slate-500">—</span>';
                return `
                <tr class="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                    <td class="py-2.5 pr-3 font-semibold">${escapeHtml(u.username)} ${isSelf ? '<span class="text-[10px] text-indigo-600 dark:text-indigo-400">(You)</span>' : ""}</td>
                    <td class="py-2.5 pr-3">${escapeHtml(u.full_name)}</td>
                    <td class="py-2.5 pr-3 capitalize">${escapeHtml(u.role)}</td>
                    <td class="py-2.5 pr-3">${batchLabel}</td>
                    <td class="py-2.5 pr-3">
                        ${u.is_active ? '<span class="text-emerald-700 dark:text-emerald-400 font-semibold text-xs">Active</span>' : '<span class="text-slate-400 dark:text-slate-500 text-xs">Inactive</span>'}
                        ${u.must_change_password ? '<span class="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/60 text-amber-800 dark:text-amber-200">PW Reset</span>' : ""}
                    </td>
                    <td class="py-2.5 text-right space-x-2">
                        <button data-edit-user='${escapeHtml(JSON.stringify(u))}' class="text-indigo-600 dark:text-indigo-400 hover:underline text-xs font-semibold">Edit</button>
                        ${isSelf ? "" : `<button data-del-user="${u.user_id}" class="text-red-600 dark:text-red-400 hover:underline text-xs font-semibold">Delete</button>`}
                    </td>
                </tr>`;
            })
            .join("");

        usersTbody.querySelectorAll("[data-edit-user]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const u = JSON.parse(btn.getAttribute("data-edit-user"));
                document.getElementById("user-id").value = u.user_id;
                usernameInput.value = u.username;
                usernameInput.disabled = true;
                document.getElementById("user-fullname").value = u.full_name;
                userRoleSelect.value = u.role;
                syncUserBatchVisibility();
                userBatchSelect.value = u.batch_id ? String(u.batch_id) : "";
                document.getElementById("user-active").checked = Boolean(u.is_active);
                userPwInput.value = "";
                userPwInput.required = false;
                userPwLabel.textContent = "Reset Password (leave blank to keep)";
                userPwInput.placeholder = "Optional new password";
                document.getElementById("user-form-title").textContent = `Edit User: ${u.username}`;
            });
        });

        usersTbody.querySelectorAll("[data-del-user]").forEach((btn) => {
            btn.addEventListener("click", async () => {
                if (!confirm("Delete this user?")) return;
                try {
                    await apiFetch(`/api/masters/users/${btn.getAttribute("data-del-user")}`, { method: "DELETE" });
                    showToast("User deleted.", "info");
                    loadUsers();
                } catch (err) {
                    showToast(err.message, "error");
                }
            });
        });
    }

    userForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("user-id").value;
        const pwVal = userPwInput.value;
        const role = userRoleSelect.value;
        const batchId = role === "user" && userBatchSelect.value ? Number(userBatchSelect.value) : null;

        try {
            if (id) {
                const payload = {
                    full_name: document.getElementById("user-fullname").value.trim(),
                    role,
                    batch_id: batchId,
                    is_active: document.getElementById("user-active").checked,
                };
                if (pwVal) {
                    payload.new_password = pwVal;
                }
                await apiFetch(`/api/masters/users/${id}`, {
                    method: "PUT",
                    body: JSON.stringify(payload),
                });
                showToast("User updated.", "success");
            } else {
                await apiFetch("/api/masters/users", {
                    method: "POST",
                    body: JSON.stringify({
                        username: usernameInput.value.trim(),
                        full_name: document.getElementById("user-fullname").value.trim(),
                        role,
                        batch_id: batchId,
                        password: pwVal,
                        is_active: document.getElementById("user-active").checked,
                    }),
                });
                showToast("User created (must change password on first login).", "success");
            }
            resetUserForm();
            loadUsers();
        } catch (err) {
            showToast(err.message, "error");
        }
    });

    await Promise.all([
        loadAdminBookings(),
        refreshBatchAndLabDropdowns(),
        loadLabs(),
        loadBatches(),
        loadUsers(),
    ]);
}

document.addEventListener("DOMContentLoaded", () => {
    initThemeToggle();
    const page = document.body.dataset.page;
    if (page === "timetable") initTimetablePage();
    else if (page === "login") initLoginPage();
    else if (page === "user_dashboard") initUserDashboard();
    else if (page === "admin_dashboard") initAdminDashboard();
});
