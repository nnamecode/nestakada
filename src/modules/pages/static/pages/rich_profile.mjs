/* AP09-FULL closed client profile. Server validation remains authoritative.
 * This module never parses unchecked HTML into a DOM or accepts CSS source. */
export const MAX_BYTES = 1048576;
export const MAX_NODES = 20000;
export const MAX_TEXT = 200000;
export const FONTS = Object.freeze({
  inter: 'Inter,Arial,sans-serif', oswald: 'Oswald,Arial,sans-serif', arial: 'Arial,sans-serif',
  georgia: 'Georgia,serif', 'times-new-roman': '"Times New Roman",serif',
  'courier-new': '"Courier New",monospace',
});
export const FORMAT = Object.freeze(['font', 'size', 'fg', 'bg']);
export const BLOCK = Object.freeze(['align', 'mt', 'mr', 'mb', 'ml']);
const TAGS = new Set(['p','br','h1','h2','h3','blockquote','ul','ol','li','strong','em','u','s','sub','sup','a','span','table','caption','thead','tbody','tr','th','td']);
const INLINE = new Set(['br','strong','em','u','s','sub','sup','a','span']);
const ALIGN = new Set(['p','h1','h2','h3','blockquote','th','td']);
const MARGINS = new Set(['p','h1','h2','h3','blockquote','ul','ol','table']);
const OWN = Object.freeze({a:['href','title'], th:['colspan','rowspan','scope'], td:['colspan','rowspan']});
export function fail(code) { const error = new Error(code); error.code = code; throw error; }
export const bytes = value => new TextEncoder().encode(value).length;
export const escapeText = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('\u00a0','&nbsp;');
export const escapeAttr = value => escapeText(value).replaceAll('"','&quot;');

export function preparePlainPaste(plain) {
  if (typeof plain !== 'string' || bytes(plain) > MAX_BYTES) fail('EDITOR_CANDIDATE_LIMIT');
  const normalized = plain.replace(/\r\n?/gu,'\n').normalize('NFC');
  let nodes = 0, visible = 0, inText = false;
  // Count before split()/PM node creation: a MiB of newlines must not allocate
  // a million hardBreak nodes before the normal document filter can refuse it.
  for (const char of normalized) {
    if (char === '\n') { nodes++; inText = false; }
    else {
      const code = char.codePointAt(0);
      if (code < 32 || code === 127 || code >= 0xd800 && code <= 0xdfff) fail('EDITOR_CANDIDATE_INVALID');
      visible++; if (!inText) { nodes++; inText = true; }
    }
    if (nodes > MAX_NODES || visible > MAX_TEXT) fail('EDITOR_CANDIDATE_LIMIT');
  }
  return normalized;
}

