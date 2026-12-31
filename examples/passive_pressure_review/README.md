# 同一口氣，可以推到哪一步？

<!-- key-document -->

兩個人的身高、年齡、實重和氣道壓即使相同，肺和胸壁分擔的壓力仍可能不同。先看實際讀到什麼，再判斷哪些計算有輸入。這是一個唯讀的合成量測審閱範例。它只接受取得方式、時序與誤差規格，拒絕個人資料、讀值及療程。

**哪些資料屬於同一個量測來源？**

```mermaid
flowchart LR
    A["同一氣道感測器"] --> B["總 PEEP"]
    A --> C["平台壓"]
    A --> D["吸氣流結束前峰壓"]
    E["病人端流量計"] --> F["實測容積與流量"]
    G["獨立食道球囊"] --> H["同兩端點的壓差"]
    B --> I["同一次被動呼吸"]
    C --> I
    D --> I
    F --> I
    H --> J["檢查胸膜壓變化代表性"]
    I --> J
```

MCP `resources/read` 的 [`clinical://protocols/passive-pressure-review`](../../config/protocols/passive_pressure_review.yaml) 提供規則、競爭解釋及使用限制。[本機審閱器](review.py)透過同一資源讀取協定。只檢查能否把資料送去做有條件的代數比較，不計算病人壓力、不啟動個案、不建立因果關係、不給治療建議。

## 每一步各自需要什麼？

| 輸出 | 需要的額外前提 | 仍不能保證 |
| --- | --- | --- |
| `total_mechanics` | 無主動出力和漏氣，線性近似穩定，兩端已平衡的零流量停頓，同一病人端位置的總 PEEP、平台壓和實測潮氣量 | 機器設定 PEEP 可能漏掉內因性 PEEP。氣道關閉會妨礙平衡 |
| `constant_flow_resistance` | 基礎組通過，有同一吸氣窗恆流以及停止流動前對齊峰壓 | 下游管路和氣管內管阻力也算在內，無法單獨認定支氣管痙攣 |
| `lung_wall_partition` | 基礎組通過，另有同一對端點、獨立來源、校準且具代表性的食道壓差 | 只估計壓力改變。局部胸膜壓及絕對值仍不明 |
| `gas_transfer_identified` | 此處一律為否 | 壓力與體型不能代替區域通氣灌流、血氣、血流及氣體分配係數 |

**資料不足時何處停止？**

```mermaid
flowchart TD
    A["先檢查當時可得的量測"] --> B{"基礎組齊全嗎"}
    B -->|否| C["列出缺口，保留所有機制"]
    B -->|是| D["可比總力學"]
    D --> E["另查恆流和峰壓"]
    D --> F["另查食道壓"]
    E --> G["單獨記錄阻力前提"]
    F --> H["單獨記錄分配前提"]
    G --> I["仍為初步審閱"]
    H --> I
```

[合成封包](synthetic.json)的時鐘從本次量測起算，包含停頓起訖、可取得時刻和決策截止 `as_of_ms`。可取得時刻與截止相同可用，超過就留缺。`epoch` 指同一設定與姿勢，`breath` 指同一口氣，`port` 指實體量測位置。峰壓以瞬間記錄，食道壓差的起訖對應兩個停頓的末端。`roots` 列出上游訊號來源，`lineage_complete` 必須經宿主核對。共用氣道感測器允許相減，須保留共享誤差。另一路顯示不能冒充食道球囊。身分碼不同也無法證明誤差獨立。

`absolute_error` 使用該列單位。已知合成容積和流量才明列零誤差。空值保留未知，不能換成零。此處只檢查時序、來源與宣告前提，數值正負、誤差聯合界限和候選一致性需要另驗。未來讀值、不同體位、錯誤單位與模擬輸出均不能補量測。

## 核對唯讀結果

<!-- demo -->

```sh
f=examples/passive_pressure_review/synthetic.json
git hook run --to-stdin="$f" pre-commit -- --passive-review-stdin 2>&1 |
  jq '{reviewer_status,dependence_review}'
```

![合成封包的三個力學前提皆成立，仍有共用來源且不能確定氣體交換](../../docs/screenshots/passive-pressure.png)

`PRELIMINARY` 表示尚待審閱。`gaps.base` 會阻擋所有分支。其餘兩組缺口各自影響自己的前提。完整封包不等於個人的獨立證據，亦不可加入校準集。只要設定改變或有觀察不符，就重新檢查適用域。

## 查證依據

