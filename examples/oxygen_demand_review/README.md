# 增重之後，怎樣的資料能支持需氧改變？

<!-- key-document -->

這個審閱器只收**合成來源的欄位、時序和來源代碼**。它從 `clinical://protocols/oxygen-demand-review` 讀取[規則](../../config/protocols/oxygen_demand_review.yaml)。不讀取實際生理值，不建立個案或授權訓練。`PRELIMINARY` 代表需要人工核對。

```mermaid
flowchart TD
    V["同窗 VO₂ 與 VCO₂ 均值"] --> S{"同基準、穩態且無漏氣？"}
    S -->|是| E["能量換算的量測條件"]
    S -->|否| G["缺乏可比時窗"]
    E --> Q{"獨立確認供氧充足？"}
    Q -->|否| C["需求可能只剩下界"]
    Q -->|是| D["條件式需求比較"]
```

每個時間段的 `mean_vo2_stpd` 與 `mean_vco2_stpd` 指同窗的 mL STPD/min 平均值。需有相同的起迄時間、已到達的報告及明確的穩態和氣體庫存條件。兩段依時間排序且不可重疊。共用分析儀可支援配對算術，但要保留共用偏差。獨立供應判讀須對應相同測量窗，來源不能回到任一氣體通道。真實儀器的校準、相關噪音和病人可比性不在這個合成契約內。

```mermaid
flowchart LR
    H["能量改變的時段"] --> U["比較邊界"]
    M["秤重差 kg"] --> U
    W["獨立的額外水量差 kg"] --> U
    I["輸液總量或衍生值"] --> N["無法當作額外水量觀察"]
    U --> F{"兩端相同且來源分開？"}
    F -->|是| R["交由 CRB 檢查可能組成"]
    F -->|否| A["保留多種解釋"]
```

`weight` 與 `water` 比較基準窗起點到第二窗終點。`roots` 應列出所有上游來源代碼，轉抄或重算不會增加獨立資料。`as_of_ms` 以後才可見的通道等同缺值。`independent_not_limited` 是外部提供的條件，這個程序沒有計算氧供應是否足夠。累計未滿足需求屬於模型衍生值，不能當成另一個實測終點。

## 重現合成審閱

<!-- demo -->

從 repo 根目錄讀入[兩個合成時間窗](synthetic.json)。

```sh
git hook run --to-stdin=examples/oxygen_demand_review/synthetic.json \
  pre-commit -- --oxygen-review-stdin 2>&1 | jq '.dependence_review'
```

![來源審閱顯示可比較條件及未能識別器官率、訓練與因果的限制](../../docs/screenshots/oxygen.png)

範例中的 `mass_energy_water_design` 成立，表示具備進一步核對設計所需的欄位。把 `after.supply.basis` 換成 `supply_limited`，能量算術仍可比較，`conditional_demand_comparison` 會關閉。把 `water.basis` 換成 `recorded_intake`，水量獨立性會關閉。即使條件全部通過，審閱器也不宣稱已識別器官代謝率、量得氧缺口或確立臨床因果。
