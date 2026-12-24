# 指端血氧與定時尿量能支持哪一種比較？

`clinical://protocols/device-window-review` 是唯讀的 MCP 資源。[範例程式](review.py)讀取[協議](../../config/protocols/device_window_review.yaml)，沿用[量測時鐘](../observation_timing_review/review.py)的來源、時點與可用性檢查。僅收合成的來源中繼資料。`PRELIMINARY` 表示待人工覆核。這條路徑不寫入個案，不建立病因、模型校準資格或新證據。

## 為何報告已到，仍不能直接比較？

每個通道的 `path` 和 `epoch` 標示同一合成情境與設備設定時期。`roots` 列出上游的原始取得來源。同一份資料的拷貝或計算結果不能多算一筆。不同代碼也無法保證統計獨立。

```mermaid
flowchart LR
  A["指端脈搏與校準"] --> B["SpO₂ 顯示"]
  C["獨立動脈血樣"] --> D{"同一設定與有效時窗？"}
  B --> D
  D -->|是| E["可送人工覆核"]
  D -->|否| F["保留缺口"]
  H["缺訊號或校準不明"] --> F
```

先確認 `observed_ms ≤ available_ms ≤ as_of_ms`、來源完整、脈搏可讀且校準條件明確。`support_known` 與 `matches_effective_window` 必須另外檢查傳輸、儀器平滑、開機歷史及參考樣本時窗。兩個數字剛好在同一秒出現在螢幕上仍不足以配對。來源為模擬值或抄錄值時也不通過。遲到的資料不會回填過去的判斷。

## 尿袋收集了多久？

```mermaid
flowchart TD
  A["起訖時間、完整性、排空、混入液體"] --> B{"到截止時間已有完整紀錄？"}
  B -->|否| C["停止換算"]
  B -->|是| D["取得量測窗秒數"]
  D --> E{"體重來源另有紀錄？"}
  E -->|是| F["可覆核尿袋量換算"]
  E -->|否| C
  D --> G["另查管路留置量、通暢與延遲"]
```

`measurement_seconds` 只用兩次量測的時點相減。體重的取得來源、設定和時點另外核對。即使袋中量可換算，仍不能由此斷定同一段的腎臟排出量。請分開追查管路是否暢通、兩端留置量和灌洗紀錄。單靠空袋無法確認 anuria（無尿）。

## 讀回合成紀錄

<!-- demo -->

[範例輸入](synthetic.json)在第 35 秒讀袋，第 36 秒收到報告。體重來自另一筆紀錄，所以可交由人員覆核收集率換算。管路從前留存多少仍待查明。指端顯示可用，但其有效時窗尚未對齊動脈參考。

```bash
git hook run --to-stdin=examples/device_window_review/synthetic.json \
  pre-commit -- --device-review-stdin 2>&1 | jq '.dependence_review'
```

![本機來源審閱結果，顯示 35 秒的收集窗、待核對傳輸及指端量測配對停止原因](../../docs/screenshots/device.png)
