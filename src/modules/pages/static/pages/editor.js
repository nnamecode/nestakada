"use strict";

// AP09-FULL: the reviewed offline build supplies this same-origin ES module.
// Missing/invalid bundle fails closed; no CDN, resolver or install fallback.
import("./full_editor.bundle.js").then(({mountFullEditors}) => {
  if (typeof mountFullEditors !== "function") throw new Error("editor-entry");
  mountFullEditors();
}).catch(() => {
  document.querySelectorAll("[data-editor-form]").forEach((form) => {
    form.dataset.editorReady = "0";
    form.dataset.editorError = "1";
    const save = form.querySelector("[data-editor-save]");
    if (save) save.disabled = true;
    const message = form.querySelector("[data-editor-error-message]");
    if (message) {
      message.hidden = false;
      message.textContent = "Полный редактор не загружен. Сохранённое содержимое доступно; сохранение изменений заблокировано.";
    }
  });
});