- [Respiratory mechanics in spontaneous and assisted ventilation](https://pubmed.ncbi.nlm.nih.gov/16277736/) 說明力學與量測原理。
- [The oesophageal balloon for respiratory monitoring](https://pubmed.ncbi.nlm.nih.gov/37197768/) 討論分隔力學、估算與實作限制。
- [嚴重肥胖研究](https://pubmed.ncbi.nlm.nih.gov/19910329/)及[手術氣腹研究](https://pubmed.ncbi.nlm.nih.gov/25213641/)支持保留不同負荷解釋。研究條件不同，不能用來指派個人參數。

## R23 同樣的額外肺水，改變分布能說明什麼？

合成實驗把兩區初始間質額外水固定在合計 60 mL、肺泡水固定在合計 30 mL。每區另保留 10 mL 基礎間質水，初始蛋白濃度 2 g/dL。血漿和間質合計 169.6 g 蛋白。固定反射係數 0.7，以同一精度每 0.125 秒計算一步，共 30 秒。這裡讀取的是模型內生的區域量，與上方病人端停頓量測分開審閱。

**哪兩個模擬結果共用相同假設？**

```mermaid
flowchart LR
    P["同一通氣協定與模型"] --> D["dependent 偏向依賴區"]
    P --> U["uniform 均分水量"]
    P --> F["fixedCompliance 固定乾順應性"]
    D --> M["一次配對敏感度比較"]
    U --> M
    F --> M
    R["另取量測的取得紀錄"] --> Q["區域、時間與來源審閱"]
    M --> Q
```

[合成輸入](ablation.json)的數值特別為契約測試編寫，未使用病人紀錄或模擬引擎的實測結果。要接 ClinicalRuleBench，宿主從同一版 R23 的 `runLungProfile` 兩次結果各取 `scenario`、`precision`、`seconds`、`stepSeconds`、`reflection`、`initialStores`、`summary`。將這兩份欄位分別填入 `baseline` 與 `contrast`。宿主另留程式版本和輸入摘要，確認通氣器、區域力學、壓力邊界及其餘參數一致後才填 `controls_matched=true`。工具無法從摘要反查未列出的設定。

- 基準 `dependent` 兩區的額外間質水為 6 與 54 mL，肺泡水為 3 與 27 mL。第二區為依賴區。
- 對照 `uniform` 兩區各有額外間質水 30 mL、肺泡水 15 mL。只改分布，初始間質蛋白量隨水調整以保持相同濃度。
- 另一種對照 `fixedCompliance` 保留基準分布，只把各區使用的順應性固定為乾值。這是改動模型內的關係，無法直接當作臨床介入。

**何時必須停止推論？**

```mermaid
flowchart TD
    P["合成兩臂"] --> A{"配對、時窗、存量與殘差合格？"}
    A -->|否| B["列出 design_gaps 並隱藏差值"]
    A -->|是| C["只報第六次吸氣的區域容積差"]
    R["參照取得紀錄"] --> S{"量測可用且未重用來源？"}
    S -->|否| G["列出 reference_gaps"]
    S -->|是| H["交人工審閱，獨立性仍待證"]
```

`model_roots` 與 `fit_roots` 須涵蓋所有上游來源，包括共同校準、轉換和擬合資料。各清單須沿用相同代碼。沒有擬合才傳空陣列，缺漏保留未知。沒有另取量測時省略 `reference`。參照必須涵蓋第六次吸氣 25,000 至 26,500 ms 的依賴區，且在截止前可得。即使標籤、時間及校準檢查通過，仍須核對量測方法、外部族群、對照條件和共同偏差。這份封包僅審查取得條件，不接收真實病人數值。

<!-- demo -->

```sh
f=examples/passive_pressure_review/ablation.json
git hook run --to-stdin="$f" pre-commit -- --lung-ablation-stdin 2>&1 |
  jq '{simulation_contrast,dependent_inspired_delta_ml,reference_metadata,reference_gaps,evidence_added}'
```

![合成配對可比較，但用擬合訊號重算的參照無法成為獨立證據](../../docs/screenshots/lung-ablation.png)

畫面中的 +30 mL 是範例依賴區兩臂的差值 160 − 130。全肺值卻由 450 降到 430 mL，顯示觀測部位會改變比較結果。參照與模擬及擬合共用訊號，又是未校準的重算值，因此不加入證據。即使配對可比較，胸壁、氣道阻力、肺泡招募及量測誤差仍是待核對的替代解釋。
