# 心電圖、動脈壓與血氧讀值對不上時

**看到異常，先問哪一個量測環節可能改變。** 同一個病人可以同時有真實病變與量測失真。這三個合成案例把兩種解釋一起保留，並列出什麼資料能區分它們。內容只供回溯審查，臨床判讀與照護由合格醫療人員負責。

宿主可讀取 `clinical://domains/cardiovascular-signal-integrity` 或直接查閱[同一份 YAML](../../config/domains/cardiovascular_signal_integrity.yaml)。`reviews` 下有三組問題，`references` 提供 19 筆文獻與更正紀錄，逐筆列出研究設計、查閱範圍、限制、PMID、網址與可核對的 DOI。未取得 DOI 時保留 `null`。這是有目的的選讀，多數只核對摘要，沒有做系統性綜述或估計診斷效能。

## 哪些數字來自同一個感測器？

光體積變化描記（PPG）的振幅、脈率與 SpO₂ 都依賴探頭訊號。即使三者同步變化，也不能算三份獨立證據。臨床紀錄、模擬與文獻分開保存。

```mermaid
flowchart TB
    E["ECG 原始訊號與貼片紀錄"] --> Q["QRS、RR、導程形態"]
    A["動脈導管與轉換器"] --> P["壓力波形與脈壓"]
    S["血氧探頭"] --> O["PPG、脈率與 SpO2"]
    Q --> R["RootCause 相依性審查"]
    P --> R
    O --> R
    D["Doppler 或 co-oximetry"] --> R
    R --> H["保留競爭假說"]
    M["CRB 合成情境與文獻"] -.->|提出核對問題| H
```

## 哪些觀測會改變判斷？

| 合成輸入 | 可能的解釋 | 可用來區分的待查資料 |
| --- | --- | --- |
| [肢導程](limb_reversal.txt)出現負向 I、正向 aVR，胸前 R 波仍向左增加，另有胸悶 | RA/LA 接反、mirror-image dextrocardia、acute myocardial ischemia | 原始接線紀錄、可比較的標準 ECG 與心臟位置影像。胸悶及動態缺血證據要另行審查。 |
| [右胸前導程](chest_position.txt)有可辨認的 P 波、負向 P、rSr′ 和 ST elevation | V1/V2 偏高、type 1 Brugada ECG pattern、anterior myocardial ischemia | 核對原始肋間、是否刻意高位記錄及同步臨床背景。標準位置重錄正常仍可能漏掉異常。 |
| [脈搏不一致](irregular_pulses.txt)有不規則 RR、動脈壓波幅變動、光學脈率偏低及 SpO₂ 起伏 | AF 下射血變動、全身低流量、導管失真、光學漏搏、真實低氧 | 先核對時鐘與訊號品質。射血問題看同步 LVOT Doppler，導管問題看動態反應，氧合問題看同時段、相同飽和度定義的動脈血 co-oximetry。 |

### 可逆的接線與無法唯一反推的位置

