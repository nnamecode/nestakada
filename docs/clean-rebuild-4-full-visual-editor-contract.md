# ADMIN-PREVIEW-001 / AP09-FULL — полный визуальный редактор

Полный визуальный scope подтверждён владельцем;1 декабря явно возвращены HTML-режим и H1, требуется сохранение оформления без JavaScript. Контракт и подготовленные исходники прошли независимые review с исправлением замечаний. Это source evidence, не функциональная приёмка. Выполнение и результаты запусков фиксируются только в docs/currentprocent.html и receipts соответствующего пакета.

## 0. Уточнение владельца1 декабря: нормативное дополнение

Основание: «Возвращай HTML-режим и H1, и пусть оформление сохраняется и без JavaScript. Делай как в утверждённом макете». Это закрывает FULL-HTML-Q001 и отклоняет предложенный NoJS fallback. Прежние упоминания ожидаемого ответа, отсутствия HTML/H1 и потери типографики безJS ниже являются историей предложения; при противоречии действует этот раздел. Полный визуальный набор и локальный ограниченный Tiptap adapter сохраняются; это не разрешение build/install/Docker/media/live/push.

### 0.1. Серверное оформление без JavaScript

- Один pages-owned compiler строит CSS из validated canonical carrier9.1. Добавляется h1 в те же block align/margin sets, что h2/h3. Literal maps/числовые caps/изоляция rich roots остаются обязательны. CSS не содержит произвольных пользовательских selectors, property names, URLs или свободного текста.
- Private GET и public GET компилируют все отображаемые rich contexts до render и отдают готовый stylesheet внутри `<style nonce="…">`. Значение nonce берётся только из request.csp_nonce установленного django-csp4.0; style-src содержит self и csp.constants.NONCE. script-src не расширяется, unsafe-inline/unsafe-eval не добавляются. В payload нет nonce/style/class.
- Response с nonce и rich stylesheet имеет Cache-Control:no-store; shared cache/304/ETag для него не используются. Каждый response получает собственный nonce; HTML и CSP header создаются в одном request. Ошибка compiler закрывает response безопасной ошибкой, а не молча теряет оформление.
- При отключённомJS private/public показывают сохранённые font/size/fg/bg/align/margins/cellpad с локальными fonts и обычными fallback families. Редактирование безJS не обещается: editor остаётся read-only, Save изменений rich недоступен. Структура и выбранное оформление доступны без выполнения scripts.
- Для ещё не сохранённых visual изменений клиент перестраивает только собственный stylesheet по тому же closed profile; серверный stylesheet остаётся достаточен для первого отображения. Общий cap2048 atoms/payload и4096 rules/display contexts действует на обе стороны. Проверить service-layout transformations: форматирующие attrs/inline content заголовков и таблиц не теряются при оборачивании в approved cards.
- Основание API: официальная документация https://django-csp.readthedocs.io/en/latest/nonce.html . Новая зависимость не требуется.

### 0.2. H1 и роли

- В rich profile возвращается h1; это содержимое rich field, отдельно от typed heading.h1 страницы. Owner может создавать/менять/удалять rich H1. Визуальный selector содержит H1/H2/H3.
- Сотрудник с text grant может менять обычный текст, но существующие rich H1 защищены: ordered canonical h1 subtrees каждого поля должны совпадать exact с current этого же поля. Добавление/удаление/перенос между полями/изменение текста, attrs или descendants H1 отклоняет whole Save. Изменение расположения относительно обычных соседних абзацев допустимо при неизменном ordered H1 list; это явно ограниченная защита содержимого, не абсолютных offsets.
- H1 staff node read-only в UI; сервер независимо проверяет protection во всех обходных путях Save/source-check. Field/action matrix и действующие grant/CAS/current+previous semantics не меняются.

### 0.3. HTML-режим

