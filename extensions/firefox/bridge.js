"use strict";

const params = new URLSearchParams(location.search);
const statusNode = document.getElementById("status");
let port = null;
let serial = Promise.resolve();

function connectDesktop() {
  if (BROWSER_KIND === "Firefox") {
    const input = document.getElementById("connection").value.trim().replace(/^\?/, "");
    if (input) {
      const supplied = new URLSearchParams(input);
      params.set("session", supplied.get("session") || "");
      params.set("profile", supplied.get("profile") || "");
    }
  }
  const run = params.get("session"), profile = params.get("profile");
  if (!run || !profile || (BROWSER_KIND === "Firefox" &&
      (!/^[a-f0-9]{32}$/.test(run) || !/^[a-f0-9]{64}$/.test(profile)))) {
    statusNode.textContent = BROWSER_KIND === "Firefox" ? "请粘贴桌面工具提供的连接参数，然后点击连接当前任务。" :
      "请从桌面工具开始迁移；它会自动打开对应配置的连接页面。";
    return;
  }
  if (port) { port.disconnect(); port = null; }
  const assembler = new WireAssembler();
  const active = extensionApi().runtime.connectNative("com.local.browser_transfer");
  port = active;
  function send(message) {
    for (const frame of wireFrames(message)) active.postMessage(frame);
  }
  active.onMessage.addListener(frame => {
    try {
      const request = assembler.feed(frame);
      if (!request) return;
      // Writes are serialized; errors returned to desktop contain no personal data.
      serial = serial.then(async () => {
        statusNode.textContent = `${BROWSER_KIND} 已连接，正在处理迁移任务。`;
        try {
          const result = await operate(request.operation, request.payload);
          send({id: request.id, ok: true, result});
          statusNode.textContent = `${BROWSER_KIND} 已连接，等待桌面工具。`;
        } catch (_) {
          send({id: request.id, ok: false, error: "browser-api-error"});
          statusNode.textContent = "某项操作失败，请查看桌面工具中的结果和备份。";
        }
      }).catch(() => { statusNode.textContent = "连接已断开，请从桌面工具重试。"; });
    } catch (_) { active.disconnect(); }
  });
  active.onDisconnect.addListener(() => {
    // Read runtime.lastError to suppress a console warning, without logging payloads.
    void extensionApi().runtime.lastError;
    if (port === active) port = null;
    statusNode.textContent = "当前连接已结束。如需继续，请从桌面工具重试或重新连接。";
  });
  send({type: "hello", run, profile});
  statusNode.textContent = `${BROWSER_KIND} 正在连接桌面工具…`;
}
document.getElementById("retry").addEventListener("click", connectDesktop);
if (BROWSER_KIND === "Firefox") {
  document.getElementById("firefox-connect").hidden = false;
  document.getElementById("connect").addEventListener("click", connectDesktop);
}
connectDesktop();
