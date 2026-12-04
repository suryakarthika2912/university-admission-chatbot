// Admin Dashboard JavaScript (pure DOM manipulation, CSRF-protected)

const csrfTokenMeta = document.querySelector('meta[name="csrf-token"]');
const csrfToken = csrfTokenMeta ? csrfTokenMeta.getAttribute("content") : "";

const alertBanner = document.getElementById("admin-alert");
const navButtons = document.querySelectorAll(".nav-btn[data-section]");
const jumpButtons = document.querySelectorAll("[data-jump]");
const sections = document.querySelectorAll(".admin-section");

const statCourses = document.getElementById("stat-courses");
const statEligibility = document.getElementById("stat-eligibility");
const statFaqs = document.getElementById("stat-faqs");

// Course DOM elements
const courseForm = document.getElementById("course-form");
const courseFormTitle = document.getElementById("course-form-title");
const courseIdInput = document.getElementById("course-id");
const courseNameInput = document.getElementById("course-name");
const courseDurationInput = document.getElementById("course-duration");
const courseLevelInput = document.getElementById("course-level");
const courseDescInput = document.getElementById("course-description");
const courseSubmitBtn = document.getElementById("course-submit-btn");
const courseCancelBtn = document.getElementById("course-cancel-btn");
const coursesTableBody = document.getElementById("courses-table-body");

// Eligibility DOM elements
const eligForm = document.getElementById("eligibility-form");
const eligFormTitle = document.getElementById("eligibility-form-title");
const eligIdInput = document.getElementById("eligibility-id");
const eligLevelInput = document.getElementById("elig-level");
const eligTypeInput = document.getElementById("elig-type");
const eligCommunityInput = document.getElementById("elig-community");
const eligCriteriaInput = document.getElementById("elig-criteria");
const eligSourceInput = document.getElementById("elig-source");
const eligSubmitBtn = document.getElementById("elig-submit-btn");
const eligCancelBtn = document.getElementById("elig-cancel-btn");
const eligibilityTableBody = document.getElementById("eligibility-table-body");

// FAQ DOM elements
const faqForm = document.getElementById("faq-form");
const faqFormTitle = document.getElementById("faq-form-title");
const faqIdInput = document.getElementById("faq-id");
const faqQuestionInput = document.getElementById("faq-question");
const faqCategoryInput = document.getElementById("faq-category");
const faqAnswerInput = document.getElementById("faq-answer");
const faqSubmitBtn = document.getElementById("faq-submit-btn");
const faqCancelBtn = document.getElementById("faq-cancel-btn");
const faqCategoryFilter = document.getElementById("faq-category-filter");
const faqsTableBody = document.getElementById("faqs-table-body");


function showAlert(message, type = "success") {
    alertBanner.textContent = message;
    alertBanner.className = `alert alert-${type}`;
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function clearAlert() {
    alertBanner.className = "alert hidden";
    alertBanner.textContent = "";
}

function switchSection(sectionId) {
    clearAlert();
    sections.forEach((sec) => {
        sec.classList.toggle("active", sec.id === sectionId);
    });
    navButtons.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.section === sectionId);
    });
}

navButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.section));
});

jumpButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.jump));
});


async function apiRequest(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign({}, options.headers || {});

    if (options.body !== undefined) {
        headers["Content-Type"] = "application/json";
    }
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const response = await fetch(url, {
        method,
        headers,
        credentials: "same-origin",
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });

    if (response.status === 401) {
        window.location.href = "/login";
        throw new Error("Session expired. Redirecting to login.");
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || "Request failed.");
    }
    return data;
}


function createTextCell(text, className = "") {
    const td = document.createElement("td");
    if (className) {
        td.className = className;
    }
    td.textContent = text == null || text === "" ? "-" : String(text);
    return td;
}

function createActionCell(onEdit, onDelete) {
    const td = document.createElement("td");
    td.className = "actions-cell";

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-sm btn-secondary";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", onEdit);

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-sm btn-danger";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", onDelete);

    td.appendChild(editBtn);
    td.appendChild(deleteBtn);
    return td;
}


async function refreshStats() {
    try {
        const stats = await apiRequest("/api/admin/stats");
        statCourses.textContent = stats.courses;
        statEligibility.textContent = stats.eligibility;
        statFaqs.textContent = stats.faqs;
    } catch (err) {
        console.error("Failed to refresh stats:", err);
    }
}


// =================================
// Courses Management
// =================================
function resetCourseForm() {
    courseIdInput.value = "";
    courseForm.reset();
    courseFormTitle.textContent = "Add New Course";
    courseSubmitBtn.textContent = "Add Course";
    courseCancelBtn.classList.add("hidden");
}

courseCancelBtn.addEventListener("click", resetCourseForm);