- Отдельные кнопки «Визуально»/«HTML» в собственном rich field. Непроверенный исходник существует только как value обычной textarea, никогда не попадает в innerHTML/preview/PM document. Переключение обратно требует проверки; Save с непроверенными изменениями исходника блокируется с понятным сообщением, исходник сохраняется в textarea до исправления/явной отмены.
- Новый read-only POST `/manage/pages/<uuid:page_id>/rich-check/`: штатные login/session/CSRF/owner-or-grant проверки, no-store, без DB mutations/audit/media/network. Request содержит exact field key, source, base_generation/base_current_hash; stale basis отказ. Сервер принимает только реально редактируемое rich поле этой страницы/доступной action, не arbitrary paths.
- Source cap1MiB UTF-8; transport body cap4MiB с отдельным reject до разбора. Response: canonical fragment либо безопасные диагностические коды/позиции без echo активного HTML. Check не выдаёт Save-authority/token: Save повторяет validation/protection/CAS атомарно.
- Каждый check захватывает per-field монотонный request id/source epoch, exact source string, mounted view и EditorState/doc identity, field identity и session/form basis. Изменение source/visual document, переключение поля/сессии/unmount или новый check инвалидируют pending response и confirmation. Ответ и Apply повторно требуют exact captured identity/source/epoch; поздний/out-of-order candidate не заменяет новый ввод, не меняет dirty/history и не включает Save. Diff/confirmation относится только к захваченному source; editing while diff open закрывает confirmation, сохраняя актуальную textarea.
- Source normalizer использует уже имеющиеся html5lib/tinycss2, без новых Python packages. Разрешены rich tags/attrs и benign b→strong/i→em. style принимается только на разрешённых элементах и только для closed font-family/font-size/color/background-color/text-align/margin-top/right/bottom/left и table cell padding; каждый declaration должен однозначно соответствовать9.1 canonical atom. Семейства — exact enum maps, px decimal/integer по caps; цвет — six-digit hex, background также transparent. Не принимаются shorthand, CSS functions, escapes, !important, comments, URL, at-rules, duplicate declarations/attrs и неизвестные attrs/tags; весь input отвергается, а не очищается молча. class/id/events/scripts/iframes/template execution запрещены.
- Source parsing bounded до нормализации:1MiB/nodes20000/depth32, никаких allocations grid по colspan/rowspan. Невалидная/исправляемая HTML nesting structure не превращается молча в другую таблицу: parser errors и неканоническая структура дают отказ. Каждый исходный элемент/attr/declaration учитывается до serialization; неизвестные данные не теряются скрыто.
- Единственное исключение запрету CSS shorthand: `padding: Npx` с ровно одним integer0..32 только на table, преобразуется в data-es-cellpad. Multi-value padding/другие shorthand запрещены. Source newline/tab в текстовых токенах нормализуются в пробелы только с явным подтверждением candidate; другие управляющие символы отвергаются, canonical input не переписывается.
- При изменении source normalizer возвращает canonical candidate и явное подтверждение «Применить проверенный HTML» с текстовым diff/summary; до принятия visual document/dirty/history exact. Уже canonical input применяется одной собственной undo transaction. После принятия выполняются client profile/caps/selection checks; ошибки сохраняют текущий doc и textarea. Новый HTML не исполняется даже после проверки.
- Complex table text bridge остаётся удобным text-only путём; owner HTML-режим может менять разрешённую структуру, сохраняя server caps. Staff H1 exact protection проверяется до применения candidate и повторно при Save.

### 0.4. Дополнительная приёмка до кода

- FULL-09: H1 owner insert/edit/remove→Save→admin/public; staff H1 forged add/remove/change/cross-field refusal и ordinary text Save при прежних H1; stale/revoked access не обходит защиту.
- FULL-10: valid canonical/source styles→check→явное принятие normalization→visual→Save→reload; invalid/active/duplicate/oversized/deep/malformed HTML никогда не отображается и не сохраняется. CSRF/no-store/stale/field-scope/source caps, отсутствие writes на rich-check; local Undo возврата после принятия.
- FULL-10 race cases: delayed response+type, edit while diff open, two checks arriving out of order, visual document mutation/field switch/unmount/session basis change — stale candidate нельзя применить/сохранить, текущий ввод exact и доступен повторной проверке.
- FULL-06 теперь требует отключённыйJS и фактические computed styles для всех carrier groups на private/public; сохранённое оформление совпадает с JS-on. CSP header/nonce style exact, nonce двух responses различны, no unsafe-inline/eval, no caching/304 mismatch. NoJS baseline со сбросом оформления больше не допустим.
- FULL-07 исключает legacy mount/backend/draft/media workflows, но включает новый ограниченный HTML-режим. Source-only review этого раздела обязательно до product реализации; последующий reviewed build/test/browser пакет требует отдельного runtime решения владельца.

### 0.5. Exact HTML intent и бюджет истории

