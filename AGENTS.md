# RootCause MCP Clinical Reasoning Harness

## 開發與提交規則

- 早期開發直接改寫，移除被取代的 API、別名及舊版分支。同步更新呼叫端、測例、契約與文件。保留可稽核的歷史結果、來源與資料版本，禁止默默改寫凍結紀錄。
- 只執行本機 pre-commit。依暫存變更選必要的檔案或具名測例，限制輸出。不得執行全量測試、全庫檢查、基準、pre-push 測試或 GitHub Actions（含排程及手動觸發）。若其他文件、範例或工具預設值有衝突，以此規則為準。
- 初次設定執行 `git config core.hooksPath .githooks`。提交前先暫存，使用 `git hook run pre-commit` 或由 git commit 自動執行。報告選測範圍，不將局部通過宣稱為全庫驗證。
- 升級時比對穩定版與共用套件鎖檔，依專案獨立安裝。禁止跳過相依解析或強制覆寫不相容的版本。

These are the workspace instructions for agents developing or using RootCause MCP to turn multiple de-identified clinical records into an evidence-grounded differential diagnosis and medical root-cause analysis.

## Goal

Produce one auditable case package with source lineage, canonical timeline, competing DDx, Bayesian evidence links, cognitive audit, Fishbone/Why/HFACS analysis, conservative causation status, limitations, and qualified-human review state.

## Working style

- Use Traditional Chinese unless the user requests another language.
- For clinician-facing prose, keep canonical diagnosis, test, drug, and procedure names in English. On first use, an established abbreviation may be written with an optional Traditional Chinese gloss; never invent a translation or expand an ambiguous abbreviation.
- Treat the system as retrospective decision support, never an autonomous diagnostic or treatment system.
- Separate source observations, host extraction, clinical interpretation, hypotheses, and causal claims.
- Treat `unknown`, `unverified`, and `insufficient data` as reasoning inputs: state which mechanisms remain open and what evidence would discriminate them instead of turning missingness into a negative finding.
- Never fabricate a probability or likelihood ratio. An uncalibrated compatibility default is an implementation placeholder, not clinical probability, rank, or certainty.
- Keep updates concise and state which workflow gate is complete or blocked.

## Required harness

For case analysis, handoff, prompt/resource design, or agent integration, read:

- `.codex/skills/rootcause-clinical-reasoning-harness/SKILL.md`
- `.codex/skills/rootcause-clinical-reasoning-harness/references/case-handoff.md`
- `.codex/skills/rootcause-clinical-reasoning-harness/references/clinician-ddx-discussion-zh-tw.md` when writing a clinician-facing DDx discussion
- `clinical://contracts/case-input-manifest`
- `clinical://contracts/case-analysis-report`

Equivalent copies live under `.cline/skills/rootcause-clinical-reasoning-harness/` and `.claude/skills/rootcause-clinical-reasoning-harness/`. Keep the three harness files byte-identical to the Codex source.

## Mandatory case workflow

