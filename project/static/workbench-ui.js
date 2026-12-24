(() => {
  let activeRow = null;
  const drawer = document.querySelector(".shot-editor-drawer:not(.detail-drawer)");
  const fields = drawer?.querySelector("[data-shot-drawer-fields]");
  const editable = [
    "narrative_purpose",
    "primary_action",
    "shot_size",
    "camera_angle",
    "movement_candidate",
    "dialogue",
    "silence_seconds",
    "estimated_duration",
  ];

  const PROJECT_ID = location.pathname.split("/").filter(Boolean).pop();

  function openEditor(button) {
    activeRow = document.querySelectorAll(`#rows-${CSS.escape(button.dataset.sceneId)} tr`)[Number(button.dataset.rowIndex)];
    if (!activeRow || !drawer) return;
    fields.replaceChildren(...editable.map((key) => {
      const source = activeRow.querySelector(`[data-editor-field="${key}"]`);
      const label = document.createElement("label");
      label.textContent = key;
      const input = key === "primary_action" || key === "dialogue" ? document.createElement("textarea") : document.createElement("input");
      input.dataset.drawerField = key;
      input.value = source?.value || "";
      label.append(input);
      return label;
    }));
    drawer.classList.add("open");
    drawer.setAttribute("aria-hidden", "false");
  }

  function close() {
    drawer?.classList.remove("open");
    drawer?.setAttribute("aria-hidden", "true");
    closeDetail();
  }

  function apply() {
    if (!activeRow) return;
    fields.querySelectorAll("[data-drawer-field]").forEach((input) => {
      const source = activeRow.querySelector(`[data-editor-field="${input.dataset.drawerField}"]`);
      if (source) source.value = input.value;
    });
    close();
  }

  async function applyPreset(button) {
    if (!activeRow) return;
    const sceneId = activeRow.closest("[data-scene]")?.dataset.scene;
    const shotId = activeRow.dataset.shotId;
    const [category, value] = button.dataset.shotPreset.split(":");
    if (!sceneId || !shotId) return;
    const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${sceneId}/coarse-shots/${shotId}/preset`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category, value }),
    });
    const data = await response.json();
    if (!response.ok) { alert(data.error || "快捷项应用失败"); return; }
    sessionStorage.setItem("workbench-toast", "✓ 镜头快捷项已应用；下游结果已按需失效");
    location.reload();
  }

  async function suggestShot() {
    if (!activeRow) return;
    const sceneId = activeRow.closest("[data-scene]")?.dataset.scene;
    const shotId = activeRow.dataset.shotId;
    if (!sceneId || !shotId) return;
    const instruction = drawer.querySelector("[data-shot-suggest-instruction]")?.value || "增强可拍摄性";
    const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${sceneId}/shots/${shotId}/suggest`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ instruction }),
    });
    const data = await response.json();
    if (!response.ok) { alert(data.error || "AI 建议失败"); return; }
    sessionStorage.setItem("workbench-toast", `✓ AI 已重写本镜${data.reasoning ? "：" + data.reasoning : ""}`);
    location.reload();
  }

  function collectElaboration(scene) {
    const baseNode = scene.querySelector("[data-elaboration-base]");
    const data = JSON.parse(baseNode?.textContent || "{}");
    data.mode = scene.querySelector("[data-elaboration-mode]")?.value || data.mode || "standard";
    data.target_duration = Number(scene.querySelector("[data-elaboration-duration]")?.value || data.target_duration || 0);
    const sourceItems = data.items || [];
    data.items = [...scene.querySelectorAll("[data-elaboration-item]")].map((card, index) => {
      const item = { ...(sourceItems[index] || {}) };
      card.querySelectorAll("[data-elaboration-field]").forEach((input) => {
        const key = input.dataset.elaborationField;
        item[key] = key === "estimated_duration" ? Number(input.value || 0) : input.value;
      });
      return item;
    });
    return data;
  }

  async function elaborate(scene) {
    const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${scene.dataset.elaborationScene}/elaborate`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: scene.querySelector("[data-elaboration-mode]")?.value || "standard",
        target_duration: Number(scene.querySelector("[data-elaboration-duration]")?.value || 30),
      }),
    });
    const data = await response.json();
    if (!response.ok) { alert(data.error || (data.field_errors || []).map((x) => x.message).join("；") || "细化失败"); return; }
    sessionStorage.setItem("workbench-toast", "✓ 已生成受原文约束的视觉细化草稿"); location.reload();
  }

  async function saveElaboration(scene, review = false) {
    const sceneId = scene.dataset.elaborationScene;
    let response;
    if (review) {
      response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${sceneId}/elaboration/review`, { method: "POST" });
    } else {
      response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${sceneId}/elaboration`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(collectElaboration(scene)),
      });
    }
    const data = await response.json();
    if (!response.ok) { alert(data.error || (data.field_errors || []).map((x) => x.message).join("；") || "保存失败"); return; }
    sessionStorage.setItem("workbench-toast", review ? "✓ 视觉细化已校验并锁定" : "✓ 视觉细化草稿已保存"); location.reload();
  }

  async function uploadAsset(form) {
    const response = await fetch(`/api/projects/${PROJECT_ID}/assets`, { method: "POST", body: new FormData(form) });
    const data = await response.json();
    if (!response.ok) { alert(data.error || "上传失败"); return; }
    sessionStorage.setItem("workbench-toast", "✓ 参考图片已加入素材库"); location.reload();
  }

  async function deleteAssetById(assetId) {
    const response = await fetch(`/api/projects/${PROJECT_ID}/assets/${assetId}`, { method: "DELETE" });
    if (!response.ok) { alert("删除失败"); return; }
    sessionStorage.setItem("workbench-toast", "✓ 素材已删除，相关镜头绑定已清理"); location.reload();
  }

  function syncAssetEntityOptions(form) {
    const type = form.querySelector("[data-asset-entity-type]")?.value;
    const entity = form.querySelector('[name="entity_id"]');
    if (!entity) return;
    let first = null;
    [...entity.options].forEach((option) => {
      option.hidden = option.dataset.entityType !== type;
      option.disabled = option.hidden;
      if (!option.hidden && !first) first = option;
    });
    if (entity.selectedOptions[0]?.disabled && first) first.selected = true;
  }

  async function bindShotAssets(card) {
    const payload = {
      character_asset_ids: {}, prop_asset_ids: {}, location_asset_ids: [],
      first_frame_asset_ids: [], last_frame_asset_ids: [],
    };
    card.querySelectorAll("[data-binding-kind]:checked").forEach((input) => {
      const kind = input.dataset.bindingKind;
      if (kind === "character" || kind === "prop") {
        const target = kind === "character" ? payload.character_asset_ids : payload.prop_asset_ids;
        (target[input.dataset.entityId] ||= []).push(input.value);
      } else {
        payload[`${kind}_asset_ids`].push(input.value);
      }
    });
    const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${card.dataset.sceneId}/shots/${card.dataset.shotId}/assets`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) { alert(data.error || "素材绑定失败"); return; }
    sessionStorage.setItem("workbench-toast", "✓ 本镜参考素材已绑定"); location.reload();
  }

  async function showMissing(button) {
    const host = document.querySelector("[data-missing-prompts]");
    const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${button.dataset.sceneId}/shots/${button.dataset.shotId}/missing-assets`);
    const data = await response.json();
    if (!response.ok) { alert(data.error || "检查失败"); return; }
    if (!data.requirements.length) { host.innerHTML = "<p>✓ 本镜所需参考素材已经齐全。</p>"; return; }
    const profilesNode = document.querySelector("[data-image-profiles]");
    let profiles = [];
    try { profiles = JSON.parse(profilesNode?.textContent || "[]"); } catch (_) { profiles = []; }
    host.replaceChildren(...data.requirements.map((item) => {
      const row = document.createElement("article"); row.className = "missing-prompt";
      const title = document.createElement("b"); title.textContent = `${item.entity_type} · ${item.entity_id} · ${item.view}`;
      const prompt = document.createElement("code"); prompt.textContent = item.prompt;
      const copy = document.createElement("button"); copy.className = "theatre-btn"; copy.textContent = "复制生图 Prompt";
      copy.addEventListener("click", () => navigator.clipboard.writeText(`${item.prompt}\nNegative: ${item.negative_prompt}`));
      row.append(title, prompt, copy);
      if (profiles.length) {
        const select = document.createElement("select");
        profiles.forEach((profile) => {
          const option = document.createElement("option"); option.value = profile.id;
          option.textContent = `${profile.name} · ${profile.model}${profile.key_configured ? "" : "（密钥未配置）"}`;
          select.append(option);
        });
        const generate = document.createElement("button"); generate.className = "theatre-btn primary"; generate.textContent = "生成候选图";
        generate.addEventListener("click", async () => {
          generate.disabled = true; generate.textContent = "生成中…";
          const submitted = await fetch(`/api/projects/${PROJECT_ID}/scenes/${button.dataset.sceneId}/shots/${button.dataset.shotId}/image-jobs`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ profile_id: select.value, entity_type: item.entity_type, entity_id: item.entity_id, role: item.role, view: item.view }),
          });
          let result = await submitted.json();
          if (!submitted.ok) { alert(result.error || "生图任务创建失败"); generate.disabled = false; generate.textContent = "生成候选图"; return; }
          generate.textContent = "任务执行中…";
          for (let attempt = 0; attempt < 360 && ["queued", "running"].includes(result.status); attempt += 1) {
            await new Promise((resolve) => setTimeout(resolve, 1000));
            const polled = await fetch(`/api/projects/${PROJECT_ID}/image-jobs/${result.id}`);
            result = await polled.json();
            if (!polled.ok) break;
          }
          if (result.status !== "succeeded") { alert(result.error || "生图任务未完成，可稍后重试"); generate.disabled = false; generate.textContent = "生成候选图"; return; }
          const candidates = document.createElement("div"); candidates.className = "binding-options";
          result.assets.forEach((asset) => {
            const card = document.createElement("figure"); card.className = "asset-card";
            const picture = document.createElement("img"); picture.src = asset.url; picture.alt = `${asset.entity_id} 候选图`;
            const adopt = document.createElement("button"); adopt.className = "theatre-btn primary"; adopt.textContent = "采用并绑定";
            adopt.addEventListener("click", async () => {
              const response = await fetch(`/api/projects/${PROJECT_ID}/scenes/${button.dataset.sceneId}/shots/${button.dataset.shotId}/assets/${asset.id}/adopt`, { method: "POST" });
              const adopted = await response.json();
              if (!response.ok) { alert(adopted.error || "采用失败"); return; }
              sessionStorage.setItem("workbench-toast", "✓ 候选图已采用并绑定到本镜"); location.reload();
            });
            card.append(picture, adopt); candidates.append(card);
          });
          row.append(candidates); generate.disabled = false; generate.textContent = "继续生成候选图";
        });
        row.append(select, generate);
      } else {
        const hint = document.createElement("small"); hint.textContent = "请先到模型设置添加 Seedream 或兼容图片模型。"; row.append(hint);
      }
      return row;
    }));
  }

  async function buildJimengPackage(button) {
    button.disabled = true; button.textContent = "正在整理任务包…";
    const status = document.querySelector("[data-package-status]");
    const response = await fetch(`/api/projects/${PROJECT_ID}/jimeng-packages`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    const data = await response.json();
    button.disabled = false; button.textContent = "生成即梦任务包";
    if (!response.ok) { status.textContent = data.error || "生成失败"; return; }
    status.replaceChildren();
    const link = document.createElement("a"); link.className = "theatre-btn primary";
    link.href = data.download_url; link.textContent = `下载任务包 · ${data.manifest.shot_count} 镜`;
    status.append("✓ 已生成：", link);
  }

  // === 详细分镜（细分镜头）编辑抽屉 ===
  const detailDrawer = document.querySelector("[data-detail-drawer]");
  const detailFieldsHost = detailDrawer?.querySelector("[data-detail-drawer-fields]");
  let activeDetail = null;
  const detailEditable = [
    { label: "视觉焦点", path: ["subjects", "subject_focus"], type: "text" },
    { label: "主体动作", path: ["subjects", "subject_action"], type: "text" },
    { label: "可见表演", path: ["subjects", "subject_performance"], type: "text" },
    { label: "景别", path: ["camera", "shot_size"], type: "text" },
    { label: "机位", path: ["camera", "angle"], type: "text" },
    { label: "运镜", path: ["camera", "primary_movement"], type: "text" },
    { label: "运镜速度", path: ["camera", "movement_speed"], type: "text" },
    { label: "焦点计划", path: ["camera", "focus_plan"], type: "text" },
    { label: "灯光", path: ["lighting", "description"], type: "text" },
    { label: "入口连续性（一行一条）", path: ["continuity", "entry_requirements"], type: "lines" },
    { label: "结束事实（一行一条）", path: ["continuity", "exit_facts"], type: "lines" },
  ];
  const getPath = (obj, path) => path.reduce((acc, key) => acc?.[key], obj);

  function openDetailEditor(button) {
    const sceneId = button.dataset.sceneId;
    const shotId = button.dataset.shotId;
    const raw = document.getElementById(`enriched-${sceneId}`);
    if (!raw || !detailFieldsHost) return;
    let data;
    try { data = JSON.parse(raw.textContent); } catch { return; }
    const shot = (data.shots || []).find((item) => item.id === shotId);
    if (!shot) return;
    activeDetail = { sceneId, shotId };
    detailFieldsHost.replaceChildren(...detailEditable.map((item) => {
      const label = document.createElement("label");
      label.textContent = item.label;
      const input = item.type === "lines" ? document.createElement("textarea") : document.createElement("input");
      input.dataset.detailField = item.path.join(".");
      const value = getPath(shot, item.path);
      input.value = Array.isArray(value) ? value.join("\n") : (value || "");
      label.append(input);
      return label;
    }));
    detailDrawer.classList.add("open");
    detailDrawer.setAttribute("aria-hidden", "false");
  }

  function closeDetail() {
    detailDrawer?.classList.remove("open");
    detailDrawer?.setAttribute("aria-hidden", "true");
    activeDetail = null;
  }

  async function applyDetail() {
    if (!activeDetail) return;
    const changes = {};
    detailFieldsHost.querySelectorAll("[data-detail-field]").forEach((input) => {
      const [section, key] = input.dataset.detailField.split(".");
      changes[section] = changes[section] || {};
      if (key === "entry_requirements" || key === "exit_facts") {
        changes[section][key] = input.value.split("\n").map((x) => x.trim()).filter(Boolean);
      } else {
        changes[section][key] = input.value;
      }
    });
    const r = await fetch(`/api/projects/${PROJECT_ID}/scenes/${activeDetail.sceneId}/shots/${activeDetail.shotId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.error || "保存失败"); return; }
    closeDetail();
    location.reload();
  }

  function switchView(button) {
    const scene = button.dataset.sceneView;
    const isTable = button.dataset.workbenchView === "table";
    document.querySelector(`[data-card-view="${scene}"]`).hidden = isTable;
    document.querySelector(`[data-table-view="${scene}"]`).hidden = !isTable;
  }

  function switchPrompt(button) {
    const root = button.closest(".prompt-switcher");
    const provider = button.dataset.promptProvider;
    root.querySelectorAll("[data-prompt-provider]").forEach((item) => item.classList.toggle("active", item === button));
    root.querySelectorAll("[data-prompt-panel]").forEach((panel) => {
      panel.hidden = panel.dataset.promptPanel !== provider;
    });
  }

  // 任务事件阶段 → 顶部五个流水阶段的高亮映射
  const STAGE_MAP = {
    "排队": "幕次识别", "运行": "幕次识别", "读取场次": "幕次识别", "规则注入": "幕次识别",
    "视觉细化": "视觉细化",
    "场次节拍": "场次节拍",
    "粗分镜": "粗分镜", "保存草稿": "粗分镜", "审核粗分镜": "粗分镜", "粗分镜完成": "粗分镜",
    "专业审查": "专业审查",
    "定向修订": "定向修订",
    "详细分镜": "详细分镜",
    "Prompt 编译": "Prompt 编译", "素材交付": "素材交付", "完成": "Prompt 编译",
  };

  function activateReasoningStage(stage) {
    const target = STAGE_MAP[stage] || stage;
    document.querySelectorAll("[data-stage-name]").forEach((item) => {
      item.classList.toggle("active", item.dataset.stageName === target);
    });
  }

  function renderReasoningLog(events) {
    const log = document.querySelector("[data-reasoning-log]");
    const dialogLog = document.querySelector("[data-dialog-reasoning-log]");
    if (!log && !dialogLog) return;
    const visible = (events || []).slice(-14).reverse();
    if (!visible.length) return;
    const nodes = visible.map((event) => {
      const line = document.createElement("p");
      const scene = event.scene_id ? ` · ${event.scene_id}` : "";
      line.textContent = `${event.stage}${scene}：${event.message}`;
      return line;
    });
    if (log) log.replaceChildren(...nodes.map((item) => item.cloneNode(true)));
    if (dialogLog) dialogLog.replaceChildren(...nodes);
    activateReasoningStage(visible[0].stage);
  }

  function updateBatch(state) {
    const values = Object.values(state.scenes || {});
    const done = values.filter((x) => ["success", "failed"].includes(x.status)).length;
    const summary = document.querySelector("[data-batch-summary]");
    if (summary) summary.textContent = `${state.status} · ${done}/${values.length}`;
    Object.entries(state.scenes || {}).forEach(([id, item]) => {
      const node = document.querySelector(`[data-batch-scene="${CSS.escape(id)}"]`);
      if (node) {
        node.textContent = `${id} · ${item.status} · ${item.stage || "处理中"}${item.error ? " · " + item.error : ""}`;
      }
      const live = document.querySelector(`[data-scene-status="${CSS.escape(id)}"]`);
      if (live) {
        live.textContent = item.error
          ? `✖ ${item.error}`
          : `${item.stage || "处理中"}：${item.message || ""}`;
      }
    });
    renderReasoningLog(state.events || []);
  }

  function init() {
    // 跨刷新的完成确认：批量/单场任务结束、编译完成等会写入 sessionStorage
    const pendingToast = sessionStorage.getItem("workbench-toast");
    if (pendingToast) {
      sessionStorage.removeItem("workbench-toast");
      if (window.showToast) window.showToast(pendingToast);
    }
    document.querySelectorAll("[data-review-scene]").forEach((review) => {
      const scene = document.querySelector(`[data-scene-panel="${CSS.escape(review.dataset.reviewScene)}"]`);
      if (!scene) return;
      const actionBar = scene.querySelector(".action-bar");
      if (actionBar) scene.insertBefore(review, actionBar);
      else scene.append(review);
    });
    document.querySelectorAll("[data-review-chart-scene]").forEach((chart) => {
      const review = document.querySelector(`[data-review-scene="${CSS.escape(chart.dataset.reviewChartScene)}"]`);
      if (!review) return;
      const dimensions = review.querySelector(".review-dimensions");
      if (dimensions) dimensions.after(chart);
      else review.append(chart);
    });
    document.querySelectorAll("[data-scene-panel]").forEach((scene) => {
      const steps = scene.querySelector(".scene-steps");
      const coarseStep = steps?.firstElementChild;
      if (!steps || !coarseStep || steps.querySelector("[data-agent-step]")) return;
      const review = scene.querySelector("[data-review-scene]");
      const rewriteTriggered = Boolean(review && review.textContent.includes("已自动修订一次"));
      const reviewStep = document.createElement("li");
      reviewStep.dataset.agentStep = "review";
      reviewStep.className = review ? "done" : (scene.querySelector(".coarse-editor") ? "active" : "");
      reviewStep.innerHTML = "<span>② 专业审查</span>";
      const rewriteStep = document.createElement("li");
      rewriteStep.dataset.agentStep = "rewrite";
      rewriteStep.className = rewriteTriggered ? "done" : "";
      rewriteStep.innerHTML = `<span>③ 自动修订${rewriteTriggered ? "（已执行一次）" : "（按需）"}</span>`;
      coarseStep.after(reviewStep, rewriteStep);
      const labels = ["① 分镜导演", "② 专业审查", `③ 自动修订${rewriteTriggered ? "（已执行一次）" : "（按需）"}`, "④ 人工锁定", "⑤ 详细分镜", "⑥ Prompt 编译"];
      [...steps.children].forEach((item, index) => {
        const label = item.querySelector("span");
        if (label && labels[index]) label.textContent = labels[index];
      });
    });
    document.querySelectorAll("[data-shot-edit]").forEach((button) => button.addEventListener("click", () => openEditor(button)));
    document.querySelectorAll("[data-detail-edit]").forEach((button) => button.addEventListener("click", () => openDetailEditor(button)));
    document.querySelectorAll("[data-review-shot]").forEach((button) => button.addEventListener("click", () => {
      const shotId = button.dataset.reviewShot;
      if (!shotId) return;
      const row = document.querySelector(`[data-shot-id="${CSS.escape(shotId)}"]`);
      if (!row) return;
      row.scrollIntoView({ block: "center", behavior: "smooth" });
      row.classList.add("review-target");
      setTimeout(() => row.classList.remove("review-target"), 2600);
    }));
    document.querySelectorAll("[data-workbench-view]").forEach((button) => button.addEventListener("click", () => switchView(button)));
    document.querySelectorAll("[data-prompt-provider]").forEach((button) => button.addEventListener("click", () => switchPrompt(button)));
    document.querySelectorAll("[data-copy-active-prompt]").forEach((button) => button.addEventListener("click", async () => {
      const panel = [...button.closest(".prompt-shot").querySelectorAll("[data-prompt-panel]")].find((item) => !item.hidden);
      if (panel) await navigator.clipboard.writeText(panel.textContent.trim());
      button.textContent = "已复制 ✓";
    }));
    drawer?.querySelector("[data-shot-drawer-close]")?.addEventListener("click", close);
    drawer?.querySelector("[data-shot-drawer-apply]")?.addEventListener("click", apply);
    drawer?.querySelectorAll("[data-shot-preset]").forEach((button) => button.addEventListener("click", () => applyPreset(button)));
    drawer?.querySelector("[data-shot-suggest]")?.addEventListener("click", suggestShot);
    detailDrawer?.querySelector("[data-detail-drawer-close]")?.addEventListener("click", closeDetail);
    detailDrawer?.querySelector("[data-detail-drawer-apply]")?.addEventListener("click", applyDetail);
    document.querySelectorAll("[data-elaboration-scene]").forEach((scene) => {
      scene.querySelector("[data-elaboration-generate]")?.addEventListener("click", () => elaborate(scene));
      scene.querySelector("[data-elaboration-save]")?.addEventListener("click", () => saveElaboration(scene));
      scene.querySelector("[data-elaboration-review]")?.addEventListener("click", () => saveElaboration(scene, true));
    });
    const assetForm = document.querySelector("[data-asset-upload]");
    assetForm?.addEventListener("submit", (event) => { event.preventDefault(); uploadAsset(event.currentTarget); });
    assetForm?.querySelector("[data-asset-entity-type]")?.addEventListener("change", () => syncAssetEntityOptions(assetForm));
    if (assetForm) syncAssetEntityOptions(assetForm);
    document.querySelectorAll("[data-asset-delete]").forEach((button) => button.addEventListener("click", () => deleteAssetById(button.dataset.assetDelete)));
    document.querySelectorAll("[data-shot-asset-binding]").forEach((card) => card.querySelector("[data-bind-assets]")?.addEventListener("click", () => bindShotAssets(card)));
    document.querySelectorAll("[data-check-assets]").forEach((button) => button.addEventListener("click", () => showMissing(button)));
    document.querySelectorAll("[data-retry-image-job]").forEach((button) => button.addEventListener("click", async () => {
      button.disabled = true; button.textContent = "重试中…";
      const response = await fetch(`/api/projects/${PROJECT_ID}/image-jobs/${button.dataset.retryImageJob}/retry`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) { alert(data.error || "重试失败"); button.disabled = false; button.textContent = "重试"; return; }
      sessionStorage.setItem("workbench-toast", "✓ 已创建新的生图重试任务，旧记录继续保留"); location.reload();
    }));
    document.querySelector("[data-build-jimeng]")?.addEventListener("click", (event) => buildJimengPackage(event.currentTarget));
    addEventListener("keydown", (event) => {
      if (event.key === "Escape") close();
    });
  }

  window.WorkbenchUI = { init, updateBatch, renderReasoningLog };
  addEventListener("DOMContentLoaded", init);
})();
