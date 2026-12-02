/* Isolated AP09-FULL Tiptap typed adapter. No legacy application imports,
 * drafts, storage, media, template execution or HTTP authority. */
import {Editor,Node,Mark,Extension} from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import {Plugin,PluginKey,TextSelection,NodeSelection} from '@tiptap/pm/state';
import {closeHistory,undo,redo,undoDepth,redoDepth} from '@tiptap/pm/history';
import {splitListItem,liftListItem} from '@tiptap/pm/schema-list';
import {boundedHistory,resetHistory} from './rich_history.mjs';
import {sourceMetadataBytes,boundedContentStamp} from './rich_source_metadata.mjs';
import {proveDocumentTables,simpleTableJson,tableTransaction,selectedTable} from './table_editor.mjs';
import {FORMAT,BLOCK,carrierAttrs,htmlAttrs,formatValue,readCanonical,escapeText,decodeText,validHref,fail,bytes,preparePlainPaste} from './rich_profile.mjs';

const SEMANTIC = Object.freeze({bold:'strong',italic:'em',underline:'u',strike:'s',subscript:'sub',superscript:'sup'});
const TAG_MARK = Object.fromEntries(Object.entries(SEMANTIC).map(([name,tag]) => [tag,name]));
const INLINE = new Set(['br','strong','em','u','s','sub','sup','a','span']);
const BOUNDARY = new PluginKey('ap09CommandBoundary');
const attrDefinitions = names => Object.fromEntries(names.map(name => [name,{default:null,rendered:false}]));
const readAttrs = (node,names) => Object.fromEntries(names.map(name => [name,node.attrs['data-es-'+name] ?? null]));

