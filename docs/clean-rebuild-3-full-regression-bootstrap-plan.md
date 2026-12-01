# RB3 full synthetic regression bootstrap plan

Status: completed by D-1498; run6 PASS168/168 and independently ACCEPTED. The bootstrap remains a synthetic-test boundary, not authorization for DB/capture/import/rebuild runtime.

## Purpose and boundary

This plan fixes only the synthetic regression harness proven incomplete by run2/run3. It does not change production importer code, package readers, Django settings, images, dependencies, databases, media, zero-ledger instances or rebuild state.

The existing `app-editor:candidate-d330` image supplies pinned Python dependencies, not application source. The current host `app` is therefore mounted read-only at its normal `/app` path. Current importer code, zero-ledger module and evidence docs remain narrow read-only mounts under `/review`. Import precedence is exactly `/review/src:/app`.

No persistent bootstrap script is added. One inline Python preamble runs in the same process as `unittest` and exists only for that invocation.

## Synthetic Django bootstrap

The container receives a second tmpfs at `/run/secrets`, owned by UID/GID 10001 and mode0700. The inline preamble:

1. creates exactly `/run/secrets/database-password` and `/run/secrets/django-secret` with `O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC`, mode0600 and fixed ASCII synthetic values of at least 32 bytes; each value is written exactly and closed once, then the named entry is reopened no-follow and `fstat` must prove regular file, UID/GID10001, mode0600 and exact byte size before settings import; any existing entry or mismatch fails closed;
2. sets only the isolated test environment: `DJANGO_SETTINGS_MODULE=estakada.settings.local_http`, `ESTAKADA_LOCAL_ENV=test`, `ESTAKADA_DB_NAME=estakada_foundation_unit`, `ESTAKADA_DB_USER=app_migrator`, and the two exact credential-file variables;
3. calls `django.setup()` before importing the regression modules;
4. loads exactly these 12 test modules with `unittest.defaultTestLoader`: `rebuild3_importer.tests.test_content`, `test_coordinator`, `test_freeze_authority`, `test_freeze`, `test_manifest`, `test_media_authority`, `test_payload_transform`, `test_run`, `test_runtime_source`, `test_runtime_target`, `test_source`, `test_zero_ledger_authority`; the fully qualified `rebuild3_importer.tests.` prefix applies to every abbreviated name; `suite.countTestCases()` must equal166 before execution, and process exit is nonzero unless the complete suite succeeds.

The database endpoint remains the settings default `db:5432`, but `--network none` makes it unreachable. The tested literal package readers only read SHA-pinned files beside their modules; no writer/apply function is invoked. A missing bootstrap prerequisite must fail before the suite, not weaken settings.

## Container boundary

- existing image only; pull/build/install forbidden;
- `--network none`, root filesystem read-only, UID/GID10001, all capabilities dropped and `no-new-privileges`;
- `/tmp` and `/run/secrets` are the only writable tmpfs mounts;
- interpreter is invoked as `python3 -B`; `PYTHONDONTWRITEBYTECODE=1` is also explicit in the container environment;
- host `app` read-only to `/app`;
- host `src/rebuild3_importer` read-only to `/review/src/rebuild3_importer`;
- host `src/rebuild3_zero_ledger.py` read-only to `/review/src/rebuild3_zero_ledger.py`;
- host `docs` read-only to `/review/docs`;
- no project, database, Docker volume or host-secret writes;
- no retry or second run under the same permission.

## Acceptance scenarios

- `RB3-RUN4-BOOT-001`: import resolution selects current `/review/src/rebuild3_importer`, current zero-ledger module and host `/app/content`; no module is loaded from an unintended image copy.
- `RB3-RUN4-BOOT-002`: media authority resolves exactly `/review/docs/analytics-media-evidence.csv` and keeps its pinned digest/count checks.
- `RB3-RUN4-BOOT-003`: both synthetic credential files are created only in `/run/secrets` tmpfs with writable exclusive no-follow/close-on-exec creation and mode0600; exact write+single close is followed by no-follow reopen and regular/UID/GID/mode/size proof before settings import; existing entries or mismatch cause fail-closed startup.
- `RB3-RUN4-BOOT-004`: Django uses only the isolated `test` profile and completes `django.setup()` without a database connection.
- `RB3-RUN4-BOOT-005`: network is none and no tested path invokes a real database, subprocess, package install, image build or persistent write.
- `RB3-RUN4-BOOT-006`: the exact 12 named modules are loaded once; execution is refused unless the suite contains exactly166 cases, and success requires every case to pass with any load error producing nonzero exit.
- `RB3-RUN4-BOOT-007`: production importer, package readers, Django settings and dependencies remain byte-for-byte unchanged by the bootstrap stage.
- `RB3-RUN4-BOOT-008`: run4 remains separately owner-authorized after independent plan review; this plan and review do not authorize execution.

