# 匿名听评核心

## Why

现有诊断日志暴露评分和版本。为独立听评提供只传声音与固定量表的通道。

## What Changes

- 匿名 WAV、原电平及匹配电平、每试次独立 ACP 进程、显式外发授权。
- 八维独立评分、四选一偏好、干声与目标参考分离、缺陷事件及缺失值。

## Capabilities

### New Capabilities

- `acp-blind-judge` 匿名听评核心

### Modified Capabilities

无。

## Impact

新增 vc_eval/ai_judge 核心与离线测试。仅显式执行时需要 agy，沿用现有音频依赖。与原有综合分及真人票池隔离。
