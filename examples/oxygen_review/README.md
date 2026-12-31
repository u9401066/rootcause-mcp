# 氧合與循環不一致時，哪些變化仍待查證？

<!-- key-document -->

`clinical://protocols/oxygen-review` 是唯讀審查規則。此處的 Python 研究入口只接受合成配對摘要。不建立病例、證據或診斷，不使用病人資料，也不新增 MCP 工具。

## 哪些來源可以和預測比對？

```mermaid
flowchart LR
    A["兩個時點的合成量測"] --> B["來源群、樣本和時鐘審查"]
    C["模型預測或重算"] --> D["保留為缺口"]
    B -->|曾用於擬合| D
    B -->|已配對| E["審查變化方向和區域對照"]
    E --> F["交由人工判讀"]
```

`scope` 必須是 `synthetic`。`observations` 的每個欄位含 `baseline_value`、`value`、正的 `resolution`、`baseline_at_s`、`at_s`、兩筆都可見的 `available_s`、所有原始來源群的 `roots` 和 `kind`。配對必須共用已校正延遲的兩個時點，並在 `as_of_s` 前或當時取得。缺值保留。差值絕對值不超過指定解析度稱為持平。

呼叫端以 `lineage_complete` 和 `fit_roots` 聲明已追溯來源及列出所有擬合輸入。只用 `measured` 標記合成量測。`prediction`、`recomputed`、`unknown` 以及擬合同源輸入皆無法充當獨立參照。模式內兩欄來源重疊時停止，惟同一指夾的 PI 和 SpO₂ 只算一條量測通路。即使識別碼不同，也無法證明統計獨立。

| 研究模式 | 要共同觀察到的變化 |
| --- | --- |
| `low_flow` | `flow_l_min` 降，`arterial_ml_dl` 持平 |
| `hypoventilation` | `ventilation_l_min` 降，`paco2_mmhg` 升，`sao2_pct` 降，`fio2_fraction` 持平 |
| `shunt` | `lung_water_ml` 升，`arterial_ml_dl` 降，`venous_ml_dl`、`capillary_ml_dl` 和 `fio2_fraction` 持平 |
| `sensor` | `spo2_pct` 與 `pi_pct` 同降，`sao2_pct` 持平 |

氧含量皆用 mL O₂/dL，血流及肺泡通氣量用 L/min，FiO₂ 用分數。動脈含量須介於混合靜脈和肺毛細管末端之間，兩端差須超過各自解析度之和。高肺水與上述變化同時發生仍有其他解釋。兩股流量的質量平衡可另交 MedicalCalc 檢查，不能把重算值列入獨立證據。

## 下一筆要補哪一個欄位？

```mermaid
flowchart TD
    A["逐模式查核"] --> B{"量測是否完整且相容"}
    B -->|是| C["呈現或未呈現預設模式"]
    B -->|否| D["unresolved 保留缺件"]
    D --> E["計算各缺件涉及的模式數"]
    E --> F["列出並列欄位與優先順序"]
    C --> G["保留低 V／Q 與分流等解釋"]
```

`pattern_present` 和 `pattern_absent` 只檢查表列的聯合變化，模式可並存，未呈現也不能排除一個病因。`next_observation` 依涉及最多未解模式的缺件排序，同分依欄位定義順序返回首項，`tied_observations` 保留並列。完整時返回空值。這個次序未估計取得成本、期望資訊增益或臨床效益。

## 合成配對的本機回讀

<!-- demo -->

在本庫根目錄使用[合成樣本](synthetic.json)執行下列命令。程式先讀取 MCP protocol，再審查預先設定的變化方向。

```sh
git hook run --to-stdin=examples/oxygen_review/synthetic.json pre-commit -- --oxygen-mechanism-stdin 2>&1 |
  jq '{statuses: .hypotheses|map_values(.status),gaps,tied_observations,clinical_validation}'
```

![低血流變化可審查，另外三個模式缺少獨立量測](../../docs/screenshots/oxygen-review.png)

指夾讀值和肺水來自同一模型，均未納入量測。動脈飽和度和吸入氧比例各涉及兩個待辨模式，並列為可補資料。

## R22　區域低 V/Q 與旁路能否分開？

相同動脈氧含量可由不同分流與交換能力產生。將同一氧含量代回分流公式，再把反解當第二筆證據，會造成循環驗證。保留 `unresolved_alternatives` 中的 `low_vq` 和 `bypass`，即使量測變化符合其中一種模式。這兩種情形可並存，其他機制也未排除。