## Bloat control

The light option is one reviewed inline preamble and existing mounts. A new settings module, launcher file, image, dependency, pure-reader subsystem, database service or test framework is explicitly out of scope. If inline bootstrap cannot satisfy the acceptance scenarios, stop and return to the owner rather than adding infrastructure.

## D-1493 successor-count amendment

The authorized run4 correctly used the reviewed exact166 guard. D-1491 then added exactly one new test method, `test_empty_legacy_main_uses_only_exact_page_name_for_target_h1`, inside the same approved 12-module set. A future run5 must therefore keep the same module list and bootstrap boundary but require `suite.countTestCases() == 167` before execution. No other discovery or scope change is permitted.

## D-1496 second successor-count amendment

The authorized run5 correctly used the reviewed exact167 guard. D-1495 adds exactly one further discoverable focused method for home media coverage. The same 12-module future run6 suite must therefore refuse execution unless `suite.countTestCases() == 168`. Historical run4 exact166 and run5 exact167 remain correct; no module or bootstrap boundary changes.

## D-1866 / HLOG successor package (source-ready; runtime not yet authorized)

The owner approved final-logo architecture and source/tests, not execution. Seven meaningful methods added to test_media_authority make the same12-module synthetic suite exactly175 methods (media_authority10, prior3). Keep the original inline bootstrap and no-persistent-launcher boundary above; current app/src/docs are readonly, network none, no DB/service/volume/port/media-original mounts, synthetic credentials exist only in /run/secrets tmpfs. Reuse the existing pinned editor image sha256:782f53c4a5e9473c5b93441adaac8da1ccbdcb93bc961a8d958c3b55c6e39986; inspect exact identity before execution, no pull/build/install. Python -B/PYTHONDONTWRITEBYTECODE, UID/GID10001, read-only root, cap-dropALL/no-new-privileges and existing /tmp+secret tmpfs limits remain. Import precedence and resolved module file paths must prove current /review/src importer and /app package readers before tests; exact loader175 guard precedes execution. One process/one test run, bounded300seconds; final ownership-checked cleanup and exact pre/post container bitmap plus source hash equality are required. Only safe test output/counts/hashes go to ignored evidence. No persistent settings/secret/DB/media copy or post-import operation.

Independent source review and a fresh explicit owner decision for this concrete175-test package precede any Docker command. The previous168PASS remains historical; a new175PASS would prove synthetic HLOG composition only, not actual media staging, final DB import/readback or CORE20 release completion. Any product fix/failure/retry follows current AGENTS gates.

### Exact HLOG inline invocation (initial attempt failed; revised mounts below)

One `docker create` uses a fresh `nestakada-hlog-<uuidN>` name, labels `nestakada.scope=core20-hlog-synthetic` and `nestakada.run=<same uuidN>`, `--network none --read-only --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true`, no published ports/volumes/restart. Tmpfs: `/tmp:rw,nosuid,nodev,noexec,size=256m,uid=10001,gid=10001,mode=1777` and `/run/secrets:rw,nosuid,nodev,noexec,size=1m,uid=10001,gid=10001,mode=0700`. Five readonly bind mounts from the verified checkout: `app`→`/app`, `src/rebuild3_importer`→`/review/src/rebuild3_importer`, `src/rebuild3_zero_ledger.py`→`/review/src/rebuild3_zero_ledger.py`, `docs`→`/review/docs`, and the canonical source SVG only→`/review/src/modules/pages/static/pages/estakada-logo-clean.svg`. The last source-code asset mount permits exact SHA verification; it is not an original-media root or a preparation copy. Environment only adds `PYTHONPATH=/review/src:/app` and `PYTHONDONTWRITEBYTECODE=1`. Workdir `/review/src`, entrypoint `python3`, immutable image above; command `-B -c <the exact inline Python below>`. No script file is mounted or written.