function startEditCourse(course) {
    courseIdInput.value = course.course_id;
    courseNameInput.value = course.course_name || "";
    courseDurationInput.value = course.duration || "";
    courseLevelInput.value = course.program_level || "";
    courseDescInput.value = course.description || "";
    courseFormTitle.textContent = `Edit Course #${course.course_id}`;
    courseSubmitBtn.textContent = "Update Course";
    courseCancelBtn.classList.remove("hidden");
    courseForm.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function loadCourses() {
    const courses = await apiRequest("/api/courses");
    coursesTableBody.textContent = "";

    if (!courses.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 6;
        td.className = "empty-row";
        td.textContent = "No courses found.";
        tr.appendChild(td);
        coursesTableBody.appendChild(tr);
        return;
    }

    courses.forEach((course) => {
        const tr = document.createElement("tr");
        tr.appendChild(createTextCell(course.course_id));
        tr.appendChild(createTextCell(course.course_name));
        tr.appendChild(createTextCell(course.program_level));
        tr.appendChild(createTextCell(course.duration));
        tr.appendChild(createTextCell(course.description, "wrap-cell"));
        tr.appendChild(
            createActionCell(
                () => startEditCourse(course),
                async () => {
                    if (!confirm(`Delete course "${course.course_name}"?`)) {
                        return;
                    }
                    try {
                        const res = await apiRequest(`/api/courses/${course.course_id}`, {
                            method: "DELETE",
                        });
                        if (Number(courseIdInput.value) === course.course_id) {
                            resetCourseForm();
                        }
                        showAlert(res.message || "Course deleted.", "success");
                        await Promise.all([loadCourses(), refreshStats()]);
                    } catch (err) {
                        showAlert(err.message, "error");
                    }
                }
            )
        );
        coursesTableBody.appendChild(tr);
    });
}

courseForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = courseIdInput.value.trim();
    const payload = {
        course_name: courseNameInput.value.trim(),
        duration: courseDurationInput.value.trim(),
        program_level: courseLevelInput.value.trim() || null,
        description: courseDescInput.value.trim() || null,
    };

    try {
        const res = id
            ? await apiRequest(`/api/courses/${id}`, { method: "PUT", body: payload })
            : await apiRequest("/api/courses", { method: "POST", body: payload });
        resetCourseForm();
        showAlert(res.message || "Course saved.", "success");
        await Promise.all([loadCourses(), refreshStats()]);
    } catch (err) {
        showAlert(err.message, "error");
    }
});


// =================================
// Eligibility Management
// =================================
function resetEligibilityForm() {
    eligIdInput.value = "";
    eligForm.reset();
    eligFormTitle.textContent = "Add New Eligibility Record";
    eligSubmitBtn.textContent = "Add Eligibility Record";
    eligCancelBtn.classList.add("hidden");
}

eligCancelBtn.addEventListener("click", resetEligibilityForm);

function startEditEligibility(record) {
    eligIdInput.value = record.eligibility_id;
    eligLevelInput.value = record.program_level || "";
    eligTypeInput.value = record.admission_type || "";
    eligCommunityInput.value = record.community || "";
    eligCriteriaInput.value = record.criteria || "";
    eligSourceInput.value = record.source_url || "";
    eligFormTitle.textContent = `Edit Eligibility #${record.eligibility_id}`;
    eligSubmitBtn.textContent = "Update Eligibility Record";
    eligCancelBtn.classList.remove("hidden");
    eligForm.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function loadEligibility() {
    const records = await apiRequest("/api/eligibility");
    eligibilityTableBody.textContent = "";

    if (!records.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 7;
        td.className = "empty-row";
        td.textContent = "No eligibility records found.";
        tr.appendChild(td);
        eligibilityTableBody.appendChild(tr);
        return;
    }

    records.forEach((record) => {
        const tr = document.createElement("tr");
        tr.appendChild(createTextCell(record.eligibility_id));
        tr.appendChild(createTextCell(record.program_level));
        tr.appendChild(createTextCell(record.admission_type));
        tr.appendChild(createTextCell(record.community));
        tr.appendChild(createTextCell(record.criteria, "wrap-cell"));

        const srcTd = document.createElement("td");
        if (record.source_url && /^https?:\/\//i.test(record.source_url)) {
            const link = document.createElement("a");
            link.href = record.source_url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.className = "chat-link";
            link.textContent = "Source";
            srcTd.appendChild(link);
        } else {
            srcTd.textContent = "-";
        }
        tr.appendChild(srcTd);

        tr.appendChild(
            createActionCell(
                () => startEditEligibility(record),
                async () => {
                    if (!confirm(`Delete eligibility record #${record.eligibility_id} (${record.community})?`)) {
                        return;
                    }
                    try {
                        const res = await apiRequest(`/api/eligibility/${record.eligibility_id}`, {
                            method: "DELETE",
                        });
                        if (Number(eligIdInput.value) === record.eligibility_id) {
                            resetEligibilityForm();
                        }
                        showAlert(res.message || "Eligibility record deleted.", "success");
                        await Promise.all([loadEligibility(), refreshStats()]);
                    } catch (err) {
                        showAlert(err.message, "error");
                    }
                }
            )
        );
        eligibilityTableBody.appendChild(tr);
    });
}

eligForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = eligIdInput.value.trim();
    const payload = {
        program_level: eligLevelInput.value.trim(),
        admission_type: eligTypeInput.value.trim(),
        community: eligCommunityInput.value.trim(),
        criteria: eligCriteriaInput.value.trim(),
        source_url: eligSourceInput.value.trim() || null,
    };

    try {
        const res = id
            ? await apiRequest(`/api/eligibility/${id}`, { method: "PUT", body: payload })
            : await apiRequest("/api/eligibility", { method: "POST", body: payload });
        resetEligibilityForm();
        showAlert(res.message || "Eligibility record saved.", "success");
        await Promise.all([loadEligibility(), refreshStats()]);
    } catch (err) {
        showAlert(err.message, "error");
    }
});