Чтобы принятие семантически эквивалентного source не теряло выбранные HTML bytes, transient PM document содержит esExactHTML и esContentStamp (точный JSON content). Оба attrs rendered:false и не являются server/API storage. Source Apply изменяет content и эти attrs одной history transaction; exact HTML экспортируется только при совпадении content stamp, иначе действует typed serializer. Undo/redo восстанавливают оба attrs вместе с content. Startup stamping не добавляет undo event; при отказе mount сохраняется исходный SSR DOM.

Эта metadata учитывается в32MiB history estimate: `(maximumCanonicalBytes + maximumSourceMetadataBytes) × (undoDepth+redoDepth)`, maximum с последнего reset, metadata — сумма UTF-8 bytes обоих attrs. До принятия initial/source/обычной candidate transaction exactHTML≤1MiB и contentStamp≤16MiB; cap+1 отказывает без изменения current doc/ввода. Reset сохраняет current doc/selection/storedMarks/pluginstates/metadata и начинает maximum от фактических current размеров. IME reset по-прежнему отложен; временный accounting overshoot одной active history ограничен20×(1MiB canonical+17MiB metadata)=360MiB, это НЕ hard heap limit/разрешение дополнительного потребления. Normal target32MiB и политика ранней очистки прежние. Formula/caps прошли focused architecture review0/0/0; source/runtime проверки отдельно. Acceptance: cap/cap+1, source Apply→ввод→Undo/redo, reset/IME и exact semantic-equal HTML intent.

### 0.6. Подготовленный локальный runtime package с отдельным owner gate

- `scripts/build-full-editor.ps1`: максимум5 минут, существующий pinned Playwright/Linux image, network:none/pull:none/nonroot/read-only/dropALL. До исполнения packages сверяются approved archives/lock/integrity/установленные bytes, затем создаётся immutable tmpfs snapshot. Product ESM и отдельный synthetic history/profile/metadata ESM собираются каждый дважды с exact byte/metafile proof. Product не импортирует test entry. Результаты/лицензии/receipts остаются в собственном work/full-editor-build/<token>; новых установок/скачиваний нет.
- Для предусмотренного исполнения verified native esbuild в том же `/tmp` tmpfs явно требуется exec; сохранены nosuid/nodev/size256MiB/mode1777. Это не новый mount/host path/network и не установка на хост. Moby добавляет noexec по умолчанию даже при пользовательском списке без этого слова; primary authority https://raw.githubusercontent.com/moby/moby/master/daemon/oci_linux.go (withMounts). Wrapper перед start проверяет exact HostConfig.Tmpfs. Прочие runtime tmpfs-политики этим не меняются.
- Только после PASS, exact cleanup и source post-audit два проверенных product артефакта (full_editor.bundle.js и adjacent full_editor.licenses.json) копируются по receipt SHA в текущий src/static. Synthetic bundle в product не переносится. Это локальные исходники, не live/deploy/push.
- `scripts/test-core18-runtime.ps1 -FullRichEditorConfirmation -FullRichBuildToken <token>`: проверяет actual build/source/notice SHA, запускает Django check/migration drift и весь тестовый scope modules.pages/accounts/audit/media/service_requests +fitness (лимит10 минут). Затем обычный login/CSRF/Save→новыйadminGET→publicGET и nativebrowser на synthetic PostgreSQL fixture (ещё≤10 минут), включая H1/HTML/NoJS, таблицы/списки/выделение/Undo20 и metadata limits. Никаких READY-media, production restore или owner passwords.
- Synthetic server и browser находятся в internal unpublished Docker network; разрешены только same-origin requests, внешние попытки блокируются и должны быть0 во всех contexts. Runtime test module выдаётся только exact synthetic GET с bounded readonly bundle; product endpoint для тестов не создаётся. Все временные DB/containers/network/volume очищаются с exact ownership proof; полный src/драйверы/артефакты сверяются до runtime и после cleanup. Build evidence намеренно сохраняется в work, не заявляется global staging=0.
- Source reviews product/backend/integration и harness выполнены независимо, замечания исправлены; это не runtime PASS. Запуск требует одного понятного явного разрешения владельца. Owner interactive restore/READY-media, показ реальной копии, live/VPS/deploy/push остаются отдельным этапом. Source freeze начинается после разрешённого build/staging и до конца runtime/cleanup; новых product fixes внутри прогона нет.

### 0.7. Paste и canonical entities