1. Start or resume one de-identified case/session; reuse the handed-off session ID.
2. Read the live input contract and pass a schema-version `1.0` source manifest for every supplied source when creating the session.
3. After extraction, append one authorized `rc_adjudicate_source` review per source. Keep the manifest identity and digest immutable; finalization requires reviewed, de-identified, independence-adjudicated source events with reviewer, time, and rationale.
4. Record atomic exact snippets, source locations, whole-file/source-span hashes, and typed source-faithful time. Use an aware `instant` only when the source contains an offset; retain `date`, `range`, `relative`, or `unknown` without inventing chronology.
5. Build the maximum reasonable mechanism-based DDx for the phenotype and time course. Choose a syndrome-appropriate breadth framework and review every required framework cell; a final PRIMARY audit may retain `REVIEWED_INSUFFICIENT_DATA` with unknowns/tests but no `NOT_ASSESSED`. Three unique diagnoses, two non-`UNKNOWN` mechanisms, and one applicable must-not-miss diagnosis are deterministic finalization floors, not a clinical target or cap; avoid both premature closure and an unbounded laundry list.
6. For every active candidate, record why it was considered, mechanism and diagnostic role, source-linked support/refutation/neutral evidence, candidate-specific unknowns, a discriminating test or genuine evidence disposition, and a qualitative certainty label. Select the leading hypothesis explicitly with a reason; array order and compatibility values never select it.
7. Link evidence using the direct applied LR: `>1` supports, `<1` refutes, and `1.0` is neutral or quantitatively unknown. A non-neutral LR requires a distinct, verified `LITERATURE` calibration-evidence record plus the patient evidence it is applied to. Do not count `1.0` as support/refutation or display an uncalibrated prior/posterior as clinical probability.
8. Record uncertainty, missing data, alternative explanations, and cognitive-bias checks. Keep observation, inference, and causal claim explicitly separated.
9. Complete Fishbone and Why analysis. Every Fishbone cause needs an authorized persisted HFACS `CONFIRMED` or `NOT_APPLICABLE` review, and every proposed Why root needs a conservative causation audit with exact ledger lineage.
10. Run conflicts/readiness checks and obtain named qualified-human review before finalization. Manual confirmation, source/HFACS adjudication, and finalization require reviewer membership in `ROOTCAUSE_AUTHORIZED_REVIEWERS`.
11. Produce the unified report plus machine-readable case-handoff record and validate the envelope against `clinical://contracts/case-analysis-report`.

The v1 manifest is pinned and has no amendment tool. When a new source appears,
keep the case preliminary and use an operator-controlled superseding-session replay
with a complete replacement manifest; preserve the prior session ID and revisit
every affected downstream stage. `rc_adjudicate_source` appends processing/review
state for a registered source; it never adds, removes, or rewrites manifest identity.

## Tool profiles

- `all`: complete 46-tool discrete surface.
- `condensed`: 8-tool workflow facade; use only advertised action enums and hand off discrete-only operations.
- `clinical`: partial clinical reasoning surface; hand off for RCA rather than skipping it.
- `rca`: partial system RCA surface; require the prior evidence/DDx ledger before assigning causes.

Discover tools at runtime. Do not assume JSON Schema defaults are injected, call undocumented facade actions, or parse an error-looking text response as success.

## Host extraction boundary

RootCause MCP currently consumes structured evidence one item at a time; it does not batch-ingest or parse raw PDF, DOCX, image, scan, spreadsheet, or EHR exports. The host agent or an approved extractor must preserve exact text/cells, source locations, hashes, units, negation, OCR corrections, time precision, and extraction method. Do not claim MCP provenance verification for inaccessible or binary sources.

## PHI and clinical guardrails

- Minimize and pseudonymize PHI. Never put direct identifiers in session IDs, prompts, filenames, logs, literature queries, or reports unless explicitly authorized in an approved secure environment.
- Treat raw snippets, databases, checkpoints, exports, screenshots, and tool responses as PHI-bearing.
- Never fabricate quotes, timestamps, hashes, codes, probabilities, LRs, citations, reviewer identity, or causal verification.
- Never normalize a date/time beyond source precision or silently repair OCR.
- Keep must-not-miss hypotheses visible until evidence-based exclusion.
- Do not finalize on agent confidence alone. Record the reviewer name/role and unresolved safety issues.
- Never use manual evidence confirmation for an identity absent from the operator-controlled `ROOTCAUSE_AUTHORIZED_REVIEWERS` allowlist.
- Escalate urgent active-care concerns to a qualified clinician.

## Repository work

- Preserve unrelated user and concurrent-agent changes in the working tree.
- Treat `.codex/skills`, `.cline/skills`, `.claude/skills`, `AGENTS.md`, and `.github/copilot-instructions.md` as bundled harness assets.
- Validate the canonical skill with the skill-creator `quick_validate.py`, then verify the three mirrored files by hash/diff.
- Use the staged pre-commit hook for focused checks only.
- Keep runtime code, report contracts, and packaging out of a harness-only change unless the user expands scope.

