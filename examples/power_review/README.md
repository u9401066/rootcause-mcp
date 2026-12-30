# R15　壓差和流量可以配對，功率可以當獨立驗證嗎？

<!-- key-document -->
<!-- demo -->

`clinical://protocols/power-review` 提供唯讀審查規則。研究入口只接受 [合成資料](synthetic.json)，不建立病例，不代替 MedicalCalc 計算功率。此例未採用 [MGH/MF 動脈壓外驗](../external_pressure/README.md)的個人資料。單有壓力無法驗證流量配對。

**要先確認哪些輸入？**

```mermaid
flowchart LR
    P["壓差 mmHg"] --> T["核對共同時間與位置"]
    Q["流量 L/min"] --> T
    T --> B{"已宣告同步且各段固定？"}
    B -->|是| A["pairing 檢查通過"]
    B -->|只有整窗平均| G["不能還原共變異"]
    A --> R["另查功率參照"]
```

`pressure_edges_s`、`flow_edges_s` 是秒數邊界，`delta_pressure_mmhg`、`flow_l_min` 各對應每段的有號值。每一欄的時鐘須嚴格遞增，邊界完全一致。相同量測位置、正方向與區段內固定是 `basis` 的輸入聲明，工具無法直接驗證儀器。若只有整窗平均，請設 `basis` 為 `window_means`。同樣的平均值可以來自同相或反相波形，不能由兩個平均數決定功率。

**資料可計算後，為何仍會停止？**

```mermaid
flowchart TD
    A["核對可用時間和來源群"] --> B{"參照共用原始來源？"}
    B -->|是| C["shared_source"]
    B -->|未見重疊| D{"來源已完整、量測窗一致？"}
    D -->|否| E["缺件或不相容"]
    D -->|是| F["reviewable，仍需人工審查"]
```

- 各欄 `*_available_s` 要落在該欄最後一段結束與 `as_of_s` 之間。缺流量或尚未取得的數值保留缺件，不能填零。
- `*_roots` 是案例內的原始來源群代號。來源相交足以擋下獨立驗證。只做換算、重新命名或模型輸出不能當作獨立量測。`lineage_complete` 不明時保留缺件。
- `pairing` 可為 `ready`、`incomplete`、`incompatible`。另列 `reference` 的來源重疊、缺件、不相容或待覆核。即使 `reviewable`，仍須檢查標定、時滯、選擇偏差與共同病理。工具不建立統計獨立、臨床因果或校準資格。

## 同源的合成示範

在倉庫根目錄執行下列本機選測。畫面擷取了回傳資料中的五個欄位。第二項 `shared_source` 指出參照使用相同的原始通道，因此不能當作新的獨立觀察。

```sh
git hook run --to-stdin=examples/power_review/synthetic.json \
  pre-commit -- --power-review-stdin 2>&1 |
  jq '{pairing,reference,gaps,clinical_validation,reviewer_required}'
```

![合成查核顯示可配對，但兩組來源重疊](../../docs/screenshots/power-review.png)