Plain paste до split/создания PM nodes проверяет исходный UTF-8≤1MiB, NFC/CRLF normalization, controls/lone-surrogates, линейный count будущих text/hardBreak nodes≤20000 и visible codepoints≤200000. Whole-document profile/PM budgets повторно применяются к candidate; отказ сохраняет state/source/dirty и возможность сохранить прежний valid текст. Canonical serializer экранирует NBSP как `&nbsp;` в тексте/attrs. Source unit и native oversized clipboard/обычный edited link-title+entities round-trip включены в§0.6. Заключительный focused source review rich_editor_review APPROVED0/0/0; выполнение NOTRUN.

## 1. Решение владельца и проблема

После двух отклонённых неполных панелей владелец ответил «давай работай» на вопрос о возврате всего визуального набора вместе с сохранением форматирования. Это заменяет ограничение RB4-RICH-Q001 на12 видимых команд в согласованном ниже визуальном scope.134 прежних теста подтверждают light slice, а не соответствие полному эталону.

Visual authority: docs/design/admin-workshop-template.html tools+extra и фактический app/page_editor/assets/editor.mjs primary/secondary/«Дополнительно». Технический источник закрытого представления — DEV07 es-format-v1; старые workflow/backend не переносятся.

## 2. Предлагаемая архитектура

- Сохранить Django typed fields, формы, POST wire, changed-carriers, server validation, роли, PageGrant, Save/CAS/replay, current+previous и Page Undo.
- Заменить ручное расширение Selection/Range на один ограниченный визуальный компонент Tiptap/ProseMirror из уже проверенной прежней реализации. Это изменение прежнего решения target «без JS-зависимости» и требует архитектурного согласования владельца до кода.
- Перенести только нужное ядро в src, отдельный entry и bundle. Не импортировать app/, старый mountEditorPage, HTTP endpoints, draft/rebase/history/media/HTML workflows. Наличие createEditor в старом bundle не делает весь bundle допустимым drop-in.
- ProseMirror state остаётся transient UI; сервер принимает только один canonical HTML fragment в существующем envelope. JSON-документ редактора не становится второй моделью данных/API.
- Серверные ограничения и публичное отображение обслуживает один закрытый pages-owned profile. Произвольные style/class/id/events/data attrs и CSS запрещены.
- Новые schema tables/migrations/import rewrite не нужны; backward compatibility и exact unchanged fragments должны быть доказаны до закрытия gate.

## 3. Зафиксированные пакеты и сборка

Подтверждённые source inputs: environment/editor-package/direct-pins.json, package.json, pnpm-lock.yaml, local-runtime.json. D-330 pins: @tiptap/core/pm/starter-kit/extension-table/text-style/text-align/subscript/superscript3.32.2, esbuild/@esbuild-linux-x640.28.2, pnpm11.25.0. Существующий JS cache work/dev07-package-cache/js/project/node_modules найден; проверено наличие directory, НЕ исполнение/целостность всего дерева.

Старый bundle1111793bytes, SHA2565f802c252a27c8e9cf7ff08a6a16d3216f6b60e575fe9eb752ee52d73bd211ee, не копируется целиком. Новый entry экспортирует только bounded typed rich API. StarterKit defaults, input/paste rules, stock style/link/table rendering, CSS injection и лишние nodes должны быть явно отключены/заменены. Схема содержит только согласованные nodes/marks; никакого CDN/remote import/React/Vue/SPA.

До build проверить cache against locked graph/integrities, разрешённые source imports, лицензии и отсутствие external imports в output. Сборка offline в существующем pinned Linux runner, с readonly package cache, bounded output/metafile и точной очисткой. Host install/PATH/registry/новый пакетный resolver не нужны. tools/editor_package/prepare.mjs содержит download stages и НЕ является разрешённой offline build командой. Конкретный build/test runner готовится и review-ится до отдельного runtime решения; сеть/скачивание/новые images не разрешены.

## 4. Матрица инструментов

