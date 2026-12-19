# 有限的心血管紀錄，下一筆先核對哪一份？

**先列出想反駁的解釋，再看哪些既有紀錄能做這個比較。** 假設動脈壓波形和 PPG 對不上，顯示的 SpO₂ 也有變化。一份經核對的獨立壓力波形可以幫忙檢查導管失真與光學漏搏。它沒有直接量到動脈血氧，仍須保留 hypoxemia 的可能。

這個例子只用[合成的量測來源與品質標記](synthetic.json)，沒有病人數值、處置建議或診斷閾值。回溯審查由合格臨床人員負責。進行中的照護風險應交由合格臨床人員即時處理。

## 從 RootCause 讀取哪些資料？

1. 在既有 MCP 連線用 `resources/list` 核對資源。用 `resources/read` 讀 `clinical://protocols/cardiovascular-observation-review` 的[比較規則](../../config/protocols/cardiovascular_observation_review.yaml)。
2. 依 `domain_resource` 讀 `clinical://domains/cardiovascular-signal-integrity` 的[候選和文獻](../../config/domains/cardiovascular_signal_integrity.yaml)。每個問題以 `review` 和 `candidate` 指向原有的 `planned_tests`，沿用預期支持和反駁結果。文獻鍵可查回研究設計、PMID、查閱範圍和限制。
3. 宿主可照規則逐項比對，或將兩份 YAML 解析為物件，連同合成 JSON 物件傳入範例的 [`shortlist(protocol, domain, data)`](review.py)。這是本機唯讀範例函式。MCP 提供的是資源，沒有額外的工具、病例寫入或跨專案呼叫。

**哪些資料來自同一條量測路徑？**

```mermaid
flowchart TD
    A["動脈導管 A"] --> D["壓力、脈壓、波形推算值"]
    B["血氧探頭 A"] --> E["PPG、脈率、SpO₂"]
    D --> X["本次待核對事件"]
    E --> X
    X --> C["宿主核對原始量測與時鐘"]
    F["另一條壓力波形"] --> C
    P["比較規則"] --> C
    Q["領域手冊"] -->|預期支持與反駁| C
    C --> R["待查紀錄與仍缺資料"]
    R --> H["人工審查"]
```

`index` 表示原始事件，`records` 列出可供查證的紀錄。`roots` 是可追溯的原始採集識別碼，涵蓋所有上游訊號。重新匯出、版面改變或分成兩份報告，都不會使根來源改變。不同根來源仍可能受同一個病人狀態影響，不能據此當作統計獨立。

`verified` 只列有紀錄可證實的條件。本例預先給定標記，函式不會自行查驗裝置或來源。真實審查須保留原始片段、來源位置、時間精度、量測部位和設定。時鐘偏移、傳播延遲或平均窗未解時，不可把兩個峰當成同一搏。改變體位、負荷或用藥後才取得的資料，可能回答另一個問題。

## 如何選擇與停止？

先排除無法比較的紀錄，再對每份可用紀錄列出能檢查的問題。若另一份資料能檢查同一批問題及額外問題，先查後者。面對相同或彼此不能涵蓋的集合，全部保留。這是可用性篩選，沒有估計資訊增益、取得成本或臨床緊急程度。

```mermaid
flowchart TD
    A["先指定查證問題"] --> B{"原始事件可用且有來源？"}
    B -->|否| C["recover_index，保留未知"]
    B -->|是| D["逐筆查來源、時鐘、品質與情境"]
    D --> E{"有符合條件的比較紀錄？"}
    E -->|否| F["recover_comparator，列出缺口"]
    E -->|是| G{"移除嚴格子集後只剩一份？"}
    G -->|是| H["inspect_record，查看預期反證"]
    G -->|否| I["retain_alternatives，保留並列"]
    H --> J["維持初稿與競爭解釋"]
    I --> J
```

`next` 是接著可查閱的紀錄。`coverage` 列出各筆能檢查的問題，`gaps` 逐筆保留缺少的條件。`uncovered` 表示目前沒有任何合格紀錄可檢查的問題。即使清單是空的，仍要讀取實際結果、檢查矛盾，才能討論假說。`plans` 收錄預先寫好的正反結果與推論限制。