- 在 `observations` 加入 `va_q_ratio`（區域肺泡通氣與血流的比值，0 至 1000）或 `bypass_fraction`（該窗血流實際旁路比例，0 至 1）可啟用 `hypotheses.regional`。不可以有效分流反解代替實際旁路。V/Q 需同一區域、相同完整呼吸窗且有可辨的血流，無血流或只有瞬時吸氣量時保留缺值。
- 除上述兩項以外，對照還需已對齊的動脈與混合靜脈氧含量及 FiO₂。若缺少可獨立審查的資料，回 `unresolved`。FiO₂、混合靜脈氧含量持平且動脈氧含量下降才列 `paired_changes`，其餘回 `contrast_not_matched`。`patterns` 分列區域 V/Q 下降和旁路增加的方向，沒有臨床閾值或因果認定。
- 有樣本識別碼時，用合成代號配對提供 `baseline_sample_id` 和 `sample_id`。同一樣本重複登記為時間變化會回 `repeated_sample`。不同欄位即使重新命名來源，只要樣本重複，仍保留 `shared_source`。`shared_source_groups` 合併相連來源，只列欄名。若識別碼缺漏，仍受已宣告來源審查的限制。程式無法在代號也被更換時還原來源。

### 同一樣本改名的實際回讀

<!-- demo -->

[合成輸入](regional.json)把同一樣本登記為兩種不同血液來源，另用同一模擬推得 V/Q 和旁路比例。下列本機命令讀取 MCP 規則並列出缺口。

```sh
git hook run --to-stdin=examples/oxygen_review/regional.json pre-commit -- --oxygen-mechanism-stdin 2>&1 |
  jq '{regional: .hypotheses.regional.status, shared_source_groups, unresolved_alternatives, evidence_added}'
```

![同一樣本重複和同一模型推算都不能獨立驗證分流](../../docs/screenshots/oxygen-regional.png)

兩組同源欄位均保留，區域對照仍待補證。沒有建立任何個案證據。

## R24　切斷一條回饋後，輸出差代表什麼？

同一個模擬器的兩次運算只能回答「在這套假設下，打開這個回饋有多少差別」。兩次運算共用一個模型來源，無法驗證病人因果關係。這個檢查也無法確認是否還有其他機制，或介入前後是否存在相同的量測偏差。

如何先確認兩次模擬可以配對？

```mermaid
flowchart LR
    A["stress 基準"] --> C{"時鐘、起始值、外部排程與精度皆相同？"}
    B["單項關閉的對照"] --> C
    C -->|否| D["blocked，不輸出差值"]
    C -->|是| E{"只改指定開關？"}
    E -->|否| D
    E -->|是| F["逐時點計算對照減基準"]
    F --> G["單一來源，缺獨立參照"]
```

使用 `--feedback-stdin`，頂層 `scope` 限 `synthetic`，`reference` 必須是 `null`。`baseline` 的 `scenario` 為 `stress` 且三個旗標均開啟。`contrast` 按表中名稱只關閉對應的一項。兩臂的 `precision` 必須相同。呼叫端將相同格式的起始狀態、外源排程及未受測開關，分別產生 `initialSha256` 與 `protocolSha256`。後者須涵蓋三項受測開關以外的所有控制。審查只比對宣告的摘要，無法從這些欄位驗證原始資料、程式版本或每一步的控制。

| 對照 | 關閉的旗標 | 保留的上游讀值 |
| --- | --- | --- |
| `noMetabolic` | `metabolic` | 周邊氧債 `debtMl`，mL O₂ 當量 |
| `noBrainSignal` | `brainSignal` | 腦氧缺口 `brainDeficitMlMin`，mL O₂/min |
| `noClearance` | `clearance` | 全血濃度 `wholeUgMl`，μg/mL，僅代表暴露 |

`samples` 必須使用相同的升序唯一時點，對齊 0.25 秒步長，包含第 140 秒和第 300 秒。`seconds` 標示步末。`mapMmHg`、`outputLMin` 與 `wholeUgMl` 對應最後一步起始的壓力、心輸出量和濃度，氧債與腦氧缺口則在該步結算。差值按相同欄位、相同時點配對，不能把氧債或腦氧缺口當成本步心輸出量的即時原因。

### 如何看出刺激訊號已消退？

以下[手工合成樣本](feedback.json)只用來示範資料審查。`driver_seen` 在任一基準採樣點有正值時為真。若全為零，仍不能推論取樣之間沒有活動。設計不符則回傳 `null` 及 `design_gaps`。即使設計相符，也沒有病例、校準或獨立證據寫入。後續仍需獨立的量測來源與人工審查。

```bash
git hook run --to-stdin=examples/oxygen_review/feedback.json pre-commit -- --feedback-stdin 2>&1 |
  jq '{contrast,simulation_contrast,driver,driver_seen,driver_series:[.samples[].baseline_driver],
       output_delta_l_min,reference_gaps,evidence_added}'
```

![基準腦氧缺口由 3 回到 0，末點心輸出差為負且仍缺獨立參照](../../docs/screenshots/feedback-review.png)