固定心臟訊號、增益、胸前位置和中性電極，只交換右臂與左臂（RA/LA）接線，I 反號、II 與 III 對調、aVR 與 aVL 對調。aVF 及 Wilson 中央端不變，所以六個胸導程也不變。再交換一次可以還原，兩次記錄都滿足 `II = I + III`。單靠這條恆等式找不到接反。[Paul 與 Jacob](https://pubmed.ncbi.nlm.nih.gov/37739313/)也說明右位心的鑑別。

若反向的是 III，I 與 II 對調，應另查左臂與左腿（LA/LL）。竇性心律下 I 的 P 波高於 II 可作為線索。若 II 反向而 I 與 III 彼此對調又反號，應核對 RA/LL。這些比對都需要可比較的基準，單一負向波形不足以判定接錯。

胸前電極實際位移時，改變取決於方向、部位、人體幾何與心搏階段。[Kania 等人](https://pubmed.ncbi.nlm.nih.gov/24142562/)的插值研究無法為任一張 ECG 提供唯一座標。核對 V1/V2 是否位於胸骨右緣及左緣第四肋間。有組織且可判讀的心房活動時，[V1 全負 P 波或 V2 負向 P 成分](https://pubmed.ncbi.nlm.nih.gov/19242281/)可提示偏高。V1 單獨雙相 P 波不夠特異，AF 缺乏有組織的 P 波時應停用這項線索。[高位導程可顯現真正的 type 1 Brugada pattern](https://pubmed.ncbi.nlm.nih.gov/29472037/)，[過低的胸導程也曾遮蔽 ST-T 異常](https://pubmed.ncbi.nlm.nih.gov/29212870/)。

### 同一個平均心率仍可有不同的心輸出量

先對齊流量的量測位置、時間窗及方向。若 `Q(t)` 是 mL/s，時間窗 `T` 用秒，該窗平均心輸出量為 `60 × ∫Q(t)dt / (1000 × T)` L/min。只納入落在時間窗內的射血部分，避免跨界心搏被整搏重算。若選的是完整的 `N` 個週期，`SV` 用 mL，`RR` 用秒，逐搏量與積分採用相同的前向或淨流量定義，則有

$$
\overline{CO}=\frac{60\sum_{i=1}^{N} SV_i}{1000\sum_{i=1}^{N} RR_i}
=\frac{60N}{\sum_i RR_i}\cdot\frac{\sum_i SV_i}{1000N}.
$$

即使有 AF，完整週期數除以總時間，再乘同一批心搏的平均 SV，恆等式仍成立。逐拍 `60/RR` 的算術平均通常會改變權重。少一個 PPG 峰只代表該處沒有辨認出波峰，不能把對應 SV 填成零或刪掉那一搏。

- [Clark 等人的 16 人起搏實驗](https://pubmed.ncbi.nlm.nih.gov/9316536/)比較房室結消融後相同平均心室率的兩個條件。不規則重播與規則起搏的組平均 CO 分別是 4.4、5.2 L/min。這個差值不能直接套到個別病人。[39 人 Doppler 研究](https://pubmed.ncbi.nlm.nih.gov/9874054/)提示應保留前兩個 RR，流速積分換算體積仍要知道對應截面積。
- [17 人擬合研究](https://pubmed.ncbi.nlm.nih.gov/41420468/)中，容許心房不協調收縮比設定完全沒有收縮得到較低的整體絕對誤差。可把兩者當分支假設。研究出現系統性壓力偏差，也沒有驗證 ClinicalRuleBench。
- [動脈壓波形](https://pubmed.ncbi.nlm.nih.gov/32331527/)可能因欠阻尼而高估收縮壓與脈壓，過阻尼則會低估。原文圖 4 有[更正](https://pubmed.ncbi.nlm.nih.gov/32576244/)。[脈搏缺損研究](https://pubmed.ncbi.nlm.nih.gov/3221309/)量的是頸動脈脈波，不能直接當成指尖 PPG 檢出門檻。
- [低灌流與動作](https://pubmed.ncbi.nlm.nih.gov/11749687/)能使顯示值失真。[146 名志願者的研究](https://pubmed.ncbi.nlm.nih.gov/38109495/)也觀察到低灌流合併較深膚色時，部分 SpO₂ 讀值偏高而漏掉真實低氧。不能由振幅指定誤差方向或按膚色套用修正常數。
- [全身氧輸送量](https://pubmed.ncbi.nlm.nih.gov/9804723/)由 CO 與動脈血氧含量共同決定，後者還受 hemoglobin 影響。即使 SpO₂ 正常，低流量仍可降低氧輸送。[器官灌流](https://pubmed.ncbi.nlm.nih.gov/30968023/)還需要該器官的觀測。

## 何時必須保留未決？

先檢查來源、單位和時間。比較 ECG、arterial line 和 PPG 時，要容許機電延遲、脈波傳遞與裝置平均時間。臨床問題不同，能區分假說的下一筆資料也不同。

```mermaid
flowchart TD
    A["rc_start_session 來源清單"] --> B["rc_add_evidence 核對原文"]
    B --> C["rc_propose_hypothesis 列出待查假說"]
    C --> D["rc_link_evidence_to_hypothesis 記錄相依性"]
    D --> E["rc_reflect 與衝突檢查"]
    E --> F{"觀測及審核充分嗎"}
    F -->|否，本例| G["保留初稿與資料缺口"]
    F -->|是| H["完整鑑別與因果審查"]
```

## 本機操作畫面

<!-- demo -->

在已依[專案規則](../../AGENTS.md)設定 Git hooks 的工作樹執行 `git hook run pre-commit -- --signal-review`。它只重播[三個具名合成案例](../../tests/test_cardiovascular_signal_review.py)，使用暫存資料目錄，沒有授權審查者，不讀取病歷或呼叫外部服務。畫面中的 `must review` 標示應保留的高風險鑑別。

![三份合成來源透過原生 MCP 產生 3、3、5 個候選，三案皆為 finalized=False](../../docs/screenshots/cardiovascular-signal-review.png)

13 段原文對應 11 個待查假說，每個假說都有支持及反駁的預期結果。檢查確認來源雜湊與片段定位，所有時間保持 `unknown`。連結使用 `QUANTITATIVELY_UNKNOWN` 和中性 LR 1.0，不增加或減少支持度。這次只驗證來源追溯、假說與停止條件。合成材料不能估計臨床準確率或取代授權的來源覆核。

跨專案交接依[契約](../../agent-contract.json)使用 `evidence_review`，附完整來源 Git SHA、去識別輸入雜湊、限制、引用、時間窗、替代解釋、相依性和人工審核狀態。`evidence_traceability` 僅支持來源追溯。後續新增資料時保留原工作階段，以完整的新清單重新審查，避免改寫原始紀錄。