| 既有紀錄 | 能檢查的問題 | 仍需保留的限制 |
|---|---|---|
| 接線、貼片位置另有紀錄的重複 ECG | `cable_map`、`chest_landmarks` | 沒有組織化 P 波時不能使用相關提示。重貼後改善仍可能有並存病變。 |
| 獨立壓力波形 | `pressure_path`、`peripheral_pulse` | 導管校正和脈搏配對各有條件。袖帶平均值無法逐搏比對。 |
| 另一探頭的原始光學波形 | `peripheral_pulse` | 光強受局部灌流與接觸影響。 |
| 同步 LVOT Doppler | `forward_variation` | VTI 是速度積分。容積還需要截面和幾何資料。僅憑變化不能分辨負荷與收縮力。 |
| 獨立流量與器官趨勢 | `systemic_flow` | 全身流量保留時仍可能有局部灌流異常。 |
| 同期 arterial co-oximetry | `oxygenation` | 核對樣本來源、時間、氧氣暴露與飽和度定義。 |

## 合成案例

<!-- demo -->

已設定本機 hooks 後，以以下命令透過 `condensed` 設定的 MCP 資源回呼讀取兩份文件。這個[具名測例](../../tests/test_cardiovascular_observation_review.py)在暫存資料夾執行，不建立個案。

```sh
git hook run pre-commit -- --observation-review 2>&1
```

![本機讀取兩份資源後保留一條壓力複測紀錄，氧合問題仍未解](../../docs/screenshots/cardiovascular-observation-review.png)

`pressure_repeat` 可以檢查兩個問題。若獨立壓力和原導管一致，且導管動態反應合格，會削弱「只有導管問題」的解釋。若導管有可重現的失真，仍不能排除同時有血流改變。

`reexport` 與原始紀錄同源。`unmatched_probe` 缺少時鐘對齊，`after_change` 缺少可比的生理情境。`arterial_sample` 缺測，不能把氧合記為正常。若另有合格的 arterial co-oximetry，其問題集合與壓力波形不同，兩者會一併保留。若原始事件缺測，範例停止排序。

## 證據與交接界線

本範例依[既有領域手冊](../cardiovascular_signal_review/README.md)選用十筆 PubMed 紀錄，含一份更正。下列文獻支持提出問題。來源與時鐘的篩選程序是工程設計，未驗證診斷效能。

- [導程反接](https://pubmed.ncbi.nlm.nih.gov/37739313/)、[V1／V2 與 P 波](https://pubmed.ncbi.nlm.nih.gov/19242281/)、[胸前電極偏移](https://pubmed.ncbi.nlm.nih.gov/24142562/)。
- [動脈導管量測](https://pubmed.ncbi.nlm.nih.gov/32331527/)及[原文更正](https://pubmed.ncbi.nlm.nih.gov/32576244/)屬同一出版來源。
- [AF 的 RR 與 VTI](https://pubmed.ncbi.nlm.nih.gov/9874054/)、[負荷與收縮力](https://pubmed.ncbi.nlm.nih.gov/10525512/)、[區域灌流](https://pubmed.ncbi.nlm.nih.gov/30968023/)。
- [運動與灌流對脈搏血氧的影響](https://pubmed.ncbi.nlm.nih.gov/11749687/)、[低灌流時可能漏掉 hypoxemia](https://pubmed.ncbi.nlm.nih.gov/38109495/)。

若套用到已授權的去識別案件，沿用[病例交接規則](../../AGENTS.md)。資料不足維持 `PRELIMINARY` 和 `INSUFFICIENT_DATA`。新來源須由操作者建立完整替代 manifest 並重播，保留原案件。正式來源獨立性須經授權審查。`DISCRIMINATE` 不能替代必要的 `DISCONFIRM` 或 `RULE_OUT`。量測、推論和因果分開，不從模擬、單一相容機制或這些引文推算 LR 或病因。
