# Deep RCA Framework v2.0 - 架構設計文件

> **設計原則**：從「小學生等級的因果分析」升級為「專業級系統性根因分析」

## 架構與流程

**事件原因的分層**

```mermaid
flowchart LR
    N1["原始事件"] --> N2["魚骨分類"]
    N2 --> N3["逐層追問"]
    N3 --> N4["根因候選"] --> N5["證據連結"]
```

**根因候選如何受審**

```mermaid
flowchart LR
    N1["建立時間線"] --> N2["提出原因"] --> N3["逐層檢查證據"] --> N4["比對系統因素"] --> N5["人工覆核"]
```

## 目錄

1. [問題診斷：目前系統的不足](#1-問題診斷)
2. [設計目標：深度 RCA 的核心特徵](#2-設計目標)
3. [五層分析架構](#3-五層分析架構)
4. [新增工具規格](#4-新增工具規格)
5. [整合現有工具](#5-整合現有工具)
6. [實作優先順序](#6-實作優先順序)
7. [DDD 模組設計](#7-ddd-模組設計)

---

## 1. 問題診斷

### 1.1 目前系統的限制

| 問題 | 說明 | 影響 |
|------|------|------|
| **淺層分析** | 5-Why 只做單線推導，缺乏多角度驗證 | 容易產生偏誤，只看到冰山一角 |
| **缺乏文獻支持** | 沒有 RAG 整合，無法引用相關研究 | 分析缺乏科學依據，說服力不足 |
| **單一模型** | 只有 5-Why + Fishbone，缺乏系統性思維 | 無法識別系統性漏洞 |
| **無驗證機制** | 識別的根因沒有三角驗證 | 可能誤判或遺漏真正根因 |
| **缺乏行動指引** | 只分析原因，不提供防護措施建議 | 分析完不知道下一步怎麼做 |

### 1.2 專業 RCA 應有的能力

根據 TJC (The Joint Commission)、AHRQ、WHO 的 RCA 指引，專業分析應包含：

- **多方法論整合**：Swiss Cheese, Bowtie, Systems Thinking
- **文獻基礎**：引用相關案例研究和最佳實踐
- **證據三角驗證**：多來源交叉驗證
- **系統性防護建議**：Barrier Analysis, Leverage Points

---

## 2. 設計目標

### 2.1 核心願景

```
[目前] 基本因果鏈 (5-Why) + 分類 (Fishbone/HFACS)
           ↓
           ↓ 升級
           ↓
[目標] 多層次系統分析 + 文獻輔助 + 驗證機制 + 行動建議
```

### 2.2 成功標準

| 指標 | 基本版 (v1) | 深度版 (v2) |
|------|-------------|-------------|
| 分析深度 | 單線 5-Why | 多角度 + 文獻佐證 |
| 驗證強度 | 人工判斷 | 三角驗證 + 因果測試 |
| 模型整合 | Fishbone only | Swiss Cheese + Bowtie |
| 文獻支持 | 無 | PubMed RAG 整合 |
| 輸出品質 | 原因列表 | 完整報告 + 行動計畫 |

---

## 3. 五層分析架構

```
┌─────────────────────────────────────────────────────────────────┐
│                    Layer 5: SYNTHESIS                           │
│   ┌─────────────┐ ┌─────────────┐ ┌─────────────┐              │
│   │ Barrier     │ │ Action      │ │ Report      │              │
│   │ Analysis    │ │ Priorities  │ │ Generation  │              │
│   └─────────────┘ └─────────────┘ └─────────────┘              │
├─────────────────────────────────────────────────────────────────┤
│                    Layer 4: VALIDATION                          │
│   ┌─────────────┐ ┌─────────────┐ ┌─────────────┐              │
│   │ Evidence    │ │ Counterfact │ │ Expert      │              │
│   │ Triangulate │ │ Testing     │ │ Consensus   │              │
│   └─────────────┘ └─────────────┘ └─────────────┘              │
├─────────────────────────────────────────────────────────────────┤
│                    Layer 3: MULTI-MODEL ANALYSIS                │
│   ┌─────────────┐ ┌─────────────┐ ┌─────────────┐              │
│   │ Swiss       │ │ Bowtie      │ │ Systems     │              │
│   │ Cheese      │ │ Analysis    │ │ Dynamics    │              │
│   └─────────────┘ └─────────────┘ └─────────────┘              │
├─────────────────────────────────────────────────────────────────┤
│                    Layer 2: KNOWLEDGE ENRICHMENT                │
│   ┌─────────────┐ ┌─────────────┐ ┌─────────────┐              │
│   │ PubMed      │ │ Case        │ │ Best        │              │
│   │ RAG Search  │ │ Matching    │ │ Practice DB │              │
│   └─────────────┘ └─────────────┘ └─────────────┘              │
├─────────────────────────────────────────────────────────────────┤
│                    Layer 1: EVIDENCE GATHERING [已完成]          │
│   ┌─────────────┐ ┌─────────────┐ ┌─────────────┐              │
│   │ 5-Why       │ │ Fishbone    │ │ HFACS       │              │
│   │ Analysis    │ │ 6M Diagram  │ │ Classify    │              │
│   └─────────────┘ └─────────────┘ └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
```

### 3.1 Layer 1: Evidence Gathering (✅ 已完成)

**目的**：收集和結構化原始證據

| 工具 | 狀態 | 功能 |
|------|------|------|
| `rc_ask_why` | ✅ | 5-Why 深度分析 |
| `rc_init_fishbone` | ✅ | 魚骨圖初始化 |
| `rc_add_cause` | ✅ | 新增原因到分類 |
| `rc_suggest_hfacs` | ✅ | HFACS 分類建議 |
| `rc_verify_causation` | ✅ | 因果關係驗證 |

---

### 3.2 Layer 2: Knowledge Enrichment (⏳ 規劃中)

**目的**：用文獻和案例庫豐富分析

#### 3.2.1 PubMed RAG 整合

```python
# 新工具：rc_enrich_with_literature
def rc_enrich_with_literature(
    session_id: str,
    cause_id: str,           # 要豐富的原因 ID
    search_strategy: str = "auto"  # auto, mesh_terms, free_text
) -> LiteratureEnrichment:
    """
    對單一原因進行文獻搜尋，返回：
    - 相關 PubMed 文章 (top 5)
    - 類似案例研究
    - 建議的 MeSH 術語
    - 引用摘要
    """
```

**整合點**：

```
[rc_ask_why] → 新增一個 Why 答案
       ↓
[rc_enrich_with_literature] → 自動搜尋 PubMed
       ↓
返回相關文獻，自動附加到 WhyNode.evidence
```

#### 3.2.2 案例匹配引擎

```python
# 新工具：rc_match_similar_cases
def rc_match_similar_cases(
    session_id: str,
    top_k: int = 5
) -> list[SimilarCase]:
    """
    根據當前分析，從內部案例庫找相似案例
    - 基於 HFACS 分類相似度
    - 基於關鍵字匹配
    - 返回歷史案例的處理方式和結果
    """
```

#### 3.2.3 最佳實踐資料庫

```yaml
# config/best_practices/critical_results.yaml
category: Critical Test Result Management
source: TJC NPSG.02.03.01
practices:
  - id: CTR-001
    title: "Closed-loop Communication for Critical Results"
    description: "..."
    barriers:
      - Hard stop in EHR requiring acknowledgment
      - Time-based escalation protocol
      - Secondary notification to department head
    references:
      - pmid: "28123456"
      - pmid: "29234567"
```

---

### 3.3 Layer 3: Multi-Model Analysis (⏳ 規劃中)

**目的**：用多種分析模型交叉驗證

#### 3.3.1 Swiss Cheese Model

```
事件發生
   │
   ▼
┌──────────────────────────────────────────────────┐
│ 組織因素                                          │
│ ○───○───○───●───○───○───○    ← 孔洞 = 部門本位文化│
└──────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────┐
│ 監督因素                                          │
│ ○───●───○───○───○───○───○    ← 孔洞 = 缺乏追蹤機制│
└──────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────┐
│ 前置條件                                          │
│ ○───○───○───○───●───○───○    ← 孔洞 = 紙本流程   │
└──────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────┐
│ 不安全行為                                        │
│ ○───○───●───○───○───○───○    ← 孔洞 = 醫師早退  │
└──────────────────────────────────────────────────┘
   │
   ▼
不良事件：病患延誤診斷 44 天
```

```python
# 新工具：rc_build_swiss_cheese
def rc_build_swiss_cheese(session_id: str) -> SwissCheeseModel:
    """
    從 Fishbone/5-Why 自動建構 Swiss Cheese 模型
    
    輸出：
    - 四層防護 (Organizational → Supervision → Preconditions → Unsafe Acts)
    - 每層的孔洞 (對應已識別的原因)
    - 孔洞對齊軌跡 (事件穿透路徑)
    - 防護建議 (填補每層孔洞的措施)
    """
```

#### 3.3.2 Bowtie Analysis

```
                        頂層事件
                     ┌───────────┐
                     │ 延誤診斷  │
                     └─────┬─────┘
                           │
    ┌──────────────────────┼──────────────────────┐
    │                      │                      │
威脅 (Threats)             │              後果 (Consequences)
    │                      │                      │
┌───┴───┐              ┌───┴───┐              ┌───┴───┐
│醫師疏忽│              │ 報告  │              │病情惡化│
└───────┘              │ 未傳達│              └───────┘
    ↑                  └───────┘                  ↑
    │                                             │
預防屏障                                      減緩屏障
 (Barriers)                                  (Barriers)
    │                                             │
┌───┴───┐                                    ┌───┴───┐
│自動提醒│                                    │快速追蹤│
└───────┘                                    └───────┘
```

```python
# 新工具：rc_build_bowtie
def rc_build_bowtie(
    session_id: str,
    top_event: str = "auto"  # 自動從問題描述提取
) -> BowtieModel:
    """
    建構 Bowtie 分析圖
    
    輸出：
    - 頂層事件 (Hazard/Top Event)
    - 左側威脅 + 預防屏障
    - 右側後果 + 減緩屏障
    - 屏障強度評估
    - 屏障缺口識別
    """
```

#### 3.3.3 系統動力學視角

```python
# 新工具：rc_analyze_feedback_loops
def rc_analyze_feedback_loops(session_id: str) -> SystemDynamicsAnalysis:
    """
    識別系統中的正向/負向回饋迴路
    
    範例輸出：
    負向迴路 (惡性循環):
    醫師忙碌 → 跳過審閱 → 問題累積 → 更忙碌
    
    正向迴路 (良性循環):
    系統提醒 → 及時處理 → 減少緊急事件 → 有時間仔細審閱
    """
```

---

### 3.4 Layer 4: Validation (⏳ 規劃中)

**目的**：驗證分析結論的可信度

#### 3.4.1 證據三角驗證

```python
# 新工具：rc_triangulate_evidence
def rc_triangulate_evidence(
    session_id: str,
    root_cause_id: str
) -> TriangulationResult:
    """
    對識別的根因進行三角驗證
    
    驗證來源：
    1. 文件證據 (紀錄、政策、流程文件)
    2. 人員證詞 (從 5-Why 訪談內容)
    3. 系統數據 (時間戳記、系統日誌)
    4. 文獻支持 (PubMed 相關研究)
    
    輸出：
    - 證據收斂度分數 (0-100)
    - 各來源支持程度
    - 矛盾或缺失識別
    - 建議補充的證據
    """
```

#### 3.4.2 反事實測試 (✅ 已有基礎版)

加強版：

```python
# 增強：rc_verify_causation
def rc_verify_causation(
    session_id: str,
    cause: CauseEvent,
    effect: EffectEvent,
    verification_level: str = "comprehensive"
) -> EnhancedVerificationResult:
    """
    增強版因果驗證
    
    新增測試：
    - 機制合理性測試 (是否有合理的因果機制)
    - 劑量反應測試 (原因強度與結果嚴重度是否相關)
    - 排除替代解釋 (是否有其他可能原因)
    - 文獻一致性 (是否與已知研究一致)
    """
```

#### 3.4.3 專家共識機制

```python
# 新工具：rc_expert_review
def rc_expert_review(
    session_id: str,
    reviewers: list[str] = ["medical", "safety", "quality"]
) -> ExpertReviewResult:
    """
    模擬多專家審查觀點
    
    輸出：
    - 各專家角度的觀察
    - 共識區域 (一致同意的根因)
    - 爭議區域 (需進一步討論)
    - 建議的額外調查
    """
```

---

### 3.5 Layer 5: Synthesis (⏳ 規劃中)

**目的**：產出可行動的結論和報告

#### 3.5.1 屏障分析

```python
# 新工具：rc_barrier_analysis
def rc_barrier_analysis(session_id: str) -> BarrierAnalysis:
    """
    對每個識別的根因，建議具體的防護屏障
    
    屏障類型：
    - Physical: 物理/設備層面
    - Administrative: 行政/流程層面  
    - Educational: 教育/培訓層面
    - Technological: 資訊系統層面
    
    輸出：
    - 每個根因的推薦屏障 (按優先度排序)
    - 屏障實施難度評估
    - 預期效果估計
    - 參考最佳實踐
    """
```

#### 3.5.2 行動優先矩陣

```python
# 新工具：rc_prioritize_actions
def rc_prioritize_actions(session_id: str) -> ActionPriorityMatrix:
    """
    使用影響-努力矩陣排序行動項目
    
    輸出：
    ┌─────────────────────────────┐
    │ 高影響/低努力 (Quick Wins) │ 高影響/高努力 (Major Projects)│
    │ ✅ 立即執行                 │ 📋 規劃後執行                  │
    ├─────────────────────────────┤
    │ 低影響/低努力 (Fill-ins)   │ 低影響/高努力 (避免)          │
    │ 🔄 閒暇時執行               │ ❌ 暫不執行                   │
    └─────────────────────────────┘
    """
```

#### 3.5.3 RCA 報告生成

```python
# 新工具：rc_generate_report
def rc_generate_report(
    session_id: str,
    format: str = "markdown",  # markdown, html, pdf, pptx
    template: str = "tjc"       # tjc, ahrq, who, custom
) -> RCAReport:
    """
    生成專業 RCA 報告
    
    包含：
    1. 執行摘要 (1 頁)
    2. 事件時間線
    3. 分析方法說明
    4. 視覺化圖表 (Fishbone, Why Tree, Swiss Cheese)
    5. 根因識別與驗證
    6. 文獻引用
    7. 建議行動計畫
    8. 追蹤指標
    
    參考模板：TJC Framework for RCA
    """
```

---

## 4. 新增工具規格

### 4.1 工具總覽

| Layer | 工具名稱 | 優先度 | 複雜度 | 依賴 |
|-------|----------|--------|--------|------|
| L2 | `rc_enrich_with_literature` | P0 | 中 | PubMed MCP |
| L2 | `rc_match_similar_cases` | P1 | 高 | 案例庫 |
| L3 | `rc_build_swiss_cheese` | P0 | 中 | Fishbone |
| L3 | `rc_build_bowtie` | P1 | 中 | Fishbone |
| L3 | `rc_analyze_feedback_loops` | P2 | 高 | 5-Why |
| L4 | `rc_triangulate_evidence` | P0 | 中 | 5-Why |
| L4 | `rc_expert_review` | P2 | 高 | All |
| L5 | `rc_barrier_analysis` | P0 | 中 | Swiss Cheese |
| L5 | `rc_prioritize_actions` | P1 | 低 | Barrier |
| L5 | `rc_generate_report` | P0 | 高 | All |

### 4.2 P0 工具詳細規格

#### 4.2.1 `rc_enrich_with_literature`

**輸入**:
```typescript
interface EnrichLiteratureInput {
  session_id: string;
  cause_id?: string;        // 特定原因，或 null = 全部原因
  search_depth: "shallow" | "deep";  // shallow=3篇, deep=10篇
}
```

**輸出**:
```typescript
interface LiteratureEnrichment {
  cause_id: string;
  search_query: string;
  articles: PubMedArticle[];
  key_findings: string[];
  mesh_terms: string[];
  relevance_score: number;  // 0-1
}
```

**整合流程**:
```
User: "為什麼 Critical Finding 沒有被追蹤？"
           ↓
[rc_ask_why] → 新增 WhyNode
           ↓
[rc_enrich_with_literature] → 搜尋 "critical finding communication failure"
           ↓
返回 5 篇相關文章 + 自動附加到 WhyNode.evidence
           ↓
顯示給用戶：
  "找到 5 篇相關研究支持此分析:
   1. PMID:29234567 - Critical test result communication failures
   2. PMID:30345678 - Closed-loop communication in healthcare
   ..."
```

#### 4.2.2 `rc_build_swiss_cheese`

**邏輯映射** (HFACS → Swiss Cheese):
```python
LAYER_MAPPING = {
    "OI": "Organizational Influences",   # Level 4
    "US": "Unsafe Supervision",          # Level 3
    "PC": "Preconditions",               # Level 2
    "UA": "Unsafe Acts",                 # Level 1
}
```

**輸出格式**:
```typescript
interface SwissCheeseModel {
  layers: SwissCheeseLayer[];
  trajectory: TrajectoryPath;
  recommendations: LayerRecommendation[];
}

interface SwissCheeseLayer {
  level: number;          // 1-4
  name: string;           // "Organizational Influences"
  holes: Hole[];          // 孔洞 = 防護失效點
  intact_defenses: Defense[];  // 完整的防護
}

interface Hole {
  cause_id: string;       // 對應的原因 ID
  description: string;
  size: "small" | "medium" | "large";  // 孔洞大小 = 風險程度
  hfacs_code: string;
}
```

#### 4.2.3 `rc_triangulate_evidence`

**驗證矩陣**:
```
            │ 文件證據 │ 人員證詞 │ 系統數據 │ 文獻支持 │
───────────┼──────────┼──────────┼──────────┼──────────┤
根因 A     │    ✅    │    ✅    │    ⚠️    │    ✅    │ 強驗證
根因 B     │    ✅    │    ❌    │    ❌    │    ✅    │ 弱驗證
根因 C     │    ❌    │    ✅    │    ✅    │    ❌    │ 中驗證
```

**輸出**:
```typescript
interface TriangulationResult {
  root_cause_id: string;
  convergence_score: number;  // 0-100
  evidence_sources: {
    documentary: { present: boolean; details: string };
    testimonial: { present: boolean; details: string };
    systemic: { present: boolean; details: string };
    literature: { present: boolean; pmids: string[] };
  };
  strength: "strong" | "moderate" | "weak";
  gaps: string[];  // 缺失的證據
  recommendations: string[];  // 建議補充的調查
}
```

#### 4.2.4 `rc_barrier_analysis`

**屏障類型定義**:
```yaml
barrier_types:
  physical:
    description: "物理設備或環境改變"
    examples:
      - "安裝自動關閉門禁"
      - "藥品標籤顏色編碼"
    effectiveness: high
    cost: high
    
  administrative:
    description: "政策、流程或規範改變"
    examples:
      - "雙重核對清單"
      - "標準作業程序更新"
    effectiveness: medium
    cost: low
    
  educational:
    description: "培訓或意識提升"
    examples:
      - "年度安全培訓"
      - "案例分享會"
    effectiveness: low
    cost: low
    
  technological:
    description: "資訊系統或自動化"
    examples:
      - "EHR 強制提醒"
      - "自動化工作流程"
    effectiveness: high
    cost: medium
```

#### 4.2.5 `rc_generate_report`

**TJC 報告模板**:
```markdown
# 根因分析報告

## 1. 執行摘要
[自動生成：問題、主要發現、建議行動 - 限 200 字]

## 2. 事件描述
### 2.1 事件概述
[從 session 提取]
### 2.2 時間線
[從 5-Why 時間戳記生成]

## 3. 分析方法
### 3.1 使用的工具
- 5-Why 分析 (深度: X)
- 魚骨圖 (6 分類)
- HFACS-MES 分類
- Swiss Cheese 模型
### 3.2 參與人員
[待手動填寫]

## 4. 發現
### 4.1 魚骨圖
[Mermaid 圖表]
### 4.2 5-Why 分析樹
[Mermaid 圖表]
### 4.3 Swiss Cheese 分析
[Mermaid 圖表]

## 5. 根因識別
### 5.1 已識別的根因
[列表 + 驗證強度]
### 5.2 因果驗證結果
[反事實測試結果]
### 5.3 文獻支持
[PubMed 引用]

## 6. 建議行動
### 6.1 屏障分析
[按類型分組的建議]
### 6.2 優先矩陣
[影響-努力矩陣]
### 6.3 行動計畫
[時間表 + 負責人 + 指標]

## 7. 追蹤
### 7.1 成效指標
### 7.2 追蹤時程

## 附錄
### A. 完整 5-Why 記錄
### B. 所有已識別原因
### C. 參考文獻
```

---

## 5. 整合現有工具

### 5.1 `rc_ask_why` 增強

```python
# 新增參數
def rc_ask_why(
    session_id: str,
    answer: str,
    evidence: list[str] = [],
    # === 新增 ===
    auto_enrich: bool = True,      # 自動搜尋文獻
    auto_classify: bool = True,    # 自動 HFACS 分類
) -> EnhancedWhyResult:
    """
    增強後流程:
    1. 儲存答案到 WhyChain
    2. [NEW] 如果 auto_classify=True，呼叫 rc_suggest_hfacs
    3. [NEW] 如果 auto_enrich=True，呼叫 rc_enrich_with_literature
    4. 返回增強結果
    """
```

### 5.2 `rc_mark_root_cause` 增強

```python
def rc_mark_root_cause(
    session_id: str,
    node_id: str,
    confidence: float = 0.8,
    # === 新增 ===
    auto_triangulate: bool = True,  # 自動三角驗證
    auto_barrier: bool = True,      # 自動建議屏障
) -> EnhancedRootCauseResult:
    """
    增強後流程:
    1. 標記為根因
    2. [NEW] 如果 auto_triangulate=True，呼叫 rc_triangulate_evidence
    3. [NEW] 如果 auto_barrier=True，呼叫 rc_barrier_analysis
    4. 返回增強結果
    """
```

---

## 6. 實作優先順序

### Phase 1: 基礎深化 (2 週)

| Task | 工具 | 說明 |
|------|------|------|
| 1.1 | `rc_enrich_with_literature` | 整合 PubMed MCP |
| 1.2 | `rc_triangulate_evidence` | 證據三角驗證 |
| 1.3 | `rc_barrier_analysis` | 基本屏障建議 |
| 1.4 | `rc_generate_report` | Markdown 報告生成 |

### Phase 2: 模型擴展 (2 週)

| Task | 工具 | 說明 |
|------|------|------|
| 2.1 | `rc_build_swiss_cheese` | Swiss Cheese 視覺化 |
| 2.2 | `rc_build_bowtie` | Bowtie 分析 |
| 2.3 | `rc_prioritize_actions` | 行動優先矩陣 |

### Phase 3: 智能增強 (2 週)

| Task | 工具 | 說明 |
|------|------|------|
| 3.1 | `rc_match_similar_cases` | 案例匹配引擎 |
| 3.2 | `rc_expert_review` | 多專家視角 |
| 3.3 | `rc_analyze_feedback_loops` | 系統動力學 |

---

## 7. DDD 模組設計

### 7.1 新增 Domain Entities

```
src/rootcause_mcp/domain/
├── entities/
│   ├── swiss_cheese.py      # SwissCheeseModel, Layer, Hole
│   ├── bowtie.py            # BowtieModel, Threat, Consequence
│   ├── evidence.py          # Evidence, TriangulationResult
│   └── barrier.py           # Barrier, BarrierType
├── value_objects/
│   ├── literature.py        # PubMedArticle, SearchResult
│   └── priority.py          # PriorityLevel, EffortLevel
└── services/
    ├── literature_enricher.py    # PubMed RAG 整合
    ├── swiss_cheese_builder.py   # 從 Fishbone 建構 Swiss Cheese
    ├── evidence_triangulator.py  # 三角驗證邏輯
    └── barrier_suggester.py      # 屏障建議引擎
```

### 7.2 Infrastructure 擴展

```
src/rootcause_mcp/infrastructure/
├── external/
│   ├── pubmed_client.py     # 呼叫 PubMed MCP
│   └── best_practice_db.py  # 讀取最佳實踐 YAML
└── persistence/
    ├── swiss_cheese_repository.py
    └── evidence_repository.py
```

### 7.3 新增 Interface Handlers

```
src/rootcause_mcp/interface/handlers/
├── literature_handlers.py    # rc_enrich_with_literature
├── swiss_cheese_handlers.py  # rc_build_swiss_cheese
├── bowtie_handlers.py        # rc_build_bowtie
├── validation_handlers.py    # rc_triangulate_evidence
├── barrier_handlers.py       # rc_barrier_analysis
└── report_handlers.py        # rc_generate_report
```

---

## 下一步

1. **Review 此設計文件** - 確認架構方向
2. **選擇 Phase 1 優先實作** - 從 PubMed 整合開始
3. **建立 Domain Entities** - Swiss Cheese, Evidence, Barrier
4. **整合測試** - 用現有的延誤診斷案例測試

---

*文件版本: v2.0-draft*
*建立日期: 2026-01-16*
*作者: AI Assistant + Human Review*
