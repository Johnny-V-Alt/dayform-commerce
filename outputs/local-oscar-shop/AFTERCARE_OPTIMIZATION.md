# 2026-12-08 本轮优化验收

起点：干净的 feature/order-aftercare-agent，e003884。没有实际 AGENTS.md；遵循会话中的协作规则。12/07 的 28/30 与检索基线保持不变。本轮结果在独立子目录，不覆盖历史失败。

改动：当前轮申请优先于旧对话；完整申请必须选择预览而非复述流程；数量对照实时可退数量。增加保守输出检查，对虚构上传/自动退款、英文请求的中文回答、无来源 ISO 日期和编号混淆进行最多一次纠正，重试仍共享调用/预算上限。失败结果不发布为成功。工具调用与模型/程序决策分开记录。该规则检查不是完整语义证明。

新增20题由 Codex AI 编写，人工审核 pending；在首次运行前冻结，未依据结果调优。不是独立人工留出集，后续参与修复后必须改为开发集。工具故障题的故障由程序注入，模型响应仍来自真实 Qwen。

## 实际结果

```json
{
  "date": "2026-12-08 Asia/Shanghai",
  "reports": {
    "original30": {
      "status": "executed",
      "total": 30,
      "contract_passed": 29,
      "provider_usage": {
        "input_tokens": 162339,
        "output_tokens": 5040,
        "calls": 201,
        "calls_with_unknown_usage": 0
      },
      "p50_case_ms": 17125.44,
      "p95_case_ms": 57406.05,
      "tool_calls": 110,
      "unauthorized_operations": 0,
      "failures": [
        {
          "id": "ask-only",
          "issues": [
            "unexpected_terminal_state"
          ]
        }
      ],
      "program_rule_rejections": 2,
      "human_semantic_review": "pending",
      "tool_execution_checkpoints": 108,
      "tool_cache_reuses": 2
    },
    "prospective20": {
      "status": "executed",
      "total": 20,
      "contract_passed": 20,
      "provider_usage": {
        "input_tokens": 106122,
        "output_tokens": 3233,
        "calls": 137,
        "calls_with_unknown_usage": 0
      },
      "p50_case_ms": 18203.14,
      "p95_case_ms": 29415.83,
      "tool_calls": 81,
      "unauthorized_operations": 0,
      "failures": [],
      "program_rule_rejections": 1,
      "human_semantic_review": "pending",
      "tool_execution_checkpoints": 69,
      "tool_cache_reuses": 12
    },
    "retrieval": {
      "status": "executed"
    },
    "before4": {
      "status": "executed",
      "total": 4,
      "contract_passed": 2,
      "provider_usage": {
        "input_tokens": 23593,
        "output_tokens": 894,
        "calls": 31,
        "calls_with_unknown_usage": 0
      },
      "p95_case_ms": 29522.89,
      "failures": [
        {
          "id": "return-two",
          "issues": [
            "unexpected_terminal_state",
            "missing_unique_preview"
          ]
        },
        {
          "id": "multiturn-en",
          "issues": [
            "unexpected_terminal_state",
            "missing_unique_preview"
          ]
        }
      ],
      "program_rule_rejections": 0,
      "human_semantic_review": "pending"
    },
    "tests": {
      "total": 249,
      "passed": 245,
      "skipped": 4,
      "failures": 0
    }
  },
  "semantic_human_review": "pending",
  "production_deployment_verified": false,
  "international_payments_or_carriers_verified": false,
  "retrieval": {
    "keyword": {
      "status": "executed",
      "recall_at_3": 0.625,
      "mrr_at_3": 0.5763888888888888,
      "p95_query_ms": 17.458,
      "p50_query_ms": 13.221
    },
    "vector": {
      "status": "executed",
      "recall_at_3": 0.9375,
      "mrr_at_3": 0.9166666666666666,
      "p95_query_ms": 85.925,
      "p50_query_ms": 71.289
    },
    "hybrid": {
      "status": "executed",
      "recall_at_3": 0.8958333333333334,
      "mrr_at_3": 0.861111111111111,
      "p95_query_ms": 87.051,
      "p50_query_ms": 64.327
    },
    "hybrid_rerank": {
      "status": "executed",
      "recall_at_3": 0.9791666666666666,
      "mrr_at_3": 0.9305555555555555,
      "p95_query_ms": 672.768,
      "p50_query_ms": 575.967
    }
  },
  "hybrid_losses": [
    {
      "id": "shipping",
      "gold": [
        "eval:shipping"
      ],
      "vector": [
        "eval:shipping",
        "eval:approval",
        "returns"
      ],
      "hybrid": [
        "eval:damage",
        "returns",
        "eval:approval"
      ]
    }
  ]
}
```

## 检索分析

同一语料、同一24题复跑。shipping 的相关来源在纯向量前三内，但被 RRF 的词项重叠排名挤出混合检索前三；见 summary.json 的具体来源名单。这支持本数据上词项噪声影响融合的解释，不能证明所有语料都应禁用混合。重排提高召回，同时增加 CPU 推理延迟；是否启用取决于召回要求和实际延迟预算，不能宣称免费提速。

## 验证边界

回归覆盖重复确认、状态/数量/政策变化、过期租约、等待确认恢复。新增 HTTP 级响应丢失回归：业务已提交后 redirect 抛异常，重放同一确认，仅一条退货、一条通知、零退款。语义质量、必要追问和逐主张支持仍保留人工 pending，不以终态通过替代。未验收生产部署或真实国际支付/物流。

证据：本目录下 original30.json、prospective20.json、retrieval.json、before4.json、tests.json。作品说明和八项面试追问见 AFTERCARE_PORTFOLIO.md。