Before start: inspect immutable image ID, exact created container ID/name/labels/image, networknone/RO/user/caps/security/mounts/tmpfs/no ports/no extra volumes. Capture preexisting container ID/status bitmap and hashes of current importer Python files/zero-ledger and the five reviewed source files. Start that exact owned ID once, enforce300s at available tool boundaries, then ownership-check before removing exactly that container in finally. Post-audit requires owned resources0, unchanged preexisting container bitmap and source hashes; no automatic retry. Image/create/inspect/client stages each have30s bounds. The created-ID receipt and safe test output may be retained only as ignored evidence. Review of this command is not execution permission.

```python
import hashlib
import importlib
import os
from pathlib import Path
import stat
import unittest

for name, value in (
    ("database-password", b"hlog-synthetic-password-0000000000000000"),
    ("django-secret", b"hlog-synthetic-django-key-0000000000000000"),
):
    path = "/run/secrets/" + name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        if os.write(fd, value) != len(value):
            raise RuntimeError("HLOG_SECRET_SHORT_WRITE")
    finally:
        os.close(fd)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not (stat.S_ISREG(info.st_mode) and info.st_uid == 10001 and info.st_gid == 10001
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size == len(value)):
            raise RuntimeError("HLOG_SECRET_SHAPE")
    finally:
        os.close(fd)
os.environ.update({
    "DJANGO_SETTINGS_MODULE": "estakada.settings.local_http",
    "ESTAKADA_LOCAL_ENV": "test",
    "ESTAKADA_DB_NAME": "estakada_foundation_unit",
    "ESTAKADA_DB_USER": "app_migrator",
    "ESTAKADA_DB_PASSWORD_FILE": "/run/secrets/database-password",
    "ESTAKADA_DJANGO_SECRET_FILE": "/run/secrets/django-secret",
})
import django
django.setup()
for name, root in (("rebuild3_importer.media_authority", "/review/src/rebuild3_importer/"),
                   ("rebuild3_zero_ledger", "/review/src/"),
                   ("modules.pages.api", "/review/src/modules/pages/"),
                   ("modules.pages.content", "/review/src/modules/pages/"),
                   ("content.dev09_migration_apply", "/app/content/")):
    if not str(Path(importlib.import_module(name).__file__).resolve()).startswith(root):
        raise RuntimeError("HLOG_IMPORT_ORIGIN")
logo = Path("/review/src/modules/pages/static/pages/estakada-logo-clean.svg").read_bytes()
if len(logo) != 12313 or hashlib.sha256(logo).hexdigest() != "c486d09a70cb484dd42aabf9675c3d3bd160a57cd5ac41766c9e04aec580a153":
    raise RuntimeError("HLOG_CANONICAL_SOURCE_DRIFT")
modules = ["test_content", "test_coordinator", "test_freeze_authority", "test_freeze",
           "test_manifest", "test_media_authority", "test_payload_transform", "test_run",
           "test_runtime_source", "test_runtime_target", "test_source", "test_zero_ledger_authority"]
suite = unittest.defaultTestLoader.loadTestsFromNames(["rebuild3_importer.tests." + name for name in modules])
if suite.countTestCases() != 179:
    raise RuntimeError("HLOG_TEST_CENSUS")
print("HLOG_BOOTSTRAP_OK modules=12 tests=179 network=none database=none", flush=True)
raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
```

### HLOG bounded harness correction after initial failure

Initial run b11f7f3b05e64500a30411894ec78b1f used the original reviewed5 mounts/preamble and ended FAILED at bootstrap import: current importer.content reuses modules.pages.api, which was not mounted. Unittest did not begin (testsRan0); this is not175PASS. Owned container cleanup0, unchanged bitmap/source35 proved; no product source or tests changed.

The one proposed materially changed confirmation adds exactly4 readonly code-file binds: src/modules/__init__.py→/review/src/modules/__init__.py, src/modules/pages/__init__.py→/review/src/modules/pages/__init__.py, src/modules/pages/api.py→/review/src/modules/pages/api.py, src/modules/pages/content.py→/review/src/modules/pages/content.py. These current plain validators require only their reviewed pure-code dependencies and existing nh3; no models/DB/settings module/installation is added. This gives9 binds total, preserving the original5. The inline block above adds two exact current-origin checks for api/content and remains the same175-test bootstrap. Add these4 paths to before/after source hashes; retain every other isolation/identity/deadline/cleanup guard. Do not broaden to all src or another media root.

Because the source mount set changes, obtain fresh explicit owner permission after independent review before repeating. No automatic run or product fix; earlier failure remains FAILED. Source and plans were changed only after complete initial cleanup/post-audit.

