// AP09-FULL offline build driver. Run only inside the reviewed bounded runner.
// Node builtins are the only code loaded before archive/installed-byte proof.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {createRequire} from 'node:module';

const ROOT = '/tmp/verified/node_modules';
const CACHE = '/cache';
const INSTALLED = CACHE + '/js/project/node_modules';
const SOURCE = '/source';
const OUTPUT = '/output';
const SOURCES = ['full_editor_entry.mjs', 'full_editor_core.mjs', 'rich_profile.mjs', 'rich_history.mjs', 'table_editor.mjs', 'rich_source_metadata.mjs', 'full_editor_history.test.mjs'];
const RECIPE = {
  'direct-pins.json': '6fd54615984e748e98d0d98fa2ca1ed47ad708bd0ddeb63d93a295537babd7de',
  'package.json': '61c16b5b48c9dfd686c3e7b6a70b1b3fc5c81720ccb50928cbe2b7d4342f8a75',
  'pnpm-lock.yaml': '30606d44defa218232418b780977a7707f4b6fb547fc8232e3afffb99bded7b6',
};
const MAX_FILE = 32 * 1024 * 1024;
const MAX_TAR = 128 * 1024 * 1024;
const MAX_TOTAL = 256 * 1024 * 1024;
const MAX_BUNDLE = 4 * 1024 * 1024;
const token = process.argv[2];
let builder = null;
const progress = {phase:'preflight',operation:null,activePackage:null,activeMember:null,verifiedPackages:0,verifiedInstalledFiles:0};
const admittedPackageNames = new Set();
const safeMember = value => typeof value === 'string' && value.length <= 256
  && /^[A-Za-z0-9_@./-]+$/u.test(value) && !value.split('/').includes('..') ? value : 'unmapped';
