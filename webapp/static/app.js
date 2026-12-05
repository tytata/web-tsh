(() => {
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const form = document.getElementById("workbook-form");
  const templateUploadForm = document.getElementById("template-upload-form");
  const templateInput = document.getElementById("template-file");
  const responseInput = document.getElementById("response-file");
  const folderInput = document.getElementById("photo-folder");
  const zipInput = document.getElementById("photo-zip");
  if (!form) return;
  const templateList = document.getElementById("template-list");
  const templateStorageUsage = document.getElementById("template-storage-usage");
  const generateButton = document.getElementById("generate-button");
  const reviewPanel = document.getElementById("review-panel");
  const progressPanel = document.getElementById("progress-panel");
  const resultPanel = document.getElementById("result-panel");
  const errorPanel = document.getElementById("error-panel");
  let activeJobId = null;
  let outputName = "";

  function showError(message) {
    errorPanel.textContent = message;
    errorPanel.hidden = false;
  }

  function clearError() {
    errorPanel.textContent = "";
    errorPanel.hidden = true;
  }

  function updateFileLabels() {
    const template = templateInput?.files?.[0];
    document.getElementById("template-file-name").textContent =
      template?.name || "Chọn template .xlsx";

    const response = responseInput?.files?.[0];
    document.getElementById("response-name").textContent =
      response?.name || "Chưa chọn tệp";

    const photos = folderInput?.files || [];
    document.getElementById("photo-folder-name").textContent = photos.length
      ? `${photos.length} tệp đã chọn`
      : "Có thể bỏ qua nếu chưa có ảnh";
  }

  function setWarnings(warnings) {
    const list = document.getElementById("warning-list");
    list.replaceChildren();
    for (const warning of warnings) {
      const item = document.createElement("li");
      item.textContent = warning;
      list.append(item);
    }
    list.hidden = warnings.length === 0;
  }

  async function readJson(response) {
    let payload;
    try {
      payload = await response.json();
    } catch {
      throw new Error("Máy chủ trả về phản hồi không hợp lệ.");
    }
    if (!response.ok) {
      throw new Error(payload.error || "Yêu cầu không thành công.");
    }
    return payload;
  }

  function setBusy(button, busy, busyText) {
    if (!button) return;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.textContent = busyText;
    } else if (button.dataset.originalText) {
      button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
    button.disabled = busy;
  }

  function formatTemplateSize(size) {
    return `${(size / (1024 * 1024)).toLocaleString("vi-VN", {
      maximumFractionDigits: 1,
    })} MB`;
  }

  function renderTemplates(templates, selectedTemplateId = null) {
    templateList.replaceChildren();
    if (!templates.length) {
      const empty = document.createElement("p");
      empty.className = "template-empty";
      empty.textContent = "Chưa có template. Hãy tải template Excel lên trước.";
      templateList.append(empty);
      return;
    }

    for (const template of templates) {
      const row = document.createElement("article");
      row.className = "template-row";
      row.dataset.templateId = template.id;

      const label = document.createElement("label");
      label.className = "template-choice";
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "template_id";
      radio.value = template.id;
      radio.required = true;
      radio.setAttribute("form", "workbook-form");
      radio.checked = template.id === selectedTemplateId;
      label.append(radio);

      const details = document.createElement("span");
      details.className = "template-details";
      const filename = document.createElement("strong");
      filename.textContent = template.filename;
      const metadata = document.createElement("span");
      metadata.textContent =
        `${formatTemplateSize(template.size)} · Tải lên ${template.uploaded_at}`;
      details.append(filename, metadata);
      label.append(details);
      row.append(label);

      const deleteButton = document.createElement("button");
      deleteButton.className = "delete-template";
      deleteButton.type = "button";
      deleteButton.textContent = "Xóa";
      deleteButton.setAttribute(
        "aria-label",
        `Xóa template ${template.filename}`,
      );
      row.append(deleteButton);
      templateList.append(row);
    }
  }

  function updateTemplateStorageUsage(used, limit) {
    templateStorageUsage.dataset.used = String(used);
    templateStorageUsage.dataset.limit = String(limit);
    templateStorageUsage.textContent =
      `Đã dùng ${formatTemplateSize(used)} / ${formatTemplateSize(limit)}`;
  }

  async function refreshTemplates(selectedTemplateId = null) {
    const response = await fetch("/api/templates", {
      headers: { Accept: "application/json" },
    });
    const payload = await readJson(response);
    renderTemplates(payload.templates, selectedTemplateId);
    updateTemplateStorageUsage(payload.storageSize, payload.storageLimit);
  }

  templateInput?.addEventListener("change", updateFileLabels);
  templateUploadForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();
    const button = document.getElementById("upload-template-button");
    setBusy(button, true, "Đang tải lên…");
    try {
      const response = await fetch("/api/templates", {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: new FormData(templateUploadForm),
      });
      const payload = await readJson(response);
      templateUploadForm.reset();
      updateFileLabels();
      await refreshTemplates(payload.template.id);
    } catch (error) {
      showError(error.message);
    } finally {
      setBusy(button, false);
    }
  });

  templateList?.addEventListener("click", async (event) => {
    const button = event.target.closest(".delete-template");
    if (!button) return;
    const row = button.closest("[data-template-id]");
    if (!row) return;
    const filename =
      row.querySelector(".template-details strong")?.textContent || "template";
    if (!window.confirm(`Xóa template "${filename}" khỏi thư viện?`)) return;
    clearError();
    try {
      const response = await fetch(
        `/api/templates/${encodeURIComponent(row.dataset.templateId)}`,
        {
          method: "DELETE",
          headers: { "X-CSRF-Token": csrfToken },
        },
      );
      if (!response.ok) await readJson(response);
      await refreshTemplates();
    } catch (error) {
      showError(error.message);
    }
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();
    if (!form.elements.namedItem("template_id")?.value) {
      showError("Hãy chọn một template đã lưu trước khi kiểm tra.");
      return;
    }
    activeJobId = null;
    reviewPanel.hidden = true;
    resultPanel.hidden = true;
    setBusy(generateButton, false);
    progressPanel.hidden = true;
    setBusy(
      document.getElementById("validate-button"),
      true,
      "Đang kiểm tra…",
    );
    try {
      const response = await fetch("/api/jobs", {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: new FormData(form),
      });
      const payload = await readJson(response);
      activeJobId = payload.id;
      document.getElementById("summary-response").textContent =
        payload.responseName;
      document.getElementById("summary-course").textContent = payload.courseId;
      document.getElementById("summary-students").textContent =
        payload.studentCount;
      document.getElementById("summary-images").textContent =
        payload.imageCount;
      setWarnings(payload.warnings || []);
      reviewPanel.hidden = false;
      reviewPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (error) {
      showError(error.message);
    } finally {
      setBusy(document.getElementById("validate-button"), false);
    }
  });

  responseInput?.addEventListener("change", updateFileLabels);
  folderInput?.addEventListener("change", () => {
    if (folderInput.files.length) zipInput.value = "";
    updateFileLabels();
  });
  zipInput?.addEventListener("change", () => {
    if (zipInput.files.length) folderInput.value = "";
  });

  async function refreshJob(jobId) {
    const response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`, {
      headers: { Accept: "application/json" },
    });
    const payload = await readJson(response);
    return payload.job;
  }

  function showCompleted(job, jobId = activeJobId) {
    outputName = job.output_name;
    document.getElementById("result-filename").textContent = outputName;
    const downloadLink = document.getElementById("download-link");
    downloadLink.href =
      `/api/jobs/${encodeURIComponent(jobId)}/download`;
    downloadLink.download = outputName;
    progressPanel.hidden = true;
    reviewPanel.hidden = true;
    resultPanel.hidden = false;
    resultPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function pollJob(jobId) {
    try {
      const job = await refreshJob(jobId);
      if (activeJobId !== jobId) return;
      if (job.status === "completed") {
        setBusy(generateButton, false);
        showCompleted(job, jobId);
        return;
      }
      if (job.status === "failed") {
        setBusy(generateButton, false);
        progressPanel.hidden = true;
        reviewPanel.hidden = false;
        showError(job.error_message || "Không tạo được workbook.");
        return;
      }
      document.getElementById("progress-detail").textContent =
        job.status === "queued"
          ? "Tác vụ đang chờ bộ xử lý…"
          : "Đang tạo workbook và đặt ảnh vào đúng ô…";
      window.setTimeout(() => pollJob(jobId), 1200);
    } catch (error) {
      if (activeJobId !== jobId) return;
      setBusy(generateButton, false);
      progressPanel.hidden = true;
      showError(error.message);
    }
  }

  generateButton?.addEventListener(
    "click",
    async (event) => {
      clearError();
      const jobId = activeJobId;
      const button = event.currentTarget;
      setBusy(button, true, "Đang xếp hàng…");
      progressPanel.hidden = false;
      resultPanel.hidden = true;
      document.getElementById("progress-title").textContent =
        "Đang tạo workbook";
      document.getElementById("progress-detail").textContent =
        "Đang xử lý workbook và ảnh…";
      try {
        const response = await fetch(
          `/api/jobs/${encodeURIComponent(jobId)}/generate`,
          {
            method: "POST",
            headers: { "X-CSRF-Token": csrfToken },
          },
        );
        const payload = await readJson(response);
        if (payload.job?.status === "completed") {
          setBusy(button, false);
          showCompleted(payload.job, jobId);
          return;
        }
        window.setTimeout(() => pollJob(jobId), 700);
      } catch (error) {
        setBusy(button, false);
        progressPanel.hidden = true;
        showError(error.message);
      }
    },
  );

  document.getElementById("save-folder-button")?.addEventListener(
    "click",
    async () => {
      const hint = document.getElementById("save-hint");
      hint.textContent = "";
      if (!window.showDirectoryPicker) {
        hint.textContent =
          "Trình duyệt này không hỗ trợ chọn thư mục. Dùng nút Tải xuống.";
        return;
      }
      try {
        const directory = await window.showDirectoryPicker({
          mode: "readwrite",
        });
        let fileHandle;
        try {
          fileHandle = await directory.getFileHandle(outputName);
          if (!window.confirm(`Tệp ${outputName} đã tồn tại. Ghi đè?`)) {
            return;
          }
        } catch (error) {
          if (error.name !== "NotFoundError") throw error;
          fileHandle = await directory.getFileHandle(outputName, {
            create: true,
          });
        }

        const response = await fetch(
          `/api/jobs/${encodeURIComponent(activeJobId)}/download`,
        );
        if (!response.ok) {
          const payload = await readJson(response);
          throw new Error(payload.error || "Không tải được workbook.");
        }
        const writable = await fileHandle.createWritable();
        await writable.write(await response.blob());
        await writable.close();
        hint.textContent = "Đã lưu workbook vào thư mục đã chọn.";
      } catch (error) {
        if (error.name === "AbortError") return;
        hint.textContent =
          error.message || "Không lưu được tệp; hãy dùng nút Tải xuống.";
      }
    },
  );

  document.querySelectorAll(".delete-job").forEach((button) => {
    button.addEventListener("click", async () => {
      const row = button.closest("[data-job-id]");
      if (!row) return;
      try {
        const response = await fetch(
          `/api/jobs/${encodeURIComponent(row.dataset.jobId)}`,
          {
            method: "DELETE",
            headers: { "X-CSRF-Token": csrfToken },
          },
        );
        if (!response.ok) {
          await readJson(response);
          return;
        }
        row.remove();
      } catch (error) {
        showError(error.message);
      }
    });
  });

  updateFileLabels();
  refreshTemplates().catch((error) => showError(error.message));
})();