| Панель/инструмент | Canonical HTML/правило | Обязательное доказательство |
|---|---|---|
| Основной ряд: p/H2/H3/цитата | прежние p/h2/h3/blockquote | selection/caret, мышь/клавиатура, Save/reload |
| strong/em/u/s, sub/sup | прежние semantic tags | включение/снятие оформления, следующий ввод, Undo/redo |
| Списки, ссылки/снятие ссылки | прежние ul/ol/li, a href/title | closed URL policy прежняя; чужие/protocol-relative URL denied |
| Очистка оформления | снять format spans/semantic marks с selection, сохранить текст и разрешённые ссылки/структуру таблиц | соседний и невыделенный текст/ссылки/таблицы unchanged |
| Локальные undo/redo | только transient история текущего поля | чужое поле и Page current+previous неизменны; reload очищает local history |
| Шрифт | span data-es-font | Inter/Oswald/Arial/Georgia/Times New Roman/Courier New; fixed map из D-301, существующие local fonts/fallback, внешние URLs0 |
| Размер | span data-es-size | exact canonical decimal8..72px, без знака/exponent/units/NaN/Infinity/trailing zeros; bounded length16 |
| Цвет/подложка/«Без фона» | span data-es-fg/bg | lowercase6hex; transparent только bg; arbitrary CSS denied |
| Выравнивание | data-es-align на p/h2/h3/blockquote/td/th | left/center/right/justify; value persists и виден публично |
| Дополнительный ряд: отступы | data-es-mt/mr/mb/ml на p/h2/h3/blockquote/ul/ol/table | numeric integer0..64px как в фактической прежней админке; порядок/caps закрыты |
| Таблица/строки/колонки/удаление | прежние table/caption/thead/tbody/tr/th/td, rowspan/colspan/scope | bounded simple rectangular unit-cell GUI; complex imported geometry/caption/spans сохраняются exact, без silent flatten/delete |
| Отступ ячеек | table data-es-cellpad | integer0..32px; direct cells owning table, без изменения вложенной таблицы |

Макет использует два открытых ряда и отдельный раздел дополнительных инструментов, а не один flex-ряд с автоматическим переносом. Все controls имеют работающую команду; disabled/readonly сложная таблица объясняется явно, как в прежнем bounded table capability.

H1 rich body и HTML/source mode не включены ответом о полном визуальном наборе. Основной page H1 остаётся typed field. Legacy drafts/Stable/history, anchors/protected embeds/images, расширенные target/rel link semantics не возвращаются.

## 5. Серверный carrier и обратная совместимость

- Расширить только literal rich policy: добавить span и перечисленные data-es attrs на точных тегах. No wildcard attributes/style/class/id/events. Не переносить старый normalizer/import pipeline.
- Значения проверяются server-side до mutation, независимо от UI. Duplicate/unknown attrs, CSS syntax/url/var/calc, неожиданные теги/свойства отклоняют whole Save без audit/usages/content mutation.
- Font enum и exact decimal/color/integer grammar едины с frontend compiler; canonical attribute order фиксирован для новых format attrs, старые plain fragments принимаются без изменения bytes/hash.
- Неуказанный формат наследуется; defaults не дописываются в прежний текст. Empty spans/ambiguous representation не нормализуются молча на read.
- Existing1MiB payload/rich budget, visible200000/nodes20000/depth32 и URL/span caps сохраняются. Дополнительные GUI/table/history budgets закрываются до implementation approval; shape не определяется огромными declared spans.
- Unchanged fields используют changed=0 и exact старый fragment; edited export детерминирован и повторно валидируется сервером. Unsupported imported table nodes нельзя потерять при load/export/Save другого текста.
- Employee получает те же text groups, все protected fields отсутствуют в DOM; форматирование не даёт прав на SEO/H1/URL/media/publication. No arbitrary HTML mode fallback.

## 6. Отображение private/public

Один trusted compiler читает только validated carrier attrs и выдаёт fixed CSS declarations. Цвет/размер/отступ не интерполируются как пользовательский selector или CSS source. Same-origin dedicated stylesheet + CSSOM insertRule; запрет inline style/unsafe-inline/eval не ослабляется. Не копировать stock Tiptap style output.

Правила принадлежат конкретному document/editor context, не persistent/global cache. При изменении/уничтожении editor очищаются старые owned rules; лимит правил выводится из действующих rich budgets и подтверждается stress test до кода. Private и public используют один profile, существующие fonts и fallback; CSS не меняет остальную шапку/галерею/шаблоны. Без JS текст и структура доступны, выбранная динамическая типографика использует базовое оформление; это поведение сообщается владельцу до архитектурного согласования.

При необходимости нового способа доставки CSS/CSP вместо указанного compiler — остановка для review; не вводить route/nonces/security weakening молча. Проверить, что существующий service-body renderer сохраняет новые attrs через card/table transformations.

