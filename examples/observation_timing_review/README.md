# 同一段延遲，哪一條時鐘值得再查？

兩種反應閾值和一個會隨速率改變的讀出延遲，可以畫出相同的去回曲線。多匯出一份相同訊號無法分開這兩種解釋。這個範例只審查合成台架上，做決定當時已知的通路規格。它不接收讀值或病歷。

**通路規格能回答什麼問題？**

```mermaid
flowchart LR
    A["同一設定下的讀出路徑"] --> B["登錄來源和截止時間"]
    C["量表、回憶或模型預測"] --> D["不同觀測，另列"]
    E["沿用同一時鐘的複本"] --> F["同源，另列"]
    B --> G["比較通路"]
    G --> D
    G --> F
    H["另一個有界誤差的時鐘"] --> G
    G --> I["可供預先設計的參照規格"]
```

用 MCP 的 `resources/list` 找到 `clinical://protocols/observation-timing-review`，再用 `resources/read` 讀取[適用範圍與限制](../../config/protocols/observation_timing_review.yaml)。[本機宿主](review.py)直接呼叫相同的唯讀資源處理器。它沒有建立個案或增加 MCP 工具。

## 重現四個來源的比較

<!-- demo -->

```sh
f=examples/observation_timing_review/synthetic.json
git hook run --to-stdin="$f" pre-commit -- --timing-review-stdin 2>&1 |
  jq '.dependence_review | {action,eligible,gaps}'
```

![合成來源 4 的誤差上限為 1000 毫秒，前 3 項保留排除理由](../../docs/screenshots/observation-timing-review.png)

[輸入](synthetic.json)中的 `path` 表示被檢查的通路，`epoch` 表示固定的設定時期。`roots` 要列出所有上游量測與時鐘，`lineage_complete` 由宿主負責查明。數字僅指範例中的位置，不放真實識別碼。各時間共用同一時間原點，以整數毫秒表示。`observed_ms` 是規格確認時間，`available_ms` 是宿主拿到規格的時間。`error_ms` 是日後讀值的絕對誤差界，與這兩個時間分開。

**一條合格通路能提供多少證據？**

```mermaid
flowchart TD
    A{"截止前已取得原始設定及其來源嗎"} -->|否| B["先補原始紀錄"]
    A -->|是| C{"同路徑、同期、異源、精度已知的參照有幾條"}
    C -->|零| D["保留歧義"]
    C -->|一| E["審查規格並預先登錄比較"]
    C -->|多條| F["保留全部，不自動合併"]
    E --> G["仍缺實際讀值及合格審查"]
    F --> G
```

第 1、3 項為分數和模型輸出，第 2 項即使宣告零誤差仍共用來源 2。第 4 項可供預先設計。若把它的 `available_ms` 延後 1 毫秒，本輪沒有可用的獨立參照。不同來源仍可能共用偏差或漏報來源。此結果只限方法檢查，`PRELIMINARY` 不變，不新增證據、不校正病人參數、不判定因果。