function parseApproved(html,owner) {
  const facts = readCanonical(html);
  const dom = new DOMParser().parseFromString(html,'text/html');
  let slots = 0, pmNodes = 0;
  const inline = (nodes,marks = []) => {
    const output = [];
    for (const node of nodes) {
      const isDOM = typeof node.nodeType === 'number';
      const tag = isDOM ? node.nodeType === 3 ? '#text' : node.localName : node.tag;
      const attrs = isDOM ? Object.fromEntries([...node.attributes || []].map(attr => [attr.name,attr.value])) : node.attrs;
      const children = isDOM ? node.childNodes : node.children;
      if (tag === '#text') { const value = isDOM ? node.data : node.value; if (value) output.push({type:'text',text:value,marks}); continue; }
      if (!INLINE.has(tag)) fail('EDITOR_INLINE_UNSUPPORTED');
      if (tag === 'br') { output.push({type:'hardBreak',marks}); continue; }
      let next = [...marks];
      if (TAG_MARK[tag]) next.push({type:TAG_MARK[tag]});
      else if (tag === 'span') {
        const previous = next.find(mark => mark.type === 'esFormat');
        const formats = Object.fromEntries(FORMAT.filter(name => attrs['data-es-'+name] !== undefined).map(name => [name,attrs['data-es-'+name]]));
        next = next.filter(mark => mark.type !== 'esFormat');
        next.push({type:'esFormat',attrs:{...previous?.attrs,...formats}});
      } else if (tag === 'a') next.push({type:'esLink',attrs:{href:attrs.href ?? null,title:attrs.title ?? null}});
      output.push(...inline(children,next));
    }
    return output;
  };
  const opaque = node => ({type:'esOpaque',attrs:{html:html.slice(node.start,node.end),kind:node.tag}});
  const blocks = nodes => {
    const output = []; let pending = [];
    const flush = () => { if (pending.length) { output.push({type:'paragraph',attrs:{esUnwrapped:true},content:inline(pending)}); pending = []; } };
    for (const node of nodes) {
      if (node.tag === '#text' || INLINE.has(node.tag)) { pending.push(node); continue; }
      flush();
      if (node.tag === 'h1' && !owner) { output.push(opaque(node)); continue; }
      if (node.tag === 'table') {
        const source = html.slice(node.start,node.end);
        const element = new DOMParser().parseFromString(source,'text/html').body.firstElementChild;
        const rich = element && simpleTableJson(element,inline,{remainingSlots:20000-slots,remainingPM:40000-pmNodes});
        if (rich) {
          slots += rich.content[0].content.reduce((sum,row) => sum+row.content.length,0);
          const stack = [rich]; while (stack.length) { const child = stack.pop(); pmNodes++; if (child.content) stack.push(...child.content); }
          output.push(rich);
        } else output.push(opaque(node));
        continue;
      }
      const attrs = readAttrs(node,BLOCK);
      if (node.tag === 'p' || /^h[123]$/u.test(node.tag)) {
        if (node.children.some(child => child.tag !== '#text' && !INLINE.has(child.tag))) { output.push(opaque(node)); continue; }
        output.push({type:node.tag === 'p' ? 'paragraph' : 'heading',attrs:{...attrs,...(node.tag !== 'p' ? {level:Number(node.tag[1])} : {})},content:inline(node.children)});
      } else if (node.tag === 'blockquote') {
        const content = blocks(node.children); output.push(content.length ? {type:'blockquote',attrs,content} : opaque(node));
      } else if (node.tag === 'ul' || node.tag === 'ol') {
        const items = []; let supported = true;
        for (const child of node.children) {
          if (child.tag === '#text' && !child.value.trim()) continue;
          if (child.tag !== 'li' || Object.keys(child.attrs).length) { supported = false; break; }
          const content = blocks(child.children);
          if (!content.length || content[0].type !== 'paragraph') content.unshift({type:'paragraph',attrs:{esUnwrapped:true}});
          items.push({type:'listItem',content});
        }
        output.push(supported && items.length ? {type:node.tag === 'ul' ? 'bulletList' : 'orderedList',attrs,content:items} : opaque(node));
      } else output.push(opaque(node));
    }
    flush(); return output;
  };
  // The lexical tree preserves source offsets. DOM parsing above is confined
  // to server-approved HTML and simple table promotion, never raw source.
  void dom;
  const content = blocks(facts.root.children), json = {type:'doc',content:content.length ? content : [{type:'paragraph'}]};
  let count = -1; const stack = [json];
  while (stack.length) { const node = stack.pop(); if (++count > 40000) fail('EDITOR_VISUAL_NODE_BUDGET'); if (node.content) stack.push(...node.content); }
  return json;
}

