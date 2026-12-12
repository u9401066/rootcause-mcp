# RootCause MCP 的臨床證據責任

臨床證據、競爭假說與保守因果審查由本庫負責。維護者以 `clinical://contracts/case-input-manifest` 及 `clinical://contracts/case-analysis-report` 為契約。從既有服務取得的衍生數據先檢查出處、時間窗、適用族群與重複計數風險。

例如同一組觀察已用於計算量表，該分數不能再當獨立來源加權。量表分數不能直接填入 LR。非中性的 LR 需要病人證據與另列且已驗證的校準文獻。新來源出現時保留原始 manifest，依 [AGENTS.md](../AGENTS.md) 的替代 session 規則重播。數學證明、模擬預測和外部報告均不能越過指定審查者的最終覆核。

## 貝氏更新的可重用證明與缺口

[Hypothesis.bayesian_update](../src/rootcause_mcp/domain/entities/hypothesis.py#L482) 接收已選定方向、有限且在 (0, 100] 內的 LR。對反證使用小於 1 的 LR 一次。合成例中先驗 1/5、LR 為 1/4，先驗勝算 1/4 變成 1/16，後驗為 1/17。再次取倒數會錯算成 1/2。

* [odds_postProb 與 postProb_eq_oddsToProb](https://github.com/takashi-ogawa-md/diagnostic-tests-lean/blob/5a2b7c44af8c7f6a8a225870b996863957b6ce2a/DiagTest/Basic.lean#L160) 的實數前提是 0 ≤ π < 1、a ≥ 0、b > 0。令 π 為當前機率，a、b 為同一事件在有病與無病條件下的機率，套用 LR = a/b。π = 1 的程式分支、方向檢查、接近中性的容許值與浮點誤差須另驗。
* [odds_bothPos_of_indep](https://github.com/takashi-ogawa-md/diagnostic-tests-lean/blob/5a2b7c44af8c7f6a8a225870b996863957b6ce2a/DiagTest/Sequential.lean#L188) 要求兩個二元檢查在有病與無病兩層各自共變異數為零，且兩個假陽性機率皆正。無法確認時保留相依性缺口，查聯合 LR 或條件 LR，避免把量表和其原始欄位重複加權。

以上是固定版本的上游原始碼對照，未在本庫編譯。其結論不提供個案校準、獨立性或因果證據。測例見 [領域測試](../tests/test_medical_domain.py)。

## 相依與驗收

執行 `uv sync --locked --all-extras --all-groups`。以 `uv run --no-sync` 依序執行 `ruff check .`、`ruff format --check .`、`mypy src` 和 `pytest`。一般使用者無須安裝 causal extra。

- 本次鎖定 MCP 2.3.0、Starlette 1.10.0、Pydantic 2.14.4、pytest 9.2.0 和 mypy 2.4.1。保留 Ruff 0.14.14，另案處理新版對字串列舉和公開方法參數的檢查，以免改變序列化及呼叫方式。
- Python 3.12 的 DoWhy 0.14 要求 SciPy ≤ 1.15.3，該版又要求 NumPy < 2.5。選配分析環境鎖定 SciPy 1.15.3、NumPy 2.4.6。Python 3.13 有不同的相依條件，依 `uv.lock` 的平台標記安裝。請勿直接複製推導環境的鎖檔。

## 先判斷要回答的問題

| 問題 | 維護者 | 可以採用的產物 |
| --- | --- | --- |
| 病例有哪些證據、反證和替代解釋？ | RootCause MCP | 來源、時間軸、鑑別診斷、因果審查與人工覆核狀態 |
| 已發表的指定版本量表如何計分？ | MedicalCalc MCP | 計算器 ID、輸入單位、分數、限制與出處 |
| 給定方程與假設，結論是否唯一？ | NSForge | 可重播的式子、量綱檢查、界限或反例 |
| 指定假設下的數學命題有沒有證明？ | Lean 形式驗證專案 | 具名定理、完整前提、版本及檢查結果 |
| 參數可否從含噪觀測還原？耦合後如何演化？ | 生理模擬專案 | 固定協定下的軌跡、誤差及可重現性紀錄 |

只需要一種產物時，直接使用該專案。由宿主 Agent 按需選擇入口，各專案可獨立安裝、測試和發版。勿在套件中匯入相鄰 checkout、共用虛擬環境或讀取對方資料庫。跨專案引用時，保留產物版本或 commit、輸入定義與單位、適用前提、結果、限制及可重驗的位置。缺少來源或工具時標為未驗證。這是交接清單，無須新增服務或修改既有 API。

公開範例只使用合成或可授權公開的資料。跨程序只傳必要且已獲授權的欄位，禁止轉送病歷原文、識別碼或憑證。
