/* AP09-FULL form bridge. This is the only HTTP client in the rich component;
 * only the private, CSRF-protected, read-only source-check endpoint is used. */
import {createRichEditor} from './full_editor_core.mjs';
import {readCanonical,compileRules,controlNumber,bytes,fail} from './rich_profile.mjs';

const HISTORY_BUDGET = 32*1048576;
const one = (root,selector) => {
  const found = root.querySelectorAll(selector);
  if (found.length !== 1) fail('EDITOR_FORM_SHAPE'); return found[0];
};
const make = (tag,className,text) => { const node = document.createElement(tag); if (className) node.className = className; if (text !== undefined) node.textContent = text; return node; };
const button = (text,handler) => { const node = make('button','rich-panel-button',text); node.type = 'button'; node.addEventListener('click',handler); return node; };

function mountForm(form) {
  const save = one(form,'[data-editor-save]'), generalError = one(form,'[data-editor-error-message]');
  const owner = form.dataset.isOwner === '1';
  if (!['0','1'].includes(form.dataset.isOwner)) fail('EDITOR_FORM_SHAPE');
  const controls = [...form.querySelectorAll('[data-rich-control]')], states = [];
  const basis = () => ({generation:one(form,'[name="base_generation"]').value,hash:one(form,'[name="base_current_hash"]').value,csrf:one(form,'[name="csrfmiddlewaretoken"]').value,action:form.action});
  const sameBasis = snapshot => JSON.stringify(snapshot) === JSON.stringify(basis());
  let active = null, fatal = false, disposed = false, dynamicSheet, historyBudgetQueued = false;
  const readyOtherControls = () => [['[data-price-control]','priceReady'],['[data-process-control]','processReady'],['[data-links-control]','linksReady'],['[data-actions-control]','actionsReady']].every(([selector,key]) => !form.querySelector(selector) || form.dataset[key] === '1');
  const updateSave = () => {
    const ready = !fatal && !disposed && form.dataset.editorError !== '1' && readyOtherControls() && states.length === controls.length && states.every(state => state.mode === 'visual' && !state.pending && !state.candidate);
    form.dataset.editorReady = ready ? '1' : '0';
    save.disabled = !ready || form.hasAttribute('data-prices-only') && form.querySelector('[data-price-changed]')?.value !== '1';
  };
  const show = (state,text,error = false) => {
    state.status.textContent = text; state.status.dataset.error = error ? '1' : '0';
  };
  const safeError = (state,code) => {
    const messages = {
      EDITOR_SELECTION_STALE:'Сначала выберите текст в этом поле. Выделение другого поля использовать нельзя.',
      EDITOR_SELECT_LINK_TEXT:'Выделите текст, к которому нужно добавить ссылку.',
      EDITOR_LINK_INVALID:'Нужен безопасный адрес: https://… либо внутренний путь сайта.',
      EDITOR_SELECT_TABLE:'Поставьте курсор в простую таблицу.',
      EDITOR_SELECT_COMPLEX_TABLE:'Выберите сложную таблицу нажатием на неё, затем нажмите «Текст ячейки».',
      EDITOR_TABLE_UNSUPPORTED:'Эта структурная команда недоступна для выбранной таблицы. Её текст можно менять отдельно.',
      EDITOR_FORMAT_INVALID:'Проверьте значение: размер 8–72 px, отступы 0–64 px, ячейки 0–32 px.',
      EDITOR_PROTECTED_H1:'Сотрудник не может менять заголовок H1. Остальной текст можно редактировать.',
      EDITOR_SOURCE_STALE:'Исходник или поле уже изменились. Проверьте актуальный HTML ещё раз.',
      EDITOR_TABLE_TEXT_STALE:'Содержимое или выделение таблицы изменилось. Откройте редактирование ячейки заново.',
      EDITOR_CANDIDATE_LIMIT:'Достигнут лимит содержимого. Последняя операция не применена; прежний текст сохранён.',
      EDITOR_SOURCE_METADATA_LIMIT:'Достигнут лимит представления сложного текста. Последняя операция не применена; исходник и прежний текст сохранены.',
      EDITOR_RULE_BUDGET:'Слишком много разных вариантов оформления. Последняя операция не применена.',
    };
    show(state,messages[code] || 'Операция не применена. Текущее содержимое сохранено; проверьте выделение и допустимый формат.',true);
  };
  const invalidate = state => {
    state.epoch++; state.pending = false; state.candidate = null;
    state.abort?.abort(); state.abort = null;
    state.applyButton.disabled = true; state.review.hidden = true;
    state.reviewCode.textContent = ''; state.reviewSummary.textContent = '';
  };
  const canonicalFor = state => state.api ? state.api.getCanonical() : state.initial;
  const combinedFacts = (replacement = null,html = '') => {
    const atoms = new Set(); let totalBytes = 0, nodes = 0, visible = 0;
    for (const state of states) {
      const value = state === replacement ? html : canonicalFor(state), facts = readCanonical(value);
      totalBytes += facts.byteLength; nodes += facts.nodes; visible += facts.visible;
      for (const atom of facts.atoms) atoms.add(atom);
      if (atoms.size > 2048 || totalBytes > 1048576 || nodes > 20000 || visible > 200000) fail('EDITOR_CANDIDATE_LIMIT');
    }
    return atoms;
  };
  const installStyles = atoms => {
    const rules = compileRules(atoms);
    if (!dynamicSheet) { if (rules.length) fail('EDITOR_STYLESHEET_REQUIRED'); return; }
    const previous = [...dynamicSheet.cssRules].map(rule => rule.cssText);
    try {
      while (dynamicSheet.cssRules.length) dynamicSheet.deleteRule(dynamicSheet.cssRules.length-1);
      for (const rule of rules) dynamicSheet.insertRule(rule,dynamicSheet.cssRules.length);
    } catch (error) {
      try {
        while (dynamicSheet.cssRules.length) dynamicSheet.deleteRule(dynamicSheet.cssRules.length-1);
        for (const rule of previous) dynamicSheet.insertRule(rule,dynamicSheet.cssRules.length);
      } catch { /* The form is blocked below; content/carriers are untouched. */ }
      fatal = true; updateSave(); fail('EDITOR_STYLESHEET_REQUIRED');
    }
  };
  const enforceHistoryBudget = () => {
    const estimate = () => states.reduce((sum,state) => { const facts = state.api?.getHistoryFacts(); return sum+(facts ? (facts.maxBytes+facts.maxSourceMetadataBytes)*facts.events : 0); },0);
    let remaining = states.filter(state => state.api && state.api.getHistoryFacts().events).sort((a,b) => {
      if (a === active) return 1; if (b === active) return -1;
      return a.api.getHistoryFacts().lastUse-b.api.getHistoryFacts().lastUse;
    });
    while (estimate() > HISTORY_BUDGET && remaining.length) {
      const state = remaining.shift();
      if (state.api.getHistoryFacts().composing) continue;
      try {
        if (state.api.resetHistory()) { invalidate(state); show(state,'Достигнут общий лимит локальной истории. Старые отмены этого поля очищены; текст и оформление сохранены.'); }
      } catch (error) {
        state.api.block(); state.historyStopped = true;
        for (const control of state.toolbar.querySelectorAll('button,input,select')) control.disabled = true;
        show(state,'Не удалось безопасно ограничить историю. Ввод в этом поле остановлен; уже введённое корректное содержимое можно сохранить.',true);
      }
    }
    updateSave();
  };
  const queueHistoryBudget = () => {
    if (historyBudgetQueued || disposed) return;
    historyBudgetQueued = true;
    queueMicrotask(() => {
      historyBudgetQueued = false;
      if (!disposed) enforceHistoryBudget();
    });
  };
  const setMode = (state,mode) => {
    invalidate(state); state.mode = mode;
    state.htmlPanel.hidden = mode !== 'html'; state.host.hidden = mode === 'html';
    for (const control of state.toolbar.querySelectorAll('button,input,select')) control.disabled = state.historyStopped || mode === 'html' && !control.hasAttribute('data-rich-mode');
    for (const control of state.toolbar.querySelectorAll('[data-rich-mode]')) control.setAttribute('aria-pressed',String(control.dataset.richMode === mode));
    updateSave();
  };
  const capture = state => ({request:++state.request,epoch:state.epoch,source:state.source.value,view:state.api.getView(),editorState:state.api.getState(),basis:basis(),field:state.field,control:state.control});
  const matches = (state,snapshot) => !disposed && !fatal && state.mode === 'html' && state.control.isConnected
    && active === state && snapshot.control === state.control && snapshot.field === state.field
    && snapshot.request === state.request && snapshot.epoch === state.epoch && snapshot.source === state.source.value
    && snapshot.view === state.api.getView() && snapshot.editorState === state.api.getState() && sameBasis(snapshot.basis);
  const applyCandidate = (state,candidate) => {
    if (!matches(state,candidate.snapshot)) { invalidate(state); safeError(state,'EDITOR_SOURCE_STALE'); updateSave(); return; }
    try {
      readCanonical(candidate.html); combinedFacts(state,candidate.html);
      state.api.applyCheckedHTML(candidate.html,candidate.snapshot.editorState);
      setMode(state,'visual'); state.api.getView().focus();
      show(state,'Проверенный HTML применён. Для публикации нажмите «Сохранить».');
    } catch (error) { invalidate(state); safeError(state,error.code); updateSave(); }
  };
  const checkSource = async state => {
    invalidate(state);
    let endpoint;
    try {
      endpoint = new URL(form.dataset.richCheckUrl,location.href);
      if (endpoint.origin !== location.origin || endpoint.search || endpoint.hash || !/^\/manage\/pages\/[0-9a-f-]{36}\/rich-check\/$/u.test(endpoint.pathname)) fail('EDITOR_CHECK_ENDPOINT');
      if (bytes(state.source.value) > 1048576) fail('EDITOR_CANDIDATE_LIMIT');
    } catch (error) { safeError(state,error.code); updateSave(); return; }
    const snapshot = capture(state), abort = new AbortController(); state.abort = abort; state.pending = true;
    show(state,'Проверяю HTML. До принятия результата визуальный текст остаётся прежним.'); updateSave();
    try {
      const body = new URLSearchParams({field:state.field,source:snapshot.source,base_generation:snapshot.basis.generation,base_current_hash:snapshot.basis.hash,csrfmiddlewaretoken:snapshot.basis.csrf});
      const response = await fetch(endpoint.href,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8','X-CSRFToken':snapshot.basis.csrf},body,signal:abort.signal});
      if (!matches(state,snapshot)) return;
      const contentType = response.headers.get('Content-Type') || '';
      if (!contentType.startsWith('application/json')) fail('EDITOR_CHECK_FAILED');
      const raw = await response.text(); if (!matches(state,snapshot)) return;
      if (bytes(raw) > 2*1048576) fail('EDITOR_CHECK_FAILED');
      const result = JSON.parse(raw);
      if (!response.ok || !result || typeof result.canonical !== 'string' || typeof result.normalized !== 'boolean') fail('EDITOR_CHECK_REJECTED');
      readCanonical(result.canonical); combinedFacts(state,result.canonical);
      if (!matches(state,snapshot)) return;
      state.pending = false; state.abort = null;
      const candidate = {html:result.canonical,snapshot};
      if (!result.normalized && result.canonical === snapshot.source) { applyCandidate(state,candidate); return; }
      state.candidate = candidate; state.review.hidden = false; state.applyButton.disabled = false;
      state.reviewSummary.textContent = 'Проверка подготовила допустимый HTML. Исходник: '+bytes(snapshot.source)+' байт; результат: '+bytes(result.canonical)+' байт. Визуальный текст изменится только после вашего принятия.';
      state.reviewCode.textContent = result.canonical;
      show(state,'Просмотрите проверенный вариант и нажмите «Применить проверенный HTML».'); updateSave();
    } catch (error) {
      if (error.name === 'AbortError' || !matches(state,snapshot)) return;
      state.pending = false; state.abort = null;
      show(state,error.code === 'EDITOR_CHECK_REJECTED' ? 'HTML отклонён. Проверьте теги, структуру, ссылки и допустимые значения оформления. Исходник сохранён в поле.' : 'Проверка не завершилась. Исходник и визуальный текст сохранены; можно повторить проверку.',true);
      updateSave();
    }
  };
  const openBridge = state => {
    const snapshot = state.api.textBridge(); let index = 0;
    state.bridge.hidden = false; state.bridge.replaceChildren();
    const title = make('p','rich-panel-heading','Текст сложной таблицы'), info = make('p','rich-panel-note','Меняется только выбранный текстовый фрагмент. Ячейки, подпись, объединения и соседнее оформление сохраняются.');
    const label = make('label','rich-bridge-label'), area = make('textarea','rich-bridge-source');
    const caption = make('span'); label.append(caption,area);
    const navigate = direction => { const next = index+direction; if (next < 0 || next >= snapshot.runs.length) return; index = next; render(); };
    const previous = button('← Фрагмент',() => navigate(-1)), next = button('Фрагмент →',() => navigate(1));
    const render = () => { const run = snapshot.runs[index]; caption.textContent = run.label+' · '+(index+1)+' / '+snapshot.runs.length; area.value = run.text; previous.disabled = index === 0; next.disabled = index === snapshot.runs.length-1; };
    state.bridge.append(title,info,label,previous,next,button('Применить текст',() => {
      try { state.api.applyTextBridge(snapshot,index,area.value); state.bridge.hidden = true; show(state,'Текст таблицы изменён. Сохраните страницу.'); }
      catch (error) { safeError(state,error.code); }
    }),button('Отмена',() => { state.bridge.hidden = true; }));
    render(); area.focus();
  };

  // Capture all original strings before replacing any SSR content. Unmounted
  // fields consume the same aggregate caps during each subsequent mount.
  for (const control of controls) {
    const host = one(control,'[data-rich-editor]'), changed = one(control,'[data-rich-changed]'), value = one(control,'[data-rich-value]'), initial = one(control,'[data-rich-initial]');
    if (initial.tagName !== 'TEXTAREA' || !initial.hidden || !initial.disabled || initial.hasAttribute('name') || changed.value !== '0' || !value.disabled || !changed.name.endsWith('.changed')) fail('EDITOR_FORM_SHAPE');
    readCanonical(initial.value);
    const field = changed.name.slice(0,-8);
    if (!/^(?:rich\.[a-z_]+|actions\.(?:0|[1-9][0-9]*)\.body)$/u.test(field)) fail('EDITOR_FORM_SHAPE');
    const state = {control,host,changed,value,initial:initial.value,field,toolbar:one(control,'.rich-toolbar-full'),epoch:0,request:0,pending:false,candidate:null,abort:null,api:null,mode:'visual',historyStopped:false};
    state.status = make('p','rich-editor-status'); state.status.setAttribute('role','status'); state.status.setAttribute('aria-live','polite');
    state.htmlPanel = make('div','rich-html-panel'); state.htmlPanel.hidden = true;
    const sourceLabel = make('label','rich-source-label','HTML содержимого');
    state.source = make('textarea','rich-html-source'); state.source.spellcheck = false; sourceLabel.append(state.source);
    state.review = make('div','rich-html-review'); state.review.hidden = true;
    state.reviewSummary = make('p','rich-panel-note'); const details = make('details'), summary = make('summary','','Показать проверенный HTML');
    state.reviewCode = make('pre','rich-html-result'); details.append(summary,state.reviewCode); state.review.append(state.reviewSummary,details);
    state.applyButton = button('Применить проверенный HTML',() => { if (state.candidate) applyCandidate(state,state.candidate); }); state.applyButton.disabled = true;
    state.htmlPanel.append(make('p','rich-panel-note','Исходник не исполняется и не показывается до серверной проверки. Сохранение доступно после возврата в визуальный режим.'),sourceLabel,button('Проверить HTML',() => checkSource(state)),state.applyButton,button('Отменить изменения HTML',() => { state.source.value = ''; setMode(state,'visual'); show(state,'Изменения исходника отменены. Визуальный текст сохранён.'); }),state.review);
    state.bridge = make('div','rich-table-text-panel'); state.bridge.hidden = true;
    control.append(state.htmlPanel,state.bridge,state.status);
    state.source.addEventListener('input',() => { invalidate(state); show(state,'HTML изменён. Перед показом и сохранением нужна проверка.'); updateSave(); });
    states.push(state);
  }
  if (states.length) {
    const sheetLink = document.querySelector('link[data-rich-dynamic-sheet]');
    if (!sheetLink || new URL(sheetLink.href,location.href).origin !== location.origin || !sheetLink.sheet) fail('EDITOR_STYLESHEET_REQUIRED');
    dynamicSheet = sheetLink.sheet;
    // This sheet is dedicated to this mount; no unrelated stylesheet touched.
    if (dynamicSheet.cssRules.length) fail('EDITOR_STYLESHEET_OWNERSHIP');
    installStyles(combinedFacts());
  }
  for (const state of states) {
    state.api = createRichEditor(state.host,{approvedHtml:state.initial,owner,field:state.field,
      validateCandidate:html => installStyles(combinedFacts(state,html)),
      onSelection:() => {},
      onHistoryChange:queueHistoryBudget,
      onFault:code => { if (code === 'EDITOR_STYLESHEET_REQUIRED') { fatal = true; state.api?.block(); } safeError(state,code); updateSave(); },
      onChange:(html,changed) => {
        invalidate(state);
        if (changed) {
          state.changed.value = html === state.initial ? '0' : '1';
          state.value.value = state.changed.value === '1' ? html : ''; state.value.disabled = state.changed.value !== '1';
          state.bridge.hidden = true;
        }
        queueHistoryBudget(); updateSave();
      },
    });
    for (const control of state.toolbar.querySelectorAll('button,input,select')) control.disabled = false;
    state.toolbar.addEventListener('pointerdown',event => {
      state.api.rememberSelection();
      if (event.target.closest('button')) event.preventDefault();
    });
    state.toolbar.addEventListener('click',event => {
      const modeButton = event.target.closest('[data-rich-mode]');
      if (modeButton) {
        if (modeButton.dataset.richMode === 'html' && state.mode !== 'html') { state.source.value = state.api.getCanonical(); setMode(state,'html'); state.source.focus(); }
        else if (modeButton.dataset.richMode === 'visual' && state.mode === 'html') { show(state,'Сначала проверьте HTML и примените результат либо отмените изменения исходника.'); state.source.focus(); }
        return;
      }
      const action = event.target.closest('[data-rich-action]'); if (!action || state.mode !== 'visual') return;
      try {
        if (action.dataset.richAction === 'tableText') { openBridge(state); return; }
        const name = action.dataset.richAction;
        const value = name === 'link' ? one(state.toolbar,'[data-rich-link]').value
          : name === 'tablePadding' ? controlNumber(one(state.toolbar,'[data-rich-table-padding]').value,32)
          : name === 'transparent' ? 'transparent' : undefined;
        state.api.command(name === 'transparent' ? 'bg' : name,value);
        show(state,'');
      } catch (error) { safeError(state,error.code); }
    });
    one(state.toolbar,'[data-rich-block]').addEventListener('change',event => {
      try { const value = event.target.value; state.api.command(/^h[123]$/u.test(value) ? 'heading' : value === 'p' ? 'paragraph' : 'blockquote',/^h[123]$/u.test(value) ? Number(value[1]) : undefined); show(state,''); event.target.focus({preventScroll:true}); }
      catch (error) { safeError(state,error.code); }
    });
    for (const control of state.toolbar.querySelectorAll('[data-rich-format]')) control.addEventListener('change',() => {
      try {
        const name = control.dataset.richFormat;
        const value = name === 'size' ? controlNumber(control.value,72,8,true) : ['mt','mr','mb','ml'].includes(name) ? controlNumber(control.value,64) : control.value;
        state.api.command(name,value); show(state,''); control.focus({preventScroll:true});
      } catch (error) { safeError(state,error.code); }
    });
    state.host.addEventListener('focusin',() => { state.api.rememberSelection(); });
  }
  form.addEventListener('focusin',event => {
    const next = states.find(state => state.control.contains(event.target)) || null;
    if (next !== active) {
      if (active) { invalidate(active); active.api.clearBookmark(); active.bridge.hidden = true; }
      active = next; updateSave();
    }
  });
  const outsideFocus = event => {
    if (!form.contains(event.target) && active) {
      invalidate(active); active.api.clearBookmark(); active.bridge.hidden = true;
      active = null; updateSave();
    }
  };
  document.addEventListener('focusin',outsideFocus);
  for (const name of ['input','change']) form.addEventListener(name,() => queueMicrotask(updateSave),true);
  form.addEventListener('submit',event => {
    try {
      updateSave();
      if (save.disabled || fatal || disposed || states.some(state => state.mode !== 'visual' || state.pending || state.candidate)) fail('EDITOR_SOURCE_UNCHECKED');
      installStyles(combinedFacts());
      for (const state of states) {
        if (state.changed.value !== '1') { state.value.disabled = true; continue; }
        const html = state.api.getCanonical(); readCanonical(html); state.value.value = html; state.value.disabled = false;
      }
    } catch (error) {
      event.preventDefault();
      generalError.hidden = false; generalError.textContent = 'Сохранение остановлено: сначала проверьте HTML и вернитесь в визуальный режим либо исправьте указанную ошибку. Введённый текст остаётся на странице.';
    }
  });
  const dispose = () => {
    if (disposed) return; disposed = true;
    document.removeEventListener('focusin',outsideFocus);
    for (const state of states) { invalidate(state); state.source.value = ''; state.reviewCode.textContent = ''; state.api.destroy(); }
    if (dynamicSheet) while (dynamicSheet.cssRules.length) dynamicSheet.deleteRule(dynamicSheet.cssRules.length-1);
    updateSave();
  };
  window.addEventListener('pagehide',dispose,{once:true});
  updateSave();
}

export function mountFullEditors() {
  for (const form of document.querySelectorAll('[data-editor-form]')) {
    if (form.dataset.fullEditorMounted === '1') continue;
    try { mountForm(form); form.dataset.fullEditorMounted = '1'; }
    catch (error) {
      form.dataset.editorReady = '0'; form.dataset.editorError = '1';
      for (const control of form.querySelectorAll('.rich-toolbar-full button,.rich-toolbar-full input,.rich-toolbar-full select')) control.disabled = true;
      for (const surface of form.querySelectorAll('[contenteditable=true]')) surface.setAttribute('contenteditable','false');
      const save = form.querySelector('[data-editor-save]'); if (save) save.disabled = true;
      const message = form.querySelector('[data-editor-error-message]');
      if (message) { message.hidden = false; message.textContent = 'Полный редактор не удалось безопасно подготовить. Сохранённое содержимое остаётся доступным; сохранение изменений заблокировано.'; }
    }
  }
}