## Optional PubMed and Zotero handoff

Use literature tools only when the user requests evidence lookup or when a quantitative LR/guideline needs a current citation.

- Formulate a de-identified PICO/query; never send raw patient text or identifiers to external literature services.
- Keep discovery/search/export in PubMed Search MCP. Distinguish peer-reviewed articles, preprints, and metadata-only records.
- Keep library persistence, collection selection, and duplicate inspection in Zotero Keeper.
- Ask before importing anything into Zotero, confirm the target collection, and check duplicates first.
- Literature supports a claim; it never replaces case-specific source provenance or qualified clinical review.

## 專案分工與開發準則

先讀[分工與相依原則](docs/responsibilities.md)。

- 外部計算需保留輸入對應、量表版本、適用性與來源。禁止把分數、模擬或證明當作新的獨立病人觀察、校準用文獻或已確認的病因。
- [壓力和區域量測](examples/regional_review/README.md)需分開審查有效時窗、可用時間、上游量測及擬合來源。TCD 速度、區域飽和度或氧輸送都不能直接充當腦攝氧或缺氧金標。公開波形的驗證要先固定用途、分組、時間、失敗規則和基準，唯讀本機處理，僅保留授權彙總。
- 不替外部工具增加跨庫讀取權限。沿用既有 manifest、報告 schema、來源審查、人工覆核和 PHI 規則。
- 變更 SDK 後用鎖檔安裝全部 extras，重跑工具探索、案例重播、報告與型別檢查。不要因數值套件相依衝突而移除 causal 選配功能。

## 引用與來源

- 名稱、作者、授權或套件版本改動時同步 CITATION.cff、CITATION.bib 和 CITING.md。引用時記錄實際使用的完整 Git SHA。DOI、ORCID 只填已確認的識別碼。
- 新增研究結果要分別記錄軟體、文獻或資料、數學前提與驗證範圍。保留第三方授權，不公開病例、受限資料或私人相依清單。

## 人類審閱與圖解規範

所有層級、所有語言的 README 與重點文件都要有至少兩張不同的 Mermaid 圖。第一張解釋元件及資料邊界，第二張呈現操作順序、失敗或停止條件。圖前寫清楚要回答的問題，優先使用讀者在介面上找得到的名稱。維護架構、流程、介面或研究狀態時，同一提交更新相關圖與說明。規劃、合成示範與已驗收結果要分清楚。

**證據覆核要核對的內容**

```mermaid
flowchart LR
    A["來源與時間"] --> B["假說及證據缺口"]
    B --> C["可支持的主張"]
    B --> D["仍待核對的限制"]
```

**文件更新順序**

```mermaid
flowchart LR
    A["核對本版行為"] --> B["更新元件與流程圖"]
    B --> C["有示範時擷取實際畫面"]
    C --> D["檢視渲染與遮蔽敏感內容"]
    D --> E["暫存後執行本機選測"]
```

- 重點文件涵蓋架構、主要入口、整合、操作與驗證指南。新增或移動時更新 [.githooks/visual-docs.tsv](.githooks/visual-docs.tsv)。每列第一欄為文件，後續各欄為該頁要顯示的 PNG 截圖，欄位以 Tab 分隔，清單路徑一律從庫根目錄起算。產生式文件須同步維護產生器與來源。
- 程式 Demo 以 `<!-- demo -->` 標記，附本機介面或終端實際輸出、可重現的輸入或命令、讀圖重點與限制。用有替代文字的 Markdown 相對路徑嵌入對應 PNG，不能用概念圖或捏造的回應冒充。只用合成案件，保留尚缺來源的狀態。禁止病人身分、機密、憑證、隱藏評測資料或未授權內容。
- [.githooks/visual-docs](.githooks/visual-docs) 只讀暫存版本與受影響的文件，檢查不同圖塊、已登錄圖片的引用與檔頭。提交前另在支援 Mermaid 的預覽中確認箭頭、標籤和內容，審閱者確認畫面與步驟吻合。