function serializeDocument(doc) {
  // Source-mode intent can change canonical bytes without changing semantic
  // content. Its exact source and content stamp travel in transient doc attrs,
  // therefore local Undo restores both together. They never enter POST data.
  sourceMetadataBytes(doc.attrs.esExactHTML,doc.attrs.esContentStamp);
  const currentStamp = boundedContentStamp(doc.content);
  if (typeof doc.attrs.esExactHTML === 'string'
      && doc.attrs.esContentStamp === currentStamp) return doc.attrs.esExactHTML;
  const wrap = (value,marks) => {
    for (const mark of [...marks].reverse()) {
      const name = mark.type.name;
      if (SEMANTIC[name]) value = '<'+SEMANTIC[name]+'>'+value+'</'+SEMANTIC[name]+'>';
      else if (name === 'esFormat') value = '<span'+htmlAttrs(carrierAttrs(mark.attrs,FORMAT))+'>'+value+'</span>';
      else if (name === 'esLink') { if (mark.attrs.href !== null && !validHref(mark.attrs.href)) fail('EDITOR_LINK_INVALID'); value = '<a'+htmlAttrs(mark.attrs,'a')+'>'+value+'</a>'; }
      else fail('EDITOR_MARK_UNSUPPORTED');
    }
    return value;
  };
  const children = node => { let value = ''; node.forEach(child => { value += serialize(child,node.type.name); }); return value; };
  const serialize = (node,parent = '') => {
    const name = node.type.name;
    if (name === 'text') return wrap(escapeText(node.text.normalize('NFC')),node.marks);
    if (name === 'hardBreak') return wrap('<br>',node.marks);
    if (name === 'esOpaque') { readCanonical(node.attrs.html); return node.attrs.html; }
    if (name === 'doc' || name === 'esTableBlock') return children(node);
    if (name === 'table') {
      const attrs = node.attrs.esCellPad === null ? {} : {'data-es-cellpad':String(node.attrs.esCellPad)};
      let head = '', body = '';
      node.forEach(row => { const value = '<tr>'+children(row)+'</tr>'; if (row.attrs.esSection === 'head') head += value; else if (row.attrs.esSection === 'body') body += value; else fail('EDITOR_TABLE_INVALID'); });
      return '<table'+htmlAttrs(attrs)+'>'+(head ? '<thead>'+head+'</thead>' : '')+(body ? '<tbody>'+body+'</tbody>' : '')+'</table>';
    }
    if (name === 'tableCell' || name === 'tableHeader') {
      const tag = name === 'tableHeader' ? 'th' : 'td';
      const attrs = {...(name === 'tableHeader' && node.attrs.esScope ? {scope:node.attrs.esScope} : {}),...carrierAttrs(node.attrs,['align'])};
      return '<'+tag+htmlAttrs(attrs,tag)+'>'+children(node)+'</'+tag+'>';
    }
    if (name === 'listItem') return '<li>'+children(node)+'</li>';
    const tag = {paragraph:'p',blockquote:'blockquote',bulletList:'ul',orderedList:'ol'}[name] || (name === 'heading' && [1,2,3].includes(node.attrs.level) ? 'h'+node.attrs.level : null);
    if (!tag) fail('EDITOR_NODE_UNSUPPORTED');
    const attrs = carrierAttrs(node.attrs,name === 'bulletList' || name === 'orderedList' ? ['mt','mr','mb','ml'] : BLOCK);
    if (name === 'paragraph' && node.attrs.esUnwrapped && !Object.keys(attrs).length) return children(node);
    return '<'+tag+htmlAttrs(attrs)+'>'+children(node)+'</'+tag+'>';
  };
  return serialize(doc);
}