## 7. Приёмка до реализации

- FULL-01: на реальном editor видны все группы матрицы, оба ряда и дополнительные controls; desktop320/736/1024/1440 без root overflow, mobile touch44px, focus/labels.
- FULL-02: для КАЖДОГО инструмента selection/caret → команда → changed field → canonical export → Save → новая admin GET → public GET/render сохраняет ожидаемый результат; соседнее поле и protected groups exact.
- FULL-03: keyboard/mouse, collapsed selection/дальнейший ввод, switch к SEO/другому rich/toolbar, local Undo/redo и paste plain text. R1 stale/foreign/disconnected ranges не форматируют покинутое поле.
- FULL-04: unchanged legacy fragments и complex tables/caption/scope/spans round-trip exact; работа с simple таблицами не теряет текст соседних ячеек и не создаёт huge geometry allocations.
- FULL-05: bypass UI с forbidden style/attrs/URLs/caps отклоняется целиком; CSRF, session/role revocation, CAS/replay/rollback/current+previous прежние.
- FULL-06: private/public computed styles совпадают с carrier values; CSSOM lifecycle/rule cap/context isolation/CSP, local fonts/fallback, zero external requests. Отдельно проверить public NoJS baseline: текст/структура/таблицы доступны, выбранные font/size/colors/alignment/margins заменяются базовым оформлением.
- FULL-07: bundle reproducible/pinned/license-safe/no external imports; отсутствие legacy mount/backend/HTML/images workflows; no new DB schema/dependencies Python.
- FULL-08: synthetic regression + native browser acceptance на готовом bundle; normal326/exact115/owner preview/source audit/exact cleanup отдельно по готовому runtime пакету. Прежние134 не являются заменой FULL-01…08.

## 8. Следующее решение

AP09-FULL-ARCH-Q001: согласовать перенос ограниченного локального движка Tiptap/ProseMirror3.32.2 из прежнего редактора в текущий typed adapter и закрытый carrier/CSSOM подход. Это конкретный выбор архитектуры/JS зависимости по AGENTS/D-041, а не разрешение build/install/Docker/media/live/push. После согласования координатор закрывает числовые/GUI/history детали через independent review, реализует матрицу и статические проверки; затем предлагает один конкретный reviewed build/test/browser пакет.

Independent direction review rich_editor_review APPROVED P1/P2/P3=0/0/0. Это не implementation/source approval. До кода закрыть numeric/history/table/rule budgets; перед build проверить весь cache/graph/licenses, на основании одного наличия directory integrity не заявляется. Reviewer отдельно подтвердил существенный tradeoff: безJS публичная страница теряет все выбранные carrier font/size/colors/background/alignment/margins, сохраняя текст и структуру. Владелец должен услышать это до ответа ARCH-Q001. Если потребуется полное оформление безJS, способ доставки CSS пересматривается до кода.

## 9. Уточнённые границы для implementation review

Владелец увидел исходный полный эталон через work/design-proposals/full-editor-reference.html и ответил «Да, это оно». Это подтверждение визуального эталона; отдельные ARCH-Q001 (движок/NoJS) и FULL-HTML-Q001 (HTML/H1 из показанного старого макета) запрошены явно. Пока ответов нет, связанные product изменения не выполняются. Технические уточнения ниже — proposed pre-code contract, не молчаливое принятие choices.

### 9.1. Literal carrier

- Font enum: inter/oswald/arial/georgia/times-new-roman/courier-new; fixed family maps как DEV07. Font attrs только на span; data-es-size/fg/bg только на span. Span обязан иметь хотя бы один format attr и только разрешённый inline content, не block/table children.
- Size: ASCII decimal с максимум16 символами, canonical8..72; без leading zeros/знака/exponent/units, дробная часть не оканчивается0. Client control принимает decimal, приводит к canonical string до изменения DOM; server не исправляет ввод молча.
- fg: `#[0-9a-f]{6}`; bg — то же либо `transparent`. Aliases/rgb/var/calc/functions/URLs/экранирование не принимаются как canonical attrs.
- align: left/center/right/justify только p/h2/h3/blockquote/td/th. mt/mr/mb/ml — canonical ASCII integer0..64 только p/h2/h3/blockquote/ul/ol/table. cellpad — canonical integer0..32 только table.
- New format attrs упорядочены лексикографически после прежних tag-owned href/title/colspan/rowspan/scope в фиксированном старом порядке serializer. Новый span всегда format-only; duplicate/unknown attrs запрещены. Strict order применяется к nodes с новыми format attrs, не переопределяет accepted canonical byte order старых plain fragments.
- Общий distinct format-atom cap2048 на один payload: atom=(attr,value), агрегируется по всем rich fields и body каждой action. Cap+1 — whole-save refusal. Старый rich-v1 без форматирующих attrs не затрагивается; прежние source/payload/node/text/depth budgets сохраняются.