function setPhase(value) {
  progress.phase = value; progress.operation = null; progress.activePackage = null; progress.activeMember = null;
}
function traceIO(operation, root, target) {
  progress.operation = operation;
  const namespace = root === INSTALLED ? 'installed' : root === CACHE ? 'cache' : root === SOURCE ? 'source' : root === '/recipe' ? 'recipe' : 'unmapped';
  progress.activeMember = typeof target === 'string' && inside(root,target)
    ? safeMember(namespace+'/'+path.posix.relative(root,target)) : 'unmapped';
}
const hash = (bytes, algorithm = 'sha256') => createHash(algorithm).update(bytes).digest('hex');
const fail = code => { const error = new Error(code); error.code = code; throw error; };
const ensure = (condition, code) => { if (!condition) fail(code); };
const inside = (root, target) => target === root || target.startsWith(root + '/');
const relative = value => {
  ensure(typeof value === 'string' && value && !/[\x00-\x1f\x7f\\:]/u.test(value)
    && value.split('/').every(part => part && part !== '.' && part !== '..'), 'BUILD_PATH');
  return value;
};
async function ordinary(root, target, maximum = MAX_FILE) {
  ensure(inside(root, target), 'BUILD_PATH');
  let current = root;
  traceIO('lstat',root,root);
  const first = await fs.lstat(root);
  ensure(first.isDirectory() && !first.isSymbolicLink(), 'BUILD_PATH_ROOT');
  for (const part of path.posix.relative(root, target).split('/').filter(Boolean)) {
    current += '/' + part;
    traceIO('lstat',root,current);
    const info = await fs.lstat(current);
    ensure(!info.isSymbolicLink() && (info.isFile() || info.isDirectory()), 'BUILD_PATH_TYPE');
  }
  traceIO('lstat',root,target);
  const info = await fs.lstat(target);
  ensure(info.isFile() && info.size >= 0 && info.size <= maximum, 'BUILD_FILE_SIZE');
  traceIO('read',root,target);
  const bytes = await fs.readFile(target);
  ensure(bytes.length === info.size, 'BUILD_FILE_RACE');
  return bytes;
}
// Internal installed links are allowed only after walking every lexical segment.
// Resolving '..' before examining a symlink would be an admission bypass.
async function installedPath(target) {
  ensure(inside(INSTALLED, target), 'BUILD_INSTALLED_PATH');
  traceIO('lstat',INSTALLED,INSTALLED);
  const rootInfo = await fs.lstat(INSTALLED);
  ensure(rootInfo.isDirectory() && !rootInfo.isSymbolicLink(), 'BUILD_INSTALLED_ROOT');
  const pending = path.posix.relative(INSTALLED, target).split('/').filter(Boolean);
  const resolved = [], seen = new Set();
  let hops = 0;
  while (pending.length) {
    const part = pending.shift();
    if (part === '.') continue;
    if (part === '..') {
      ensure(resolved.length, 'BUILD_LINK_ESCAPE');
      resolved.pop(); continue;
    }
    ensure(part && !/[\x00-\x1f\x7f\\:]/u.test(part), 'BUILD_LINK_PATH');
    const current = INSTALLED + '/' + [...resolved, part].join('/');
    traceIO('lstat',INSTALLED,current);
    const stat = await fs.lstat(current);
    if (stat.isSymbolicLink()) {
      ensure(++hops <= 32 && !seen.has(current), 'BUILD_LINK_CYCLE'); seen.add(current);
      traceIO('readlink',INSTALLED,current);
      const link = await fs.readlink(current);
      ensure(link && !link.startsWith('/') && !/[\x00-\x1f\x7f\\:]/u.test(link), 'BUILD_LINK_TARGET');
      const segments = link.split('/'); ensure(segments.every(Boolean), 'BUILD_LINK_TARGET');
      pending.unshift(...segments);
    } else {
      ensure(stat.isFile() || stat.isDirectory(), 'BUILD_LINK_TYPE');
      ensure(!pending.length || stat.isDirectory(), 'BUILD_LINK_NON_DIRECTORY');
      resolved.push(part);
    }
  }
  const result = INSTALLED + '/' + resolved.join('/');
  ensure(inside(INSTALLED, result), 'BUILD_LINK_ESCAPE');
  return result;
}
function lockGraph(text) {
  ensure(!text.includes('\t') && !/<<:|[&*][A-Za-z_]|https?:\/\/|(?:^|[^A-Za-z0-9_])(?:file|git|link|workspace):/imu.test(text), 'BUILD_LOCK_SOURCE');
  ensure(/^lockfileVersion: '9\.0'\s*$/mu.test(text), 'BUILD_LOCK_VERSION');
  const section = /^packages:\r?\n([\s\S]*?)(?=^[A-Za-z][A-Za-z0-9]*:|(?![\s\S]))/mu.exec(text);
  ensure(section, 'BUILD_LOCK_PACKAGES');
  const graph = new Map();
  for (const block of section[1].split(/(?=^  \S)/mu).filter(value => value.trim())) {
    const lines = block.replaceAll('\r', '').split('\n');
    const key = /^  (?:'([^']+)'|([^ '][^:]*)):$/.exec(lines[0]);
    ensure(key, 'BUILD_LOCK_KEY');
    const identity = /^(@[a-z0-9._-]+\/[a-z0-9._-]+|[a-z0-9._-]+)@(\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?)$/.exec(key[1] || key[2]);
    ensure(identity && !graph.has(identity[1]), 'BUILD_LOCK_IDENTITY');
    const resolutions = lines.filter(line => /^    resolution:/u.test(line));
    const resolution = resolutions.length === 1 && /^    resolution: \{integrity: (sha512-[A-Za-z0-9+/]+={0,2})\}$/.exec(resolutions[0]);
    ensure(resolution, 'BUILD_LOCK_INTEGRITY');
    graph.set(identity[1], {name: identity[1], version: identity[2], integrity: resolution[1], skipped: identity[1].startsWith('@esbuild/') && identity[1] !== '@esbuild/linux-x64'});
  }
  ensure(graph.size > 0 && graph.size < 128, 'BUILD_GRAPH_SIZE');
  return graph;
}
function archiveFiles(archive, record) {
  const bytes = gunzipSync(archive, {maxOutputLength: MAX_TAR});
  const files = new Map(), seen = new Set();
  const field = buffer => buffer.toString('utf8').replace(/\0.*$/su, '');
  let cursor = 0, ended = false, total = 0;
  while (cursor + 512 <= bytes.length) {
    const header = bytes.subarray(cursor, cursor + 512); cursor += 512;
    if (header.every(value => value === 0)) {
      ensure(cursor + 512 <= bytes.length && bytes.subarray(cursor).every(value => value === 0), 'BUILD_TAR_END');
      ended = true; break;
    }
    const prefix = field(header.subarray(345, 500));
    const name = relative(((prefix ? prefix + '/' : '') + field(header.subarray(0, 100))).replace(/\/$/u, ''));
    ensure(name === 'package' || name.startsWith('package/'), 'BUILD_TAR_NAMESPACE');
    ensure(!seen.has(name), 'BUILD_TAR_DUPLICATE'); seen.add(name);
    const type = String.fromCharCode(header[156] || 48);
    ensure(type === '0' || type === '5', 'BUILD_TAR_TYPE');
    const sizeField = field(header.subarray(124, 136)).trim();
    const checksumField = field(header.subarray(148, 156)).trim();
    ensure(/^[0-7]+$/u.test(sizeField) && /^[0-7]+$/u.test(checksumField), 'BUILD_TAR_NUMBER');
    const size = parseInt(sizeField, 8);
    const checksum = header.reduce((sum, value, index) => sum + (index >= 148 && index < 156 ? 32 : value), 0);
    ensure(checksum === parseInt(checksumField, 8), 'BUILD_TAR_CHECKSUM');
    ensure(Number.isSafeInteger(size) && size <= MAX_FILE && cursor + size <= bytes.length && (type !== '5' || size === 0), 'BUILD_TAR_SIZE');
    if (type === '0') {
      ensure(name.startsWith('package/') && files.size < 10000, 'BUILD_TAR_FILE');
      files.set(name.slice(8), Buffer.from(bytes.subarray(cursor, cursor + size))); total += size;
    }
    cursor += Math.ceil(size / 512) * 512;
  }
  ensure(ended && files.size > 0 && files.size === record.files && total === record.unpackedBytes && bytes.length === record.decompressedTarBytes, 'BUILD_TAR_FOOTPRINT');
  return files;
}
async function installedFiles(root, expected) {
  const found = new Set();
  const visit = async (directory, prefix = '', depth = 0) => {
    ensure(depth <= 32, 'BUILD_INSTALLED_DEPTH');
    traceIO('readdir',INSTALLED,directory);
    for (const name of (await fs.readdir(directory)).sort()) {
      relative(name);
      const rel = prefix + name;
      const actual = await installedPath(directory + '/' + name);
      traceIO('lstat',INSTALLED,actual);
      const stat = await fs.lstat(actual);
      if (stat.isDirectory()) await visit(actual, rel + '/', depth + 1);
      else {
        ensure(stat.isFile() && expected.has(rel) && !found.has(rel), 'BUILD_INSTALLED_EXTRA');
        const bytes = await ordinary(INSTALLED, actual);
        ensure(bytes.equals(expected.get(rel)), 'BUILD_INSTALLED_BYTES'); found.add(rel);
      }
    }
  };
  await visit(root);
  ensure(found.size === expected.size, 'BUILD_INSTALLED_MISSING');
  return found.size;
}
async function writeNew(name, bytes) {
  relative(name);
  progress.operation = 'output-write'; progress.activeMember = safeMember('output/'+name);
  const handle = await fs.open(OUTPUT + '/' + name, 'wx', 0o600);
  try { await handle.writeFile(bytes); await handle.sync(); } finally { await handle.close(); }
}
async function run() {
  ensure(/^[a-f0-9]{32}$/u.test(token || '') && process.argv.length === 3, 'BUILD_RUN_TOKEN');
  ensure(process.platform === 'linux' && process.arch === 'x64', 'BUILD_PLATFORM');
  const recipe = {};
  setPhase('recipe-proof');
  for (const [name, digest] of Object.entries(RECIPE)) {
    const bytes = await ordinary('/recipe', '/recipe/' + name, 2 * 1024 * 1024);
    ensure(hash(bytes) === digest, 'BUILD_RECIPE_HASH'); recipe[name] = bytes;
  }
  const pins = JSON.parse(recipe['direct-pins.json']);
  const manifest = JSON.parse(recipe['package.json']);
  ensure(pins.approvedBy === 'D-330' && manifest.packageManager === 'pnpm@11.25.0' && !manifest.scripts, 'BUILD_PINS');
  ensure(JSON.stringify(manifest.dependencies) === JSON.stringify(pins.frontend), 'BUILD_DIRECT_PINS');
  const installedManifest = JSON.parse(await ordinary(CACHE, CACHE + '/js/project/package.json', 2 * 1024 * 1024));
  ensure(JSON.stringify(installedManifest) === JSON.stringify(manifest), 'BUILD_INSTALLED_MANIFEST');
  setPhase('lock-proof');
  const graph = lockGraph(recipe['pnpm-lock.yaml'].toString('utf8'));
  const evidenceBytes = await ordinary(CACHE, CACHE + '/npm-artifacts.json', 2 * 1024 * 1024);
  const evidence = JSON.parse(evidenceBytes);
  ensure(evidence.schemaVersion === 1 && evidence.lockSha256 === RECIPE['pnpm-lock.yaml'] && evidence.lifecycleScriptsExecuted === false
    && evidence.platform === 'linux/x64/glibc' && Array.isArray(evidence.artifacts) && evidence.artifacts.length === graph.size, 'BUILD_ARCHIVE_EVIDENCE');
  const archives = new Map(), source = new Map(), packages = new Map(), verified = new Map();
  let total = 0, fileCount = 0;
  for (const name of SOURCES) {
    setPhase('source-read');
    const bytes = await ordinary(SOURCE, SOURCE + '/' + name, MIB_SOURCE);
    ensure(bytes.length > 0, 'BUILD_EMPTY_SOURCE'); source.set(SOURCE + '/' + name, bytes);
  }
  for (const item of evidence.artifacts) {
    setPhase('archive-and-installed-proof');
    const record = graph.get(item.name);
    ensure(record && item.version === record.version && item.integrity === record.integrity && item.skipped === record.skipped && !archives.has(item.name), 'BUILD_GRAPH_ARTIFACT');
    admittedPackageNames.add(item.name); progress.activePackage = item.name;
    archives.set(item.name, item);
    if (item.skipped) continue;
    relative(item.path);
    ensure(/^npm-tarballs\/[a-f0-9]{64}\.tgz$/u.test(item.path), 'BUILD_ARCHIVE_PATH');
    const archive = await ordinary(CACHE, CACHE + '/' + item.path);
    ensure(archive.length === item.byteSize && hash(archive) === item.sha256, 'BUILD_ARCHIVE_SHA256');
    ensure('sha512-' + createHash('sha512').update(archive).digest('base64') === record.integrity, 'BUILD_ARCHIVE_SRI');
    const files = archiveFiles(archive, item);
    const info = JSON.parse(files.get('package.json')?.toString('utf8') || '{}');
    ensure(info.name === item.name && info.version === item.version && info.license === 'MIT', 'BUILD_PACKAGE_METADATA_LICENSE');
    const root = await installedPath(INSTALLED + '/' + item.name);
    fileCount += await installedFiles(root, files);
    total += item.unpackedBytes; ensure(total <= MAX_TOTAL && fileCount <= 30000, 'BUILD_CACHE_TOTAL');
    packages.set(item.name, {record: item, info, files});
    progress.verifiedPackages = packages.size; progress.verifiedInstalledFiles = fileCount;
  }
  ensure(archives.size === graph.size, 'BUILD_GRAPH_COMPLETE');
  for (const [name, version] of Object.entries(pins.frontend)) ensure(packages.get(name)?.info.version === version, 'BUILD_DIRECT_VERSION');
  await fs.mkdir(ROOT, {recursive: true, mode: 0o700});
  setPhase('immutable-snapshot');
  for (const [name, pkg] of packages) {
    progress.activePackage = name;
    for (const [rel, bytes] of pkg.files) {
      progress.activeMember = safeMember(rel);
      const target = ROOT + '/' + name + '/' + relative(rel);
      progress.operation = 'snapshot-write';
      await fs.mkdir(path.posix.dirname(target), {recursive: true, mode: 0o700});
      await fs.writeFile(target, bytes, {flag: 'wx', mode: name === '@esbuild/linux-x64' && rel === 'bin/esbuild' ? 0o700 : 0o600});
      verified.set(target, bytes);
    }
  }
  const licenses = [];
  setPhase('license-proof');
  for (const [name, pkg] of packages) {
    progress.activePackage = name;
    let entries = [...pkg.files].filter(([rel]) => !rel.includes('/') && /^licen[cs]e(?:\..*)?$/iu.test(rel));
    let provenance = name + '@' + pkg.info.version;
    if (!entries.length && name === '@esbuild/linux-x64') {
      entries = [...packages.get('esbuild').files].filter(([rel]) => !rel.includes('/') && /^licen[cs]e(?:\..*)?$/iu.test(rel));
      provenance = 'esbuild@0.28.2 (same-project MIT license for the native distribution)';
    }
    ensure(entries.length > 0 && entries.every(([, bytes]) => bytes.length > 100 && bytes.length < 65536), 'BUILD_LICENSE_TEXT');
    licenses.push({name, version: pkg.info.version, spdx: 'MIT', provenance, files: entries.map(([name, bytes]) => ({name, sha256: hash(bytes), text: bytes.toString('utf8')}))});
  }
  const require = createRequire(ROOT + '/esbuild/lib/main.js');
  setPhase('esbuild-load');
  process.env.ESBUILD_BINARY_PATH = ROOT + '/@esbuild/linux-x64/bin/esbuild';
  const esbuild = require(ROOT + '/esbuild/lib/main.js');
  builder = esbuild;
  ensure(esbuild.version === '0.28.2', 'BUILD_ESBUILD_VERSION');
  const plugin = {
    name: 'ap09-verified-inputs', setup(build) {
      build.onResolve({filter: /.*/}, async args => {
        if (args.pluginData?.verifiedResolve) return undefined;
        if (args.kind === 'entry-point') {
          ensure([SOURCE+'/full_editor_entry.mjs',SOURCE+'/full_editor_history.test.mjs'].includes(args.path), 'BUILD_ENTRY'); return {path: args.path};
        }
        if (args.path.startsWith('.')) {
          const resolved = path.posix.resolve(args.resolveDir, args.path);
          if (source.has(resolved) || verified.has(resolved)) return {path: resolved};
          ensure(inside(ROOT, args.resolveDir), 'BUILD_RELATIVE_IMPORT');
          const extensionResolved = await build.resolve(args.path, {resolveDir: args.resolveDir, kind: args.kind, pluginData: {verifiedResolve: true}});
          ensure(!extensionResolved.external && !extensionResolved.errors.length && verified.has(extensionResolved.path), 'BUILD_RELATIVE_IMPORT');
          return {path: extensionResolved.path};
        }
        ensure(!args.path.startsWith('/') && !args.path.includes('\\') && !args.path.includes(':'), 'BUILD_IMPORT_SOURCE');
        const parts = args.path.split('/'), name = args.path.startsWith('@') ? parts.slice(0, 2).join('/') : parts[0];
        ensure(packages.has(name) && !/^(?:react|react-dom|vue)$/u.test(name), 'BUILD_UNAPPROVED_IMPORT');
        const resolved = await build.resolve(args.path, {resolveDir: path.posix.dirname(ROOT), kind: args.kind, pluginData: {verifiedResolve: true}});
        ensure(!resolved.external && !resolved.errors.length && verified.has(resolved.path), 'BUILD_RESOLVED_IMPORT');
        return {path: resolved.path};
      });
      build.onLoad({filter: /.*/}, args => {
        const bytes = source.get(args.path) || verified.get(args.path);
        ensure(bytes && /\.(?:mjs|cjs|js)$/u.test(args.path), 'BUILD_INPUT_FILE');
        return {contents: bytes.toString('utf8'), loader: 'js', resolveDir: path.posix.dirname(args.path)};
      });
    },
  };
  const options = {entryPoints: [SOURCE + '/full_editor_entry.mjs'], absWorkingDir: '/', bundle: true, write: false,
    outfile: OUTPUT + '/full_editor.bundle.js', platform: 'browser', format: 'esm', target: 'es2020', charset: 'utf8',
    banner: {js: '/*! Third-party MIT notices: full_editor.licenses.json; distribute this notices file alongside the bundle. */'},
    sourcemap: false, minify: false, legalComments: 'none', metafile: true, logLevel: 'silent', plugins: [plugin]};
  setPhase('product-build-first');
  const first = await esbuild.build(options);
  setPhase('product-build-confirmation');
  const second = await esbuild.build(options);
  setPhase('product-output-proof');
  ensure(first.outputFiles.length === 1 && second.outputFiles.length === 1 && first.outputFiles[0].contents.length > 1000
    && first.outputFiles[0].contents.length <= MAX_BUNDLE, 'BUILD_OUTPUT_SIZE');
  const bundle = Buffer.from(first.outputFiles[0].contents);
  ensure(bundle.equals(Buffer.from(second.outputFiles[0].contents)) && JSON.stringify(first.metafile) === JSON.stringify(second.metafile), 'BUILD_REPRODUCIBILITY');
  for (const input of Object.keys(first.metafile.inputs)) {
    const target = path.posix.resolve('/', input);
    ensure(source.has(target) || verified.has(target), 'BUILD_METAFILE_INPUT');
    ensure(!/(?:^|\/)(?:react|react-dom|vue|app)(?:\/|$)/u.test(target), 'BUILD_METAFILE_LEGACY');
    ensure(!target.endsWith('.test.mjs'), 'BUILD_PRODUCT_TEST_IMPORT');
  }
  ensure(Object.values(first.metafile.outputs).every(item => item.imports.length === 0), 'BUILD_EXTERNAL_IMPORT');
  ensure(Object.values(first.metafile.outputs).length === 1
    && Object.values(first.metafile.outputs)[0].exports.includes('mountFullEditors'), 'BUILD_EDITOR_EXPORT');
  const testOptions = {...options,entryPoints:[SOURCE+'/full_editor_history.test.mjs'],outfile:OUTPUT+'/full_editor.tests.bundle.js'};
  setPhase('test-build-first');
  const testFirst = await esbuild.build(testOptions);
  setPhase('test-build-confirmation');
  const testSecond = await esbuild.build(testOptions);
  setPhase('test-output-proof');
  ensure(testFirst.outputFiles.length === 1 && testSecond.outputFiles.length === 1,'BUILD_TEST_OUTPUT');
  const testBundle = Buffer.from(testFirst.outputFiles[0].contents);
  ensure(testBundle.length > 1000 && testBundle.length <= MAX_BUNDLE
    && testBundle.equals(Buffer.from(testSecond.outputFiles[0].contents))
    && JSON.stringify(testFirst.metafile) === JSON.stringify(testSecond.metafile),'BUILD_TEST_REPRODUCIBILITY');
  for (const input of Object.keys(testFirst.metafile.inputs)) {
    const target = path.posix.resolve('/',input);
    ensure(source.has(target) || verified.has(target),'BUILD_TEST_INPUT');
    ensure(!/(?:^|\/)(?:react|react-dom|vue|app)(?:\/|$)/u.test(target),'BUILD_TEST_LEGACY');
  }
  const testOutputs = Object.values(testFirst.metafile.outputs);
  ensure(testOutputs.length === 1 && testOutputs[0].imports.length === 0
    && ['runRichHistoryChecks','runRichProfileChecks','runRichMetadataChecks'].every(name => testOutputs[0].exports.includes(name)),'BUILD_TEST_EXPORTS');
  for (const [target, bytes] of source) ensure((await ordinary(SOURCE, target, MIB_SOURCE)).equals(bytes), 'BUILD_SOURCE_POST_AUDIT');
  const outputs = new Map([
    ['full_editor.bundle.js', bundle],
    ['full_editor.metafile.json', Buffer.from(JSON.stringify(first.metafile, null, 2) + '\n')],
    ['full_editor.licenses.json', Buffer.from(JSON.stringify(licenses, null, 2) + '\n')],
    ['full_editor.tests.bundle.js', testBundle],
    ['full_editor.tests.metafile.json', Buffer.from(JSON.stringify(testFirst.metafile,null,2)+'\n')],
  ]);
  for (const [name, bytes] of outputs) {
    setPhase('artifact-write');
    ensure(bytes.length <= 8 * 1024 * 1024, 'BUILD_EVIDENCE_SIZE');
    await writeNew(name, bytes);
  }
  const result = {schema: 'estakada.full-editor-build-v1', runToken: token, status: 'PASS',
    lockSha256: RECIPE['pnpm-lock.yaml'], archiveManifestSha256: hash(evidenceBytes),
    packages: packages.size, installedFiles: fileCount, installedBytes: total, archiveAndInstalledBytes: 'EXACT',
    esbuild: esbuild.version, moduleFormat: 'esm', requiredExport: 'mountFullEditors',
    reproducibleBuilds: 2, noExternalImports: true, licenses: licenses.length,
    bundle: {path: 'full_editor.bundle.js', bytes: bundle.length, sha256: hash(bundle)},
    testBundle: {path:'full_editor.tests.bundle.js',bytes:testBundle.length,sha256:hash(testBundle),reproducibleBuilds:2},
    source: [...source].map(([target, bytes]) => ({path: path.posix.basename(target), bytes: bytes.length, sha256: hash(bytes)})),
    sourcePostAudit: 'PASS', stagedOnly: true};
  result.outputs = [...outputs].map(([name, bytes]) => ({path: name, bytes: bytes.length, sha256: hash(bytes)}));
  await writeNew('result.json', JSON.stringify(result, null, 2) + '\n');
  process.stdout.write(JSON.stringify({status: result.status, runToken: token, bundleSha256: result.bundle.sha256, packages: packages.size}) + '\n');
}
const MIB_SOURCE = 1024 * 1024;
try { await run(); }
catch (error) {
  const code = typeof error.code === 'string' && /^BUILD_[A-Z0-9_]+$/u.test(error.code) ? error.code : 'BUILD_FAILED';
  const systemCodes = new Set(['ENOENT','EACCES','EPERM','EINVAL','EISDIR','ENOTDIR','ELOOP','ENOSPC','EMFILE','ENOMEM','EPIPE']);
  const safeName = name => ['Error','TypeError','RangeError','SyntaxError','AggregateError'].includes(name) ? name : 'Error';
  const guardCode = item => typeof item === 'string' && /^BUILD_[A-Z0-9_]{1,80}$/u.test(item) ? item : null;
  const location = value => {
    if (!value) return null;
    const target = path.posix.resolve('/',String(value.file));
    const file = sourceLocation(target);
    return {file,line:Number.isSafeInteger(value.line) ? value.line : null,column:Number.isSafeInteger(value.column) ? value.column : null};
  };
  function sourceLocation(target) {
    if (inside(SOURCE,target) && SOURCES.includes(path.posix.basename(target))) return 'source/'+path.posix.basename(target);
    if (inside(ROOT,target)) return safeMember('verified/'+path.posix.relative(ROOT,target));
    return 'unmapped';
  }
  const diagnostic = {
    phase:progress.phase,
    operation:['lstat','read','readlink','readdir','snapshot-write','output-write'].includes(progress.operation) ? progress.operation : null,
    activePackage:typeof progress.activePackage === 'string' && admittedPackageNames.has(progress.activePackage) && progress.activePackage.length <= 128 ? progress.activePackage : null,
    activeMember:progress.activeMember === null ? null : safeMember(progress.activeMember),
    verifiedPackages:Number.isSafeInteger(progress.verifiedPackages) && progress.verifiedPackages >= 0 && progress.verifiedPackages <= 512 ? progress.verifiedPackages : null,
    verifiedInstalledFiles:Number.isSafeInteger(progress.verifiedInstalledFiles) && progress.verifiedInstalledFiles >= 0 && progress.verifiedInstalledFiles <= 30000 ? progress.verifiedInstalledFiles : null,
    errorName:safeName(error.name),
    errorCode:systemCodes.has(error.code) ? error.code : guardCode(error.code),
    messageSha256:hash(typeof error.message === 'string' ? error.message : ''),
    buildErrors: Array.isArray(error.errors) ? error.errors.slice(0,8).map(item => ({
      category:/No matching export/u.test(item.text || '') ? 'missing-export' : /Could not resolve/u.test(item.text || '') ? 'unresolved-import' : /Expected|Unexpected/u.test(item.text || '') ? 'syntax' : 'build-error',
      detailCode:guardCode(item.detail?.code) || guardCode((item.text || '').match(/\bBUILD_[A-Z0-9_]+\b/u)?.[0]),
      location:location(item.location),
    })) : [],
  };
  try { await writeNew('result.json', JSON.stringify({schema: 'estakada.full-editor-build-v1', runToken: token, status: 'FAILED', code, diagnostic, stagedOnly: true}, null, 2) + '\n'); } catch { /* No overwrite of an existing receipt. */ }
  process.stderr.write(JSON.stringify({code,phase:progress.phase,errorName:diagnostic.errorName,errorCode:diagnostic.errorCode}) + '\n'); process.exitCode = 1;
}
finally { builder?.stop(); }