export function canonicalNumber(value, max, min = 0, decimal = false) {
  if (typeof value !== 'string' || value.length > 16 || !(decimal ? /^(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$/u : /^(?:0|[1-9][0-9]*)$/u).test(value)) fail('EDITOR_FORMAT_INVALID');
  const numeric = Number(value);
  if (!Number.isFinite(numeric) || numeric < min || numeric > max) fail('EDITOR_FORMAT_INVALID');
  return value;
}
export function controlNumber(value, max, min = 0, decimal = false) {
  if (typeof value !== 'string' || value.length > 16 || !/^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/u.test(value)) fail('EDITOR_FORMAT_INVALID');
  const normalized = value.includes('.') ? value.replace(/0+$/u,'').replace(/\.$/u,'') : value;
  return canonicalNumber(normalized,max,min,decimal);
}
export function formatValue(name, value) {
  if (value === null || value === undefined) return null;
  if (typeof value !== 'string') fail('EDITOR_FORMAT_INVALID');
  if (name === 'font') { if (!Object.hasOwn(FONTS,value)) fail('EDITOR_FORMAT_INVALID'); }
  else if (name === 'size') canonicalNumber(value,72,8,true);
  else if (name === 'fg' || name === 'bg') { if (!(name === 'bg' && value === 'transparent') && !/^#[0-9a-f]{6}$/u.test(value)) fail('EDITOR_FORMAT_INVALID'); }
  else if (name === 'align') { if (!['left','center','right','justify'].includes(value)) fail('EDITOR_FORMAT_INVALID'); }
  else if (['mt','mr','mb','ml'].includes(name)) canonicalNumber(value,64);
  else if (name === 'cellpad') canonicalNumber(value,32);
  else fail('EDITOR_FORMAT_INVALID');
  return value;
}
export function carrierAttrs(attrs, names) {
  const output = {};
  for (const name of names) { const value = formatValue(name,attrs[name]); if (value !== null) output['data-es-'+name] = value; }
  return output;
}
export function htmlAttrs(attrs, tag = '') {
  const own = OWN[tag] || [];
  const keys = [...own.filter(name => attrs[name] !== null && attrs[name] !== undefined),
    ...Object.keys(attrs).filter(name => !own.includes(name) && attrs[name] !== null && attrs[name] !== undefined).sort()];
  return keys.map(name => ' '+name+'="'+escapeAttr(attrs[name])+'"').join('');
}
export function validHref(value) {
  if (typeof value !== 'string' || !value || value.length > 2048 || /[\s\\\u0000-\u001f\u007f]/u.test(value) || /%(?![0-9a-f]{2})/iu.test(value)) return false;
  try {
    const parsed = new URL(value,'https://editor.invalid');
    const path = decodeURIComponent(parsed.pathname), query = decodeURIComponent(parsed.search);
    if (/[\s\\\u0000-\u001f\u007f]/u.test(path+query)) return false;
    if (value.startsWith('https://')) {
      const authority = value.slice(8).split(/[/?#]/u,1)[0];
      const labels = parsed.hostname.split('.');
      return !parsed.username && !parsed.password && !parsed.port && !parsed.hash && authority.toLowerCase() === parsed.hostname && !authority.includes(':')
        && labels.length >= 2 && labels.every(label => /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/u.test(label));
    }
    return value.startsWith('/') && !value.startsWith('//') && !parsed.hash
      && ['', '?page=1','?page=2'].includes(parsed.search)
      && !path.split('/').some(part => part === '.' || part === '..')
      && !decodeURIComponent(value.split('?',1)[0]).split('/').some(part => part === '.' || part === '..');
  } catch { return false; }
}

// Text tokens are decoded without assigning user content to innerHTML.
export function decodeText(value) {
  return value.replace(/&(?:[A-Za-z][A-Za-z0-9]+|#(?:[0-9]+|x[0-9a-f]+));/gu, entity => {
    const named = {'&amp;':'&','&lt;':'<','&gt;':'>','&quot;':'"','&apos;':"'",'&nbsp;':'\u00a0'};
    if (Object.hasOwn(named,entity)) return named[entity];
    if (entity[1] !== '#') {
      // Only a previously isolated token with no literal '<' reaches this
      // inert decoder. Entities cannot introduce markup into its parse.
      const doc = new DOMParser().parseFromString('<!doctype html><body>'+entity+'</body>','text/html');
      if (doc.body.children.length || doc.body.textContent === entity) fail('EDITOR_ENTITY_INVALID');
      return doc.body.textContent;
    }
    const number = entity[2] === 'x' ? parseInt(entity.slice(3,-1),16) : parseInt(entity.slice(2,-1),10);
    if (!number || number > 0x10ffff || number >= 0xd800 && number <= 0xdfff || number < 32 || number === 127) fail('EDITOR_ENTITY_INVALID');
    return String.fromCodePoint(number);
  });
}

export function readCanonical(html) {
  if (typeof html !== 'string' || bytes(html) > MAX_BYTES || html.normalize('NFC') !== html
      || /[\u0000-\u001f\u007f\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/u.test(html)) fail('EDITOR_CANDIDATE_INVALID');
  const root = {tag:'#root',attrs:{},children:[],start:0,end:html.length};
  const stack = [root], atoms = new Set(), h1 = [];
  let index = 0, nodes = 0, visible = 0, breaks = 0;
  const addNode = node => { if (++nodes > MAX_NODES) fail('EDITOR_CANDIDATE_LIMIT'); stack.at(-1).children.push(node); };
  while (index < html.length) {
    if (html[index] !== '<') {
      const found = html.indexOf('<',index), end = found < 0 ? html.length : found;
      const raw = html.slice(index,end), value = decodeText(raw);
      if (raw.includes('&') && /&(?!(?:[A-Za-z][A-Za-z0-9]+|#(?:[0-9]+|x[0-9a-f]+));)/u.test(raw)) fail('EDITOR_ENTITY_INVALID');
      visible += [...value].length;
      if (visible > MAX_TEXT) fail('EDITOR_CANDIDATE_LIMIT');
      addNode({tag:'#text',value,start:index,end}); index = end; continue;
    }
    const start = index;
    let cursor = index + 1, quote = false;
    for (;cursor < html.length;cursor++) {
      if (html[cursor] === '"') quote = !quote;
      if (html[cursor] === '>' && !quote) break;
    }
    if (cursor >= html.length || quote) fail('EDITOR_CANDIDATE_INVALID');
    const token = html.slice(index,cursor+1); index = cursor+1;
    const closing = /^<\/([a-z][a-z0-9]*)>$/u.exec(token);
    if (closing) {
      if (stack.length === 1 || stack.at(-1).tag !== closing[1]) fail('EDITOR_CANDIDATE_INVALID');
      const node = stack.pop(); node.end = index; node.closeStart = start;
      if (node.tag === 'span' && visible === node.visibleStart && breaks === node.breakStart) fail('EDITOR_SPAN_INVALID');
      if (node.tag === 'h1') h1.push(html.slice(node.start,node.end));
      continue;
    }
    const opening = /^<([a-z][a-z0-9]*)(.*)>$/u.exec(token);
    if (!opening || !TAGS.has(opening[1])) fail('EDITOR_TAG_INVALID');
    const tag = opening[1], attrs = {}, attrOrder = [];
    let rest = opening[2];
    while (rest) {
      const attr = /^ ([a-z][a-z0-9-]*)="([^"]*)"/u.exec(rest);
      if (!attr || Object.hasOwn(attrs,attr[1])) fail('EDITOR_ATTRIBUTE_INVALID');
      attrs[attr[1]] = decodeText(attr[2]); attrOrder.push(attr[1]); rest = rest.slice(attr[0].length);
    }
    for (const [name,value] of Object.entries(attrs)) {
      if (name.startsWith('data-es-')) {
        const key = name.slice(8);
        if (!(FORMAT.includes(key) && tag === 'span' || key === 'align' && ALIGN.has(tag)
            || ['mt','mr','mb','ml'].includes(key) && MARGINS.has(tag) || key === 'cellpad' && tag === 'table')) fail('EDITOR_ATTRIBUTE_INVALID');
        formatValue(key,value); atoms.add(name+'\0'+value);
      } else if (!(OWN[tag] || []).includes(name)) fail('EDITOR_ATTRIBUTE_INVALID');
      else if (name === 'href' && !validHref(value)) fail('EDITOR_LINK_INVALID');
      else if (name === 'title' && ([...value].length > 500 || /[\u0000-\u001f\u007f]/u.test(value))) fail('EDITOR_LINK_INVALID');
      else if (['colspan','rowspan'].includes(name) && !/^(?:[1-9]|[1-9][0-9]|100)$/u.test(value)) fail('EDITOR_TABLE_INVALID');
      else if (name === 'scope' && !['row','col'].includes(value)) fail('EDITOR_TABLE_INVALID');
    }
    if (tag === 'span' && !Object.keys(attrs).length) fail('EDITOR_ATTRIBUTE_INVALID');
    if (attrOrder.some(name => name.startsWith('data-es-')) && htmlAttrs(attrs,tag) !== opening[2]) fail('EDITOR_ATTRIBUTE_ORDER');
    if (stack.some(node => node.tag === 'span') && !INLINE.has(tag)) fail('EDITOR_SPAN_INVALID');
    if (atoms.size > 2048 || stack.length > 32) fail('EDITOR_CANDIDATE_LIMIT');
    const node = {tag,attrs,children:[],start,openEnd:index,end:index,closeStart:index,visibleStart:visible,breakStart:breaks}; addNode(node);
    if (tag === 'br') breaks++;
    if (tag !== 'br') stack.push(node);
  }
  if (stack.length !== 1) fail('EDITOR_CANDIDATE_INVALID');
  return {root,atoms,h1,nodes,visible,byteLength:bytes(html)};
}

export function compileRules(atoms) {
  if (atoms.size > 4096) fail('EDITOR_RULE_BUDGET');
  return [...atoms].sort().map(atom => {
    const [attribute,value] = atom.split('\0'), key = attribute.slice(8); formatValue(key,value);
    const selector = '.es-rich ['+attribute+'="'+value+'"]';
    const properties = {font:['font-family',FONTS[value]],size:['font-size',value+'px'],fg:['color',value],bg:['background-color',value],align:['text-align',value],mt:['margin-top',value+'px'],mr:['margin-right',value+'px'],mb:['margin-bottom',value+'px'],ml:['margin-left',value+'px']};
    if (key === 'cellpad') return selector+' > :is(thead,tbody) > tr > :is(th,td),'+selector+' > tr > :is(th,td){padding:'+value+'px!important}';
    const [property,cssValue] = properties[key]; return selector+'{'+property+':'+cssValue+'!important}';
  });
}
