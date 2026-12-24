(() => {
  const list = document.getElementById("knowledge-list");
  const form = document.getElementById("knowledge-form");
  const template = document.getElementById("knowledge-rule-template");
  if (!list || !form || !template) return;

  async function parseResponse(response) {
    return response.status === 204 ? {} : await response.json();
  }

  async function saveExisting(pack, row) {
    const feedback = row.querySelector("[data-rule-feedback]");
    feedback.textContent = "正在保存";
    const payload = pack.source === "builtin"
      ? { enabled: row.dataset.enabled === "true" }
      : {
        name: row.querySelector("[data-edit-name]").value,
        description: row.querySelector("[data-edit-description]").value,
        content: row.querySelector("[data-edit-content]").value,
        enabled: row.dataset.enabled === "true",
      };
    const response = await fetch(`/api/knowledge-packs/${encodeURIComponent(pack.id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await parseResponse(response);
    feedback.textContent = response.ok ? "已保存" : data.error || "保存失败";
    if (response.ok) load();
  }

  function renderPack(pack) {
    const row = template.content.firstElementChild.cloneNode(true);
    row.dataset.enabled = String(Boolean(pack.enabled));
    row.querySelector("[data-rule-meta]").textContent = `${pack.id} · ${pack.source === "builtin" ? "内置" : "用户"} · ${pack.enabled ? "已启用" : "已停用"}`;
    row.querySelector("[data-edit-name]").value = pack.name;
    row.querySelector("[data-edit-description]").value = pack.description || "";
    row.querySelector("[data-edit-content]").value = pack.content || "";

    const toggle = row.querySelector("[data-toggle-rule]");
    toggle.textContent = pack.enabled ? "停用" : "启用";
    toggle.onclick = () => {
      row.dataset.enabled = row.dataset.enabled === "true" ? "false" : "true";
      toggle.textContent = row.dataset.enabled === "true" ? "停用" : "启用";
      saveExisting(pack, row);
    };

    const save = row.querySelector("[data-save-rule]");
    const remove = row.querySelector("[data-delete-rule]");
    if (pack.source === "builtin") {
      row.querySelector("[data-edit-name]").readOnly = true;
      row.querySelector("[data-edit-description]").readOnly = true;
      row.querySelector("[data-edit-content]").readOnly = true;
      save.hidden = true;
      remove.hidden = true;
    } else {
      save.onclick = () => saveExisting(pack, row);
      remove.onclick = async () => {
        if (!confirm(`删除规则“${pack.name}”？`)) return;
        await fetch(`/api/knowledge-packs/${encodeURIComponent(pack.id)}`, { method: "DELETE" });
        load();
      };
    }
    return row;
  }

  async function load() {
    const response = await fetch("/api/knowledge-packs");
    const data = await response.json();
    list.replaceChildren(...(data.packs || []).map(renderPack));
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const feedback = form.querySelector("[aria-live]");
    const file = form.elements.file.files[0];
    feedback.textContent = "正在保存";
    let response;
    if (file) {
      const body = new FormData();
      body.append("name", form.elements.name.value);
      body.append("description", form.elements.description.value);
      body.append("file", file);
      response = await fetch("/api/knowledge-packs", { method: "POST", body });
    } else {
      response = await fetch("/api/knowledge-packs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.elements.name.value,
          description: form.elements.description.value,
          content: form.elements.content.value,
        }),
      });
    }
    const data = await parseResponse(response);
    feedback.textContent = response.ok ? "已保存" : data.error || "保存失败";
    if (response.ok) {
      form.reset();
      load();
    }
  });

  load();
})();