### 9.2. CSS compiler lifecycle

- Dynamic rule создаётся только для validated atom; одна rule на atom, поэтому cap2048 rules на один payload. Fixed selector prefix — server-owned rich root, который не допускается в payload. Attr name/tag/property/selector pieces из literal map; value grammar из9.1, пользовательский CSS/selector не принимается.
- Private form проверяет combined rich cap2048 перед принятием transaction; public читает уже validated payload. На одной странице с несколькими valid projection contexts stylesheet budget4096 owned dynamic rules; нельзя подсчитать только один field и оставить остальные без контроля.
- Dedicated same-origin stylesheet, known static prefix правил/локальных font-face; dynamic rules удаляются/перестраиваются только в owned suffix. Чужие stylesheet/rules не затрагиваются. Rebuild исходит из current DOM/carrier, не всех когда-либо выбранных цветов; нет бесконечного cache.
- Если полный новый rule set не может быть установлен, private editor показывает безопасную ошибку и блокирует Save без потери текста; public сохраняет базовый доступный текст. Целостность current rich data не зависит от успешного CSSOM. Compiler не выполняет запросы или загрузки font URLs.
- cellpad rule адресует только direct cells owning table через точные thead/tbody/direct-row paths; nested table padding не переопределяется. Отступы не могут менять outer page/header/nav; wide/nested rich structures имеют локальную прокрутку.

### 9.3. Table GUI и exact preservation

- Создание — bounded3×2 таблица (одна строка заголовков и две body строки), default cellpad4. Add/delete row/column/padding/delete-table — только внутри выбранной собственной simple table.
- Simple editable structure: rectangular unit-cell geometry, optional one-row thead + tbody, одинаковая ширина actual rows, без nesting/caption/protected nodes. Не строить dense grid по declared rowspan/colspan. Actual aggregate UI slots≤20000 и PM nodes≤40000; общий canonical nodes≤20000 остаётся независимым более строгим limiter.
- Сложные accepted tables/caption/scope/spans представлены exact opaque table node с явным сообщением о недоступности structural GUI. Их raw canonical HTML выдаётся только из заранее validated approved fragment, не из пользовательского unchecked HTML. Не терять bytes при редактировании соседнего текста; unknown/unsupported элементы не замещать пустым текстом.
- Opaque означает запрет structural GUI, НЕ запрет изменения текста. Для собственной выбранной cell/caption — bounded text bridge: видимый текстовый фрагмент открывается в обычном text input/textarea, без HTML-source. При нескольких semantic runs редактируется выбранный run; соседние runs и оформление сохраняются. Следующий/предыдущий run доступны без создания тысячи отдельных inputs.
- Bridge tokenizes только validated canonical table HTML линейным quote-aware reader с source offsets, ограниченным1MiB/nodes20000/depth32. Он не строит grid по span values и не является вторым HTML/normalization profile. Text decoder обрабатывает только уже выделенный text token; новые данные экранируются как text. Для исходно пустой собственной cell/caption вставка text token допустима в точно установленной content boundary без удаления существующих nodes.
- Apply заменяет только исходные string slices выбранных text tokens, в обратном порядке offsets; Unicode/code-unit границы не разрезают surrogate pairs, неизменные UTF-8 bytes tags/attrs/geometry/caption/других text tokens остаются exact. Перед заменой проверяются field/view/document/node identity, exact исходный canonical HTML opaque fragment и current selection. Candidate повторно проходит тот же closed client profile/budgets, после чего одна PM transaction изменяет только canonical HTML attrs этого table node. Server валидирует whole fragment на Save. Cancel/stale/refusal не меняют doc/dirty/history.
- Text bridge acceptance: merged/nested/header/caption fixtures, entities/Unicode/empty cell, hostile text `</td><script>` остаётся текстом; изменён только выбранный run, соседние bytes exact. Undo/redo возвращает обе версии; после Save/reload/admin/public виден новый текст при прежней структуре. UI явно объясняет: текст менять можно, структурные команды для этой таблицы недоступны.
- Удаление последней строки/колонки не выполняется как скрытое удаление таблицы: для полной таблицы отдельная явная команда. Каждая операция является одной undo transaction. При cap/shape refusal current document остаётся exact.