// =================================
// FAQs Management
// =================================
function resetFaqForm() {
    faqIdInput.value = "";
    faqForm.reset();
    faqFormTitle.textContent = "Add New FAQ";
    faqSubmitBtn.textContent = "Add FAQ";
    faqCancelBtn.classList.add("hidden");
}

faqCancelBtn.addEventListener("click", resetFaqForm);

function startEditFaq(faq) {
    faqIdInput.value = faq.faq_id;
    faqQuestionInput.value = faq.question || "";
    faqCategoryInput.value = faq.category || "";
    faqAnswerInput.value = faq.answer || "";
    faqFormTitle.textContent = `Edit FAQ #${faq.faq_id}`;
    faqSubmitBtn.textContent = "Update FAQ";
    faqCancelBtn.classList.remove("hidden");
    faqForm.scrollIntoView({ behavior: "smooth", block: "center" });
}

function updateCategoryFilterOptions(allFaqs) {
    const current = faqCategoryFilter.value;
    const categories = Array.from(
        new Set(allFaqs.map((f) => f.category).filter(Boolean))
    ).sort((a, b) => a.localeCompare(b));

    faqCategoryFilter.textContent = "";
    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = "All Categories";
    faqCategoryFilter.appendChild(allOpt);

    categories.forEach((cat) => {
        const opt = document.createElement("option");
        opt.value = cat;
        opt.textContent = cat;
        faqCategoryFilter.appendChild(opt);
    });

    if (categories.includes(current)) {
        faqCategoryFilter.value = current;
    }
}

async function loadFaqs(refreshCategories = false) {
    const selectedCategory = faqCategoryFilter.value;
    if (refreshCategories) {
        const allFaqs = await apiRequest("/api/faqs");
        updateCategoryFilterOptions(allFaqs);
    }

    const url = selectedCategory
        ? `/api/faqs?category=${encodeURIComponent(selectedCategory)}`
        : "/api/faqs";
    const faqs = await apiRequest(url);

    faqsTableBody.textContent = "";

    if (!faqs.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 5;
        td.className = "empty-row";
        td.textContent = "No FAQs found.";
        tr.appendChild(td);
        faqsTableBody.appendChild(tr);
        return;
    }

    faqs.forEach((faq) => {
        const tr = document.createElement("tr");
        tr.appendChild(createTextCell(faq.faq_id));
        tr.appendChild(createTextCell(faq.category));
        tr.appendChild(createTextCell(faq.question, "wrap-cell"));
        tr.appendChild(createTextCell(faq.answer, "wrap-cell pre-line-cell"));
        tr.appendChild(
            createActionCell(
                () => startEditFaq(faq),
                async () => {
                    if (!confirm(`Delete FAQ #${faq.faq_id}: "${faq.question}"?`)) {
                        return;
                    }
                    try {
                        const res = await apiRequest(`/api/faqs/${faq.faq_id}`, {
                            method: "DELETE",
                        });
                        if (Number(faqIdInput.value) === faq.faq_id) {
                            resetFaqForm();
                        }
                        showAlert(res.message || "FAQ deleted.", "success");
                        await Promise.all([loadFaqs(true), refreshStats()]);
                    } catch (err) {
                        showAlert(err.message, "error");
                    }
                }
            )
        );
        faqsTableBody.appendChild(tr);
    });
}

faqCategoryFilter.addEventListener("change", () => loadFaqs(false));

faqForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = faqIdInput.value.trim();
    const payload = {
        question: faqQuestionInput.value.trim(),
        category: faqCategoryInput.value.trim() || null,
        answer: faqAnswerInput.value.trim(),
    };

    try {
        const res = id
            ? await apiRequest(`/api/faqs/${id}`, { method: "PUT", body: payload })
            : await apiRequest("/api/faqs", { method: "POST", body: payload });
        resetFaqForm();
        showAlert(res.message || "FAQ saved.", "success");
        await Promise.all([loadFaqs(true), refreshStats()]);
    } catch (err) {
        showAlert(err.message, "error");
    }
});


// Initial data load
document.addEventListener("DOMContentLoaded", async () => {
    try {
        await Promise.all([
            refreshStats(),
            loadCourses(),
            loadEligibility(),
            loadFaqs(true),
        ]);
    } catch (err) {
        showAlert(err.message || "Failed to load admin data.", "error");
    }
});