Independent failed-run evidence and changed-command/code-mount review APPROVED0/0/0. Exact successor Python argument is2718 UTF-8 bytes, SHA305d941a75a60381ad6a8af12409934610491cde9f24e12962fdc05e8807ab62: extract the single Python fenced block with `(?s)```python\r?\n(.*?)\r?\n````, take group1 and normalize CRLF to LF. Exclude the newline immediately before the closing fence; no other trimming. This matches the already used extraction algorithm and changes no Python source. No second runtime is authorized yet.

The later explicitly owner-authorized9-bind run65f8b061100b4ccb8fa465e5752c4379 executed175 tests with165PASS/10FAIL/errors0; cleanup/source39/bitmap22 exact. Nine failures shared a stale source-fixture generator, one had a stale wash assertion. Reviewed test-only corrections preserve175 count,736 source usages/29 source refs/60 exact package-only refs, and every guarded product hash. Before any further run replace the reviewed pin for test_media_authority.py with fe57724788f68713e29d8e92ad43f44c1b932a460480847de854db10d67e0cd5 and additionally pin test_freeze_authority.py to c12e5adcc3c475419a2602db1d75b5cbdfc90eae1e5dd0964c982f645b42e829. No command, dependency, settings, mount, network or Python-preamble change. Fresh explicit owner authorization is required; both prior failures remain FAILED.

## D-1866 / HLOG approved306 source correction — proposed177-test confirmation

Run38e6548911414b4aa9fd1842ffd43b2a executed the corrected175 tests,166PASS/errors9, and independently confirmed a real composer overlap defect; it remains FAILED. Owner then approved exactly2 additional existing-byte service copies, preserving HOME/source identities, amending the final package to306/68/238/56868126. Coordinator implemented the source correction; the stopped executor was not resumed. Two meaningful test methods were added to the same test_media_authority module, making the same12-module suite177 (media_authority12). All prior negative cases and source736/29/service60 guards remain.

For the proposed new confirmation, the single Python block above now requires177 and prints177; all other bootstrap code,9 readonly binds, import origin guards, single canonical source SVG pin, networknone/noDB/nooriginal-media/tmpfs-only secrets/pinned image/300s+30s limits/owned cleanup/source39+bitmap audit are unchanged. Current product/test hashes must match the finished reviewed306 correction before start; do not use the historical175 source pins. No actual copy/import/root expansion or physical media test is implied. Independent review of source and this changed count/command precedes a fresh explicit owner runtime decision; no fourth run is authorized yet. Previous175 receipts retain their literal counts/results.

## HLOG existing HOME/gallery binding alignment — proposed179-test confirmation

Run17be94e7eba544b9b9ab129791c0d171 ran177/30.311s,176PASS/errors1; final manifest parse rejected6 already approved HOME.works gallery originals. Cleanup/source39/bitmap22 exact, independent evidence review0/0/0. Narrow source alignment under existing file/binding preservation authority permits only home/works/current-or-previous with READY original, explicit LEGACY_PUBLIC file and membership in the fully validated GalleryPhoto collection; every other purpose/slot/kind boundary and complete validation remains. No change to306/68/238/56868126/90/SVG4/gallery17-214, UI/editor permissions, files or source identities.

Two meaningful methods added to test_manifest (now12) make the same12-module suite179; current test_media_authority remains12 and asserts actual6 HOME gallery refs. The single inline block above now has179 in loader/print only. All9-bind/source39/networknone/noDB/nooriginal-media/pinned-image/tmpfs/deadline/cleanup guards remain. Source and changed count/command reviews plus fresh owner runtime permission are required; this plan does not authorize a fifth attempt. Previous177 result remains FAILED.

Owner-authorized final run b5690bc3d34748e18f3ba27f52b19eec/session11303 completed179/179 PASS in29.135s, exit0, no skips/failures/errors; independent final technical/result/log/hash review0/0/0. Source39 raw before/after exact, preexisting bitmap22 rawexact, owned resources0 and isolation9 readonly/networknone/tmpfs-only/pinnedimage/preamble77478… confirmed by runner evidence; no independent Docker reinspection was performed. Final review found one P3 documentation count (media_authority14 versus actual12), corrected above and independently counted from source/log; total179 was always correct. Synthetic composition/manifest validation passed, including306 files, exact two service copies, approved logo and6 HOME gallery refs. Physical306-file staging, DB import/readback, live and full CORE20 release remain outside this proof. All prior FAILED attempts retain their literal results. This result authorizes no new run.