### 9.4. Локальная история и selection

- История в памяти per rich field, глубина20 событий, набор текста объединяется с интервалом500ms; команды форматирования/таблиц — отдельные события. Reload/unmount/logout очищают историю; localStorage/IndexedDB/server history отсутствуют.
- Общий form history budget32MiB canonical-byte-equivalent estimate. Для поля budget estimate = maximum validated canonical bytes since last history reset × (undoDepth+redoDepth), aggregate по mounted fields. Это консервативная accounting-граница, не заявление hard heap limit.
- При превышении budget сначала очищается самая старая история неактивного поля, затем при необходимости собственная. Очищается только undo/redo plugin state при сохранении current doc/selection/changed-carrier. Пользователь получает короткое сообщение об ограничении истории; содержимое и Page current+previous не меняются.
- Reset bridge: захватить mounted view и exact EditorState; найти ровно один штатный history Plugin и его PluginKey. В одной синхронной операции построить intermediate state.reconfigure без этого plugin, затем reconfigure с исходным точным ordered plugin array, теми же Plugin instances/keys. Только конечное состояние передаётся view.updateState; промежуточное состояние view не наблюдает. Это повторно инициализирует ровно history state.
- До updateState обязателен proof: doc и selection сохранены, storedMarks exact, для каждого non-history plugin getState имеет прежнюю identity/value; plugins/key identity и order совпадают с исходными, parent dirty/carriers/onDirty не изменены. При failed proof исходное состояние не заменяется; дальнейшие doc-changing операции остановлены безопасным сообщением, уже введённый valid текст остаётся доступен для штатного Safe Save. Новый editor instance/общий EditorState.create вместо selective reset запрещён.
- Во время IME composition reset откладывается до compositionend с повторной identity проверкой. Временное превышение accounting budget ограничено одной активной field history:≤20 событий×1MiB; общие source/node/text caps всё равно действуют. Объявленный32MiB — normal accounting target, не hard heap bound во время composition. Никакие composition bytes не удаляются ради лимита.
- Forced-budget acceptance включает collapsed strong и typography/storedMarks, следующий ввод до/после reset, multi-field histories и non-history plugin-state sentinels. Dirty/carriers/doc/selection/marks/sentinels неизменны, undoDepth/redoDepth=0 только очищенного field; другая история не очищается без собственного budget policy. Отдельно composition/stale/fault cases.
- Команда требует актуальную selection собственного mounted editor; stale editor/document/selection bookmark, чужой input/rich или disconnected view не разрешают команду. После перехода в toolbar можно пользоваться только bookmark этого field с тем же document identity; после ухода в SEO/другой field bookmark сбрасывается.
- Collapsed mark/typography commands применяются к следующему вводу; range commands не теряют соседний текст/ссылки. Undo/redo ограничены своим field и проверяют те же ограничения/dirty состояние. Paste — plain text, browser autolink/input rules/execCommand отключены.

### 9.5. Условия перехода к коду

Independent review должен проверить9.1–9.4, closed field/action matrix и backward preservation; direction review§8 этого не заменяет. После фактического owner ответа ARCH-Q001 закрывается выбранный способ отображения; FULL-HTML-Q001 меняет scope только явным ответом, а не наличием кнопок в demo. Build/cache execution/runtime требуют отдельного готового reviewed bounded package. Никаких новых зависимостей/скачиваний/target images до этих gates.

Pre-implementation review rich_editor_review сначала запросил R1 (сохранение storedMarks/non-history states при reset) и R2 (text edit в complex tables). Исправления внесены в9.3/9.4; focused repeat APPROVED P1/P2/P3=0/0/0. Это проверка контракта, не готового кода. Реальная глубина history20 должна быть доказана forced-limit acceptance, одним library parameter она не считается подтверждённой. ARCH-Q001 и FULL-HTML-Q001 явно запрошены, ответы ещё не получены; не трактовать defaults либо visual «Да, это оно» как техническое разрешение.
