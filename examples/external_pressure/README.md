# R15 外部動脈壓資料的時間與來源審查

<!-- key-document -->

[事前規格](plan.json)在 `065090bad1c53d25b8eac26f54ec23fd82aeccfd` 固定。選取原始訊號之前已鎖定病程抽樣、通道、時間、排除條件和權重。這裡只公布[資料覆蓋率](aggregate.json)。預測器與凍結後的外驗比較由 ClinicalRuleBench 管理。原始資料不得送入 agent、工具提示、原始碼庫或外部服務。

**哪些記錄可以進入外驗？**

```mermaid
flowchart LR
    A["MGH/MF 250 筆"] --> B["雜湊排序取 40 筆"]
    B --> C["核對官方檔案與唯一 ART 或 ABP"]
    C --> D["33 筆可讀通道"]
    C --> E["7 筆空組，保留分母"]
    D --> F["本機唯讀 12 秒窗"]
    F --> G["僅彙總可輸出"]
    H["R13 另源開發"] --> I["預測程式先凍結"]
    I --> J["另行執行外驗"]
    F --> J
```

Massachusetts General Hospital 的重症、手術室和心導管資料，和 R13 的糖尿病研究訪視來自不同收案與機構。CRB [R9](https://github.com/u9401066/clinicalrulebench/blob/fef6bbba80058cc853d683aee46c3acbc691f298/research/induction/r9-catheter/sources.md)查過此來源的目錄。R15 以來源與記錄分組保留外驗。資料庫標示 250 名病人，本次取 40 個不同記錄碼且資料檔雜湊互異。同人所有時窗只在該組。沒有跨資料庫身份鍵，無法保證不同研究之間絕無同人。

**何時保留空組或停止？**

```mermaid
flowchart TD
    A["官方索引與 40 對檔案"] --> B{"摘要一致且無重複？"}
    B -->|否| C["停止整批，不能替補"]
    B -->|是| D["以原生時間順序分窗"]
    D --> E{"連續五窗皆有效？"}
    E -->|否| F["跳過此起點，不能跨缺口拼接"]
    E -->|是| G["前三窗為輸入，後二窗分別比較"]
    G --> H["記錄內取平均，再等權彙總"]
```

## 本機複核

依 [PhysioNet MGH/MF 1.0.0](https://physionet.org/files/mghdb/1.0.0/) 的授權，於工作樹外的私有資料夾保留 `SHA256SUMS.txt`、`RECORDS` 與入選的原始 `.hea`、`.dat`。對每個代碼計算 ASCII 字串 `r15:` 後接該代碼的 SHA256，依十六進位摘要升序取前 40 筆。[讀取器](study.py)的 `selection` 函數使用同一規則。以 `git hook run pre-commit -- --external-pressure /absolute/private/folder` 讀取本機資料，核對結果是否等同本目錄的 aggregate.json。此入口無網路、無個人資料輸出、無自動建案。

[WFDB 212](https://physionet.org/physiotools/wag/signal-5.htm) 每三個位元組打包兩個有號十二位元值。八通道每幀合計十二位元組，讀取動脈壓欄，依 header 的 ADC 基線與增益換回 mmHg。若 [WFDB header](https://physionet.org/physiotools/wag/header-5.htm) 的樣本數為零，表示時長未指定，本次一份檔案由通過官方摘要核對的完整幀數決定長度。格式或長度不符即停止。嚴禁以 CVP、PAP 或一般 Pressure 標籤代替動脈壓。

每份取最初至多 60 個完整的 12 秒窗，每窗 4,320 個樣本。採用 R13 的研究濾則，任何缺樣、低於 20 或高於 260 mmHg、或 p95 與 p05 差小於 5 mmHg 的窗均停用。先依序檢查缺樣、範圍、變異，按首個原因統計。僅使用原位連續五窗，t−2 到 t 的三窗作輸入，t+1、t+2 獨立計分。每組內可重疊，不能把預測起點視為獨立病人。

|項目|結果|
|---|---:|
|選取記錄|40|
|有可核對的動脈通道|33|
|完整窗|1,980|
|超出研究範圍／變異太低|980／21|
|有效窗|979|
|有效起點／可用通道內總起點|814／1,848|
|至少一個有效起點的記錄|26|

可信任的本機評分器可在記憶體呼叫 `pressure_rows(folder)`。每個記錄碼對應一組，每列五個數依原時間順序排列。14 個空組保留在覆蓋率分母。缺測和品質排除造成明顯偏選。時間窗使用資料發生順序，缺實際報告可用時刻。校零、阻尼、管路沖洗及處置時序未人工判讀，不能推論即時預測能力或血流機制，也無法據此驗證腦缺氧。

## 來源及授權

- Welch JP, Ford PJ, Teplick RS, Rubsamen RM. The Massachusetts General Hospital-Marquette Foundation Hemodynamic and Electrocardiographic Database — Comprehensive collection of critical care waveforms. J Clinical Monitoring 7(1), 96–97 (1991).
- [MGH/MF Waveform Database 1.0.0](https://doi.org/10.13026/C26K5Q). PhysioNet, RRID:SCR_007345. 資料依 [Open Data Commons Attribution License 1.0](https://physionet.org/content/mghdb/view-license/1.0.0/) 使用。本庫另計算選取範圍與品質彙總，未重散布源波形。
- Pollard T et al. [PhysioNet as a global platform for biomedical research](https://doi.org/10.1038/s44360-026-00096-z). Nature Health (2026).