export function createRichEditor(host,{approvedHtml,owner,field,onChange = () => {},onFault = () => {},onSelection = () => {},onHistoryChange = () => {},validateCandidate = () => {}}) {
  if (!(host instanceof HTMLElement) || typeof owner !== 'boolean' || typeof field !== 'string') fail('EDITOR_CONTEXT_INVALID');
  const initialFacts = readCanonical(approvedHtml);
  const initialH1 = initialFacts.h1;
  const visual = document.createElement('div'); visual.className = 'rich-visual es-rich';
  const originalChildren = [...host.childNodes];
  let editor, bookmark = null, destroyed = false, blocked = false;
  let maxBytes = bytes(approvedHtml), maxSourceMetadataBytes = 0, lastUse = performance.now();
  const historyPlugin = boundedHistory();
  const source = () => serializeDocument(editor.state.doc);
  const protect = html => { const facts = readCanonical(html); if (!owner && JSON.stringify(facts.h1) !== JSON.stringify(initialH1)) fail('EDITOR_PROTECTED_H1'); return facts; };
  const validate = doc => {
    proveDocumentTables(doc);
    const html = serializeDocument(doc);
    const facts = protect(html); validateCandidate(html); return {html,facts};
  };
  const report = error => onFault(error.code || 'EDITOR_OPERATION_FAILED');
  const attrsFor = names => attrDefinitions(names);
  const blockNode = (name,tag,content,extra = {}) => Node.create({
    name,group:'block',content,...extra,
    addAttributes:() => ({...attrsFor(name === 'bulletList' || name === 'orderedList' ? ['mt','mr','mb','ml'] : BLOCK),...(name === 'paragraph' ? {esUnwrapped:{default:false,rendered:false}} : {}),...(name === 'heading' ? {level:{default:2,rendered:false}} : {})}),
    parseHTML:() => [],
    renderHTML:({node}) => [name === 'heading' ? 'h'+node.attrs.level : tag,carrierAttrs(node.attrs,name === 'bulletList' || name === 'orderedList' ? ['mt','mr','mb','ml'] : BLOCK),0],
  });
  const marks = Object.entries(SEMANTIC).map(([name,tag]) => Mark.create({name,parseHTML:() => [],renderHTML:() => [tag,{},0]}));
  const format = Mark.create({name:'esFormat',addAttributes:() => attrsFor(FORMAT),parseHTML:() => [],renderHTML:({mark}) => ['span',carrierAttrs(mark.attrs,FORMAT),0]});
  const link = Mark.create({name:'esLink',inclusive:false,addAttributes:() => ({href:{default:null},title:{default:null}}),parseHTML:() => [],renderHTML:({mark}) => ['a',Object.fromEntries(Object.entries(mark.attrs).filter(([,value]) => value !== null)),0]});
  const opaque = Node.create({name:'esOpaque',group:'block',atom:true,isolating:true,selectable:true,draggable:false,
    addAttributes:() => ({html:{default:''},kind:{default:'table'}}),parseHTML:() => [],renderHTML:() => ['div',{'data-rich-opaque':''}],
    addNodeView:() => ({node,getPos,editor:ownEditor}) => {
      readCanonical(node.attrs.html);
      const dom = document.createElement('div'); dom.className = 'rich-opaque es-rich'; dom.contentEditable = 'false';
      const preview = new DOMParser().parseFromString(node.attrs.html,'text/html');
      for (const child of [...preview.body.childNodes]) dom.append(document.importNode(child,true));
      const note = document.createElement('p'); note.className = 'rich-opaque-note';
      note.textContent = node.attrs.kind === 'h1' && !owner ? 'Заголовок H1 защищён владельцем.' : 'Текст таблицы можно изменить через «Текст ячейки». Структурные команды доступны для простых таблиц.';
      dom.append(note);
      const select = event => {
        if (event.target.closest('a')) event.preventDefault();
        const pos = getPos(); if (typeof pos !== 'number' || ownEditor.isDestroyed) return;
        ownEditor.view.dispatch(ownEditor.state.tr.setSelection(NodeSelection.create(ownEditor.state.doc,pos)));
        ownEditor.view.focus();
        bookmark = {doc:ownEditor.state.doc,selection:ownEditor.state.selection}; onSelection();
      };
      dom.addEventListener('click',select);
      return {dom,stopEvent:event => event.type === 'click',destroy:() => dom.removeEventListener('click',select)};
    },
  });
  const tableWrapper = Node.create({name:'esTableBlock',group:'block',content:'table',isolating:true,parseHTML:() => [],renderHTML:() => ['div',{'class':'rich-table-scroll'},0]});
  const table = Node.create({name:'table',content:'tableRow+',isolating:true,addAttributes:() => ({esCellPad:{default:null,rendered:false}}),parseHTML:() => [],
    renderHTML:({node}) => ['table',node.attrs.esCellPad === null ? {} : {'data-es-cellpad':String(node.attrs.esCellPad)},['tbody',0]],
  });
  const tableRow = Node.create({name:'tableRow',content:'(tableCell|tableHeader)+',addAttributes:() => ({esSection:{default:'body',rendered:false}}),parseHTML:() => [],renderHTML:() => ['tr',{},0]});
  const cell = head => Node.create({name:head ? 'tableHeader' : 'tableCell',content:'paragraph',isolating:true,
    addAttributes:() => ({colspan:{default:1,rendered:false},rowspan:{default:1,rendered:false},...attrsFor(['align']),...(head ? {esScope:{default:null,rendered:false}} : {})}),
    parseHTML:() => [],renderHTML:({node}) => [head ? 'th' : 'td',{...(head && node.attrs.esScope ? {scope:node.attrs.esScope} : {}),...carrierAttrs(node.attrs,['align'])},0],
  });
  const safety = Extension.create({name:'ap09Safety',priority:1000,addProseMirrorPlugins:() => [historyPlugin,new Plugin({
    filterTransaction(transaction) {
      if (!transaction.docChanged) return true;
      if (blocked || destroyed) return false;
      try { validate(transaction.doc); return true; } catch (error) { report(error); return false; }
    },
    appendTransaction(transactions,oldState,newState) {
      if (!transactions.some(transaction => transaction.getMeta(BOUNDARY) === true)) return null;
      return closeHistory(newState.tr).setMeta('addToHistory',false);
    },
  })]});
  host.replaceChildren(visual);
  try {
  editor = new Editor({element:visual,injectCSS:false,enableInputRules:false,enablePasteRules:false,
    content:parseApproved(approvedHtml,owner),
    extensions:[StarterKit.configure({document:false,paragraph:false,heading:false,blockquote:false,bulletList:false,orderedList:false,listItem:false,bold:false,italic:false,underline:false,strike:false,link:false,code:false,codeBlock:false,horizontalRule:false,dropcursor:false,gapcursor:false,trailingNode:false,undoRedo:false}),
      Node.create({name:'doc',topNode:true,content:'block+',addAttributes:() => ({esExactHTML:{default:null,rendered:false},esContentStamp:{default:null,rendered:false}})}),
      blockNode('paragraph','p','inline*'),blockNode('heading','h2','inline*'),blockNode('blockquote','blockquote','block+'),blockNode('bulletList','ul','listItem+',{group:'block list'}),blockNode('orderedList','ol','listItem+',{group:'block list'}),
      Node.create({name:'listItem',content:'paragraph block*',defining:true,parseHTML:() => [],renderHTML:() => ['li',{},0]}),...marks,format,link,opaque,tableWrapper,table,tableRow,cell(false),cell(true),safety],
    editorProps:{attributes:{class:'rich-editor-surface es-rich',role:'textbox','aria-multiline':'true'},handleDOMEvents:{
      paste(view,event) {
        event.preventDefault();
        const plain = event.clipboardData?.getData('text/plain') || '';
        if (!plain) return true;
        try {
          const normalized = preparePlainPaste(plain);
          const parts = normalized.split('\n'), nodes = [];
          parts.forEach((value,index) => { if (index) nodes.push(view.state.schema.nodes.hardBreak.create()); if (value) nodes.push(view.state.schema.text(value,view.state.storedMarks || view.state.selection.$from.marks())); });
          const tr = closeHistory(view.state.tr).setMeta(BOUNDARY,true);
          const from = tr.selection.from; tr.deleteSelection();
          let position = from; for (const node of nodes) { tr.insert(position,node); position += node.nodeSize; }
          view.dispatch(tr.setSelection(TextSelection.create(tr.doc,position)));
        } catch (error) { report(error); } return true;
      },
      drop(view,event) { event.preventDefault(); return true; },
      dragstart(view,event) { event.preventDefault(); return true; },
      compositionend() { queueMicrotask(() => onChange(source(),false)); return false; },
    },
    handleClick(view,pos,event) { if (event.target.closest('a')) event.preventDefault(); return false; },
    handleKeyDown(view,event) {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && ['z','y','я'].includes(event.key.toLowerCase())) {
        event.preventDefault(); const forward = event.shiftKey || event.key.toLowerCase() === 'y';
        try { (forward ? redo : undo)(view.state,view.dispatch); } catch (error) { report(error); } return true;
      }
      if (event.key === 'Enter' && !event.ctrlKey && !event.metaKey && !event.altKey && !event.isComposing) {
        try {
          if (selectedTable(view.state.selection)) { event.preventDefault(); view.dispatch(view.state.tr.replaceSelectionWith(view.state.schema.nodes.hardBreak.create())); return true; }
          const point = view.state.selection.$from;
          let inList = false; for (let depth = point.depth;depth > 0;depth--) if (point.node(depth).type === view.state.schema.nodes.listItem) inList = true;
          if (inList && !event.shiftKey) {
            const command = point.parent.content.size === 0 ? liftListItem(view.state.schema.nodes.listItem) : splitListItem(view.state.schema.nodes.listItem);
            const accepted = command(view.state,tr => {
              closeHistory(tr); tr.setMeta(BOUNDARY,true); validate(tr.doc); view.dispatch(tr);
            });
            if (accepted) { event.preventDefault(); return true; }
          }
        } catch (error) { event.preventDefault(); report(error); return true; }
      }
      return false;
    }},
    onSelectionUpdate() {
      // A late selectionchange after focus moved to SEO must not re-arm an
      // abandoned range. Toolbar transfers only retain a previously captured
      // bookmark; they never capture native ranges while a foreign input owns focus.
      if (editor.view.hasFocus() && document.hasFocus()) bookmark = {doc:editor.state.doc,selection:editor.state.selection};
      lastUse = performance.now(); onSelection();
    },
    onTransaction() {
      // Tiptap may suppress onUpdate for a transaction whose resulting doc is
      // equal. History can still change, so accounting runs for every commit.
      try {
        const html = source(); maxBytes = Math.max(maxBytes,bytes(html));
        maxSourceMetadataBytes = Math.max(maxSourceMetadataBytes,sourceMetadataBytes(editor.state.doc.attrs.esExactHTML,editor.state.doc.attrs.esContentStamp));
        onHistoryChange();
      } catch (error) { blocked = true; editor.setEditable(false); report(error); }
    },
    onUpdate() {
      if (editor.view.hasFocus() && document.hasFocus()) bookmark = {doc:editor.state.doc,selection:editor.state.selection};
      lastUse = performance.now();
      try { onChange(source(),true); } catch (error) { blocked = true; editor.setEditable(false); report(error); }
    },
  });
  editor.view.dispatch(editor.state.tr.setDocAttribute('esExactHTML',approvedHtml)
    .setDocAttribute('esContentStamp',boundedContentStamp(editor.state.doc.content)).setMeta('addToHistory',false));
  } catch (error) {
    editor?.destroy(); host.replaceChildren(...originalChildren); throw error;
  }
  const selection = () => {
    if (destroyed || blocked || !host.isConnected || editor.isDestroyed) fail('EDITOR_SELECTION_STALE');
    const nativeOwnsFocus = editor.view.hasFocus() && document.hasFocus();
    const toolbar = host.closest('[data-rich-control]')?.querySelector('.rich-toolbar-full');
    if (!nativeOwnsFocus && !(document.hasFocus() && toolbar?.contains(document.activeElement))) fail('EDITOR_SELECTION_STALE');
    const native = document.getSelection();
    if (nativeOwnsFocus && native?.rangeCount === 1 && editor.view.dom.contains(native.anchorNode) && editor.view.dom.contains(native.focusNode)) {
      const current = editor.state.selection;
      if (current instanceof NodeSelection && current.node.type.name === 'esOpaque'
          && editor.state.doc.nodeAt(current.from) === current.node
          && bookmark?.doc === editor.state.doc && bookmark.selection.eq(current)) {
        const nodeDOM = editor.view.nodeDOM(current.from), range = native.getRangeAt(0);
        if (nodeDOM && editor.view.dom.contains(nodeDOM)) {
          const ownRange = document.createRange(); ownRange.selectNode(nodeDOM);
          const exact = range.compareBoundaryPoints(Range.START_TO_START,ownRange) === 0 && range.compareBoundaryPoints(Range.END_TO_END,ownRange) === 0;
          if (exact || nodeDOM.contains(native.anchorNode) && nodeDOM.contains(native.focusNode)) return current;
        }
      }
      const anchor = editor.view.posAtDOM(native.anchorNode,native.anchorOffset,1);
      const head = native.isCollapsed ? anchor : editor.view.posAtDOM(native.focusNode,native.focusOffset,1);
      const next = TextSelection.create(editor.state.doc,anchor,head);
      if (!next.$from.parent.inlineContent || !next.$to.parent.inlineContent) fail('EDITOR_SELECTION_UNSUPPORTED');
      bookmark = {doc:editor.state.doc,selection:next}; return next;
    }
    if (!bookmark || bookmark.doc !== editor.state.doc) fail('EDITOR_SELECTION_STALE');
    return bookmark.selection;
  };
  const dispatch = tr => {
    closeHistory(tr); tr.setMeta(BOUNDARY,true);
    validate(tr.doc); editor.view.dispatch(tr); editor.view.focus();
    bookmark = {doc:editor.state.doc,selection:editor.state.selection}; return true;
  };
  const api = {
    field,host,
    getCanonical:() => source(),
    getState:() => editor.state,
    getView:() => editor.view,
    getHistoryFacts:() => ({maxBytes,maxSourceMetadataBytes,events:undoDepth(editor.state)+redoDepth(editor.state),lastUse,composing:editor.view.composing}),
    clearBookmark:() => { bookmark = null; },
    rememberSelection:() => { try { selection(); } catch { bookmark = null; } },
    block:() => { blocked = true; editor.setEditable(false); },
    resetHistory:() => {
      if (editor.view.composing) return false;
      const state = editor.state, next = resetHistory(state,historyPlugin);
      if (editor.state !== state || editor.isDestroyed || !host.isConnected) fail('EDITOR_HISTORY_RESET_STALE');
      editor.view.updateState(next); maxBytes = bytes(source());
      maxSourceMetadataBytes = sourceMetadataBytes(editor.state.doc.attrs.esExactHTML,editor.state.doc.attrs.esContentStamp); return true;
    },
    applyCheckedHTML(html,capturedState) {
      if (editor.state !== capturedState || editor.isDestroyed || blocked) fail('EDITOR_SOURCE_STALE');
      protect(html);
      const json = parseApproved(html,owner), candidate = editor.schema.nodeFromJSON(json);
      const tr = editor.state.tr.replaceWith(0,editor.state.doc.content.size,candidate.content)
        .setDocAttribute('esExactHTML',html).setDocAttribute('esContentStamp',boundedContentStamp(candidate.content));
      dispatch(tr);
    },
    command(name,value) {
      const selected = selection(); lastUse = performance.now();
      if (name === 'undo' || name === 'redo') { (name === 'undo' ? undo : redo)(editor.state,editor.view.dispatch); editor.view.focus(); bookmark = {doc:editor.state.doc,selection:editor.state.selection}; return; }
      if (name.startsWith('table') && name !== 'tableText') return dispatch(tableTransaction(editor.state,selected,name,value));
      let chain = editor.chain().command(({tr}) => { if (!selected.eq(tr.selection)) tr.setSelection(selected); closeHistory(tr); tr.setMeta(BOUNDARY,true); return true; });
      if (Object.hasOwn(SEMANTIC,name)) chain = chain.toggleMark(name);
      else if (name === 'paragraph') chain = chain.setNode('paragraph',{esUnwrapped:false});
      else if (name === 'heading') { if (![1,2,3].includes(value) || !owner && value === 1) fail('EDITOR_PROTECTED_H1'); chain = chain.setNode('heading',{level:value}); }
      else if (name === 'blockquote') chain = chain.toggleWrap('blockquote');
      else if (name === 'bulletList' || name === 'orderedList') chain = chain.toggleList(name,'listItem');
      else if (FORMAT.includes(name)) { formatValue(name,value); chain = chain.setMark('esFormat',{[name]:value}); }
      else if (name === 'clearFormatting') {
        chain = chain.command(({tr,state}) => {
          for (const key of [...Object.keys(SEMANTIC),'esFormat']) { if (tr.selection.empty) tr.removeStoredMark(state.schema.marks[key]); else tr.removeMark(tr.selection.from,tr.selection.to,state.schema.marks[key]); }
          return true;
        });
      } else if (name === 'link') { if (!validHref(value)) fail('EDITOR_LINK_INVALID'); if (selected.empty) fail('EDITOR_SELECT_LINK_TEXT'); chain = chain.setMark('esLink',{href:value,title:null}); }
      else if (name === 'removeLink') chain = chain.unsetMark('esLink');
      else if (BLOCK.includes(name)) {
        formatValue(name,value);
        let target = null;
        for (let depth = selected.$from.depth;depth > 0;depth--) {
          const node = selected.$from.node(depth), type = node.type.name;
          if (name === 'align' && ['tableCell','tableHeader'].includes(type)) { target = {node,pos:selected.$from.before(depth)}; break; }
        }
        if (!target) {
          for (let depth = selected.$from.depth;depth > 0;depth--) {
            const node = selected.$from.node(depth), type = node.type.name;
            if (['paragraph','heading','blockquote'].includes(type) || name !== 'align' && ['bulletList','orderedList'].includes(type)) { target = {node,pos:selected.$from.before(depth)}; break; }
          }
        }
        if (!target) fail('EDITOR_SELECTION_UNSUPPORTED');
        const attrs = {...target.node.attrs,[name]:value}; if (target.node.type.name === 'paragraph') attrs.esUnwrapped = false;
        return dispatch(editor.state.tr.setSelection(selected).setNodeMarkup(target.pos,undefined,attrs));
      } else fail('EDITOR_COMMAND_UNSUPPORTED');
      const accepted = chain.command(({tr}) => { validate(tr.doc); return true; }).run();
      if (!accepted) fail('EDITOR_COMMAND_REFUSED'); editor.view.focus(); bookmark = {doc:editor.state.doc,selection:editor.state.selection};
    },
    textBridge() {
      const selected = selection();
      if (!(selected instanceof NodeSelection) || selected.node.type.name !== 'esOpaque' || selected.node.attrs.kind !== 'table') fail('EDITOR_SELECT_COMPLEX_TABLE');
      const html = selected.node.attrs.html, facts = readCanonical(html), runs = [], ownTextCells = new Set();
      const visit = (node,cell = null,locked = false) => {
        if (node.tag === 'h1' && !owner) locked = true;
        if (['td','th','caption'].includes(node.tag)) cell = node;
        if (node.tag === '#text' && cell && !locked) { ownTextCells.add(cell); runs.push({start:node.start,end:node.end,text:node.value,label:cell.tag === 'caption' ? 'Подпись таблицы' : 'Текст ячейки'}); }
        for (const child of node.children || []) visit(child,cell,locked);
        if (['td','th','caption'].includes(node.tag) && !locked && !ownTextCells.has(node)) runs.push({start:node.openEnd,end:node.openEnd,text:'',label:'Пустой текст ячейки'});
      };
      visit(facts.root);
      runs.sort((a,b) => a.start-b.start || a.end-b.end);
      if (!runs.length) fail('EDITOR_TABLE_TEXT_UNAVAILABLE');
      return {runs,html,doc:editor.state.doc,state:editor.state,view:editor.view,selection:selected,node:selected.node,pos:selected.from};
    },
    applyTextBridge(snapshot,index,value) {
      if (snapshot.doc !== editor.state.doc || snapshot.view !== editor.view
          || !snapshot.selection.eq(editor.state.selection) || editor.state.doc.nodeAt(snapshot.pos) !== snapshot.node
          || snapshot.node.attrs.html !== snapshot.html || !Number.isInteger(index) || !snapshot.runs[index]) fail('EDITOR_TABLE_TEXT_STALE');
      const run = snapshot.runs[index], html = snapshot.html.slice(0,run.start)+escapeText(value.normalize('NFC'))+snapshot.html.slice(run.end);
      if (value === run.text) return true;
      readCanonical(html);
      return dispatch(editor.state.tr.setNodeMarkup(snapshot.pos,undefined,{...snapshot.node.attrs,html}));
    },
    destroy() {
      if (destroyed) return; destroyed = true; bookmark = null; approvedHtml = ''; editor.destroy(); host.replaceChildren();
    },
  };
  return Object.freeze(api);
}

export {parseApproved,serializeDocument};
